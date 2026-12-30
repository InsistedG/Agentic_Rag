"""
文档切分节点 — 融合层级追踪 + LangChain 递归切分 + 同宗同源合并

处理流程（7 步）：
  1. 获取输入（md_content、file_title、max_length）
  2. 按 Markdown 标题一级切分，parent_title 层级追踪发证
  3. 处理全文无标题情况（整体作为一个 chunk）
  4. 二次切分超长章节（LangChain RecursiveCharacterTextSplitter）+ 合并过短章节
  5. 组装最终 content（title + body）
  6. 日志统计
  7. 备份 + 状态更新
"""

import re
import os
import json
from html.parser import HTMLParser
from typing import List, Tuple, Optional

from bs4 import BeautifulSoup
from langchain_text_splitters import RecursiveCharacterTextSplitter

from knowledge.processor.import_process.base import BaseNode, setup_logging
from knowledge.processor.import_process.state import ImportGraphState
from knowledge.processor.import_process.config import get_config
from knowledge.processor.import_process.exceptions import DocumentSplitError


class _TableRanges(HTMLParser):
    """定位闭合的独立表格，嵌套表及表外的 Markdown 不经 HTML 序列化。"""

    def __init__(self, source):
        super().__init__()
        self.source = source
        self.lines = [0, *(m.end() for m in re.finditer("\n", source))]
        self.depth = 0
        self.ranges = []
        # 围栏里的示例不转为商品参数。只遮住定位器输入的行，仍按原文行号切片。
        lines = source.split("\n")
        fence = None
        for i, line in enumerate(lines):
            if fence:
                if line.strip() == fence:
                    fence = None
                lines[i] = ""
            elif marker := re.match(r"`{3,}|~{3,}", line.lstrip()):
                fence = marker.group()
                lines[i] = ""
        self.feed("\n".join(lines))
        self.close()

    def _offset(self):
        line, column = self.getpos()
        return self.lines[line - 1] + column

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.start = self._offset() if self.depth == 0 else None
            self.depth += 1

    def handle_endtag(self, tag):
        if tag == "table" and self.depth:
            self.depth -= 1
            if self.depth == 0 and self.start is not None:
                self.ranges.append((self.start, self.source.index(">", self._offset()) + 1))


class DocumentSplitNode(BaseNode):
    """
    文档切分节点

    按 Markdown 标题结构切分文档，追踪层级血缘关系，
    对超长章节引入 LangChain 递归切分，对过短片段基于同宗同源合并。
    """

    name = "document_split"

    # ------------------------------------------------------------------ #
    #                           主流程                                     #
    # ------------------------------------------------------------------ #

    def process(self, state: ImportGraphState) -> ImportGraphState:
        config = get_config()

        # Step 1: 获取输入
        content, file_title, max_length = self._get_inputs(state, config)
        if not content:
            raise DocumentSplitError("md_content 为空", node_name=self.name)

        # Step 1.5: HTML 表格降维转译（HTML table → 自然语言句子）
        content = self._normalize_tables(content)

        # Step 2: 按标题一级切分（带层级追踪，发放 parent_title 身份证）
        sections, has_title = self._split_by_headings(content, file_title)

        # Step 3: 处理全文无标题情况
        if not has_title:
            sections = [{
                "title": "无标题",
                "body": content,
                "file_title": file_title,
                "parent_title": file_title,
            }]
            self.logger.info("全文无标题，作为单个 chunk 处理")

        # Step 4: 二次切分 + 合并短章节
        sections = self._split_and_merge(
            sections, max_length, config.min_content_length,
            config.overlap_sentences,
        )

        # Step 5: 组装最终 content（title + body）
        sections = self._assemble_content(sections)

        # Step 6: 日志统计
        self._log_summary(content, sections, max_length)

        # Step 7: 备份 + 写入 state
        state["chunks"] = sections
        self._backup_chunks(state, sections)

        return state

    # ------------------------------------------------------------------ #
    #                       Step 1: 获取输入                               #
    # ------------------------------------------------------------------ #

    def _get_inputs(
        self, state: ImportGraphState, config
    ) -> Tuple[Optional[str], Optional[str], int]:
        self.log_step("step_1", "获取输入")

        content = state.get("md_content", "")
        if content:
            # 统一换行符，避免正则匹配出 Bug
            content = content.replace("\r\n", "\n").replace("\r", "\n")

        file_title = state.get("file_title", "")
        max_length = config.max_content_length

        return content, file_title, max_length

    # ------------------------------------------------------------------ #
    #              Step 1.5: HTML 表格降维转译                               #
    # ------------------------------------------------------------------ #

    def _normalize_tables(self, content: str) -> str:
        """只改写表格范围，表外的比较符、实体、标签与空白保留原样。"""
        if "<table" not in content.lower():
            return content
        pieces = []
        cursor = 0
        for start, end in _TableRanges(content).ranges:
            raw = content[start:end]
            table = BeautifulSoup(raw, "html.parser").find("table")
            if table is None:
                continue
            lines = self._table_lines(table)
            if not lines:
                # 结构不明确时只保留可见文本，不重复展开跨列值或虚构列名。
                text = table.get_text(" ", strip=True)
                if not text:
                    continue
                lines = ["- " + text]
            elif table.caption:
                lines.insert(0, table.caption.get_text(" ", strip=True))
            pieces.extend((content[cursor:start], "\n", "\n".join(lines), "\n"))
            cursor = end
        return "".join(pieces) + content[cursor:]

    @staticmethod
    def _build_table_grid(rows) -> List[List[str]]:
        """按实际格位记录占用。空白单元仍占位，遇到重叠或不合理跨度则回退。"""
        if not rows or len(rows) > 4096:
            return []
        grid = [{} for _ in rows]
        width = 0
        for i, cells in enumerate(rows):
            col = 0
            for cell in cells:
                while col in grid[i]:
                    col += 1
                spans = [cell.get(key, "1").strip() for key in ("rowspan", "colspan")]
                if not all(re.fullmatch(r"[0-9]{1,4}", s) for s in spans):
                    return []
                height, length = map(int, spans)
                end = col + length
                # 先限界再展开，不能由一个异常属性创建任意多的行或列。
                if (not height or not length or i + height > len(rows)
                        or end > 256 or end * len(rows) > 65536):
                    return []
                text = cell.get_text(separator=" ", strip=True)
                for r in range(i, i + height):
                    for c in range(col, end):
                        if c in grid[r]:
                            return []
                        grid[r][c] = text
                width = max(width, end)
                col = end
        if width < 2 or any(len(row) != width for row in grid):
            return []
        return [[row[c] for c in range(width)] for row in grid]

    def _table_lines(self, table) -> List[str]:
        # 表格内游离于单元格之外的限定词也可能影响结论。
        if any(s.strip() and not s.find_parent(["td", "th", "caption"]) for s in table.strings):
            return []
        rows = table.find_all("tr")
        cells = [row.find_all(["td", "th"], recursive=False) for row in rows]
        # 游离单元格不在直接行网格内，继续结构化会丢掉它携带的限定或参数。
        if sum(map(len, cells)) != len(table.find_all(["td", "th"])):
            return []
        grid = self._build_table_grid(cells)
        if not grid:
            return []

        def sentence(text):
            return text if text.endswith(("。", "？", "！", ".", "?", "!")) else text + "。"

        # 首行合并格的行跨度可标记多层表头。不能凭重复文字或填充率把产品行并入表头。
        width = len(grid[0])
        thead = table.thead
        if thead:
            # 明确的表头边界优先，正文里的 th 不能延长表头。
            depth = len(thead.find_all("tr"))
            if not depth or any(row.parent is not thead for row in rows[:depth]):
                return []
        else:
            depth = 0
            for values in cells:
                if not values or any(c.name != "th" for c in values):
                    break
                depth += 1
            if len(cells[0]) < width:
                depth = max(depth, max(int(c.get("rowspan", 1)) for c in cells[0]))
        if len(cells[0]) < width and depth < 2:
            return []
        if any(i + int(c.get("rowspan", 1)) > max(depth, 1)
               for i, row in enumerate(cells[:depth or 1]) for c in row):
            return []
        if not depth and width == 2 and grid[0][0]:
            if any(len(row) != 2 or row[1].name != "td" for row in cells):
                return []
            return [sentence(f"- {k}：{v}") if k and v else "- " + (k or v)
                    for k, v in grid if k or v]

        # 普通表和左上角为空的交叉表沿用首行列名。单行、单列和不规则表不推断配对。
        if not depth and grid[0][0] and len(grid) > 1:
            # 首列连续出现含字母或汉字的编号，或同列连续出现数量时，首行也可能是数据。
            first, second = grid[:2]
            codes = all(any(c.isalpha() for c in key) and any(c.isdecimal() for c in key)
                        for key in (first[0], second[0]))
            if codes or any(a.isdecimal() and b.isdecimal() for a, b in zip(first, second)):
                return []
        depth = depth or 1
        if depth == len(grid) or any(int(c.get("colspan", 1)) > 1 for row in cells[depth:] for c in row):
            return []
        headers = ["/".join(dict.fromkeys(v for v in group if v)) for group in zip(*grid[:depth])]
        if not all(headers[1:]) or any(not any(col) for col in zip(*grid[depth:])):
            return []
        lines = []
        cross = not headers[0]
        for row in grid[depth:]:
            if cross and not row[0]:
                return []
            pairs = [f"{key}：{value}" for key, value in zip(headers, row) if key and value]
            if not pairs:
                return []
            prefix = f"【{row[0]}】" if cross else "- "
            lines.append(sentence(prefix + "；".join(pairs)))
        return lines

    # ------------------------------------------------------------------ #
    #                  Step 2: 按标题一级切分（带层级追踪）                    #
    # ------------------------------------------------------------------ #

    def _split_by_headings(
        self, content: str, file_title: str
    ) -> Tuple[List[dict], bool]:
        """
        按 Markdown 标题行切分，title 与 body 分开存储。
        通过 hierarchy 数组追踪层级，为每个 section 发放 parent_title 身份证。
        """
        self.log_step("step_2", "按标题切分并追踪层级")

        heading_re = re.compile(r"^\s*(#{1,6})\s+(.+)")
        lines = content.split("\n")

        sections: List[dict] = []
        current_title = ""
        current_level = 0
        body_lines: List[str] = []
        has_title = False
        in_fence = False

        # 核心魔法：记录 1-6 级标题的最新足迹（索引 0 不用）
        hierarchy = [""] * 7

        def _flush():
            """将当前积累的内容保存为一个 section，并计算 parent_title"""
            body = "\n".join(body_lines).strip()
            if current_title or body:
                # 向上寻找最近的"长辈"作为 parent_title
                parent_title = ""
                for lvl in range(current_level - 1, 0, -1):
                    if hierarchy[lvl]:
                        parent_title = hierarchy[lvl]
                        break

                # 没找到长辈：统一归到 file_title 门下，同级 H1 间才可合并
                if not parent_title:
                    parent_title = file_title

                sections.append({
                    "title": current_title,
                    "body": body,
                    "file_title": file_title,
                    "parent_title": parent_title,
                })

        for line in lines:
            # 代码围栏检测：区分开启与关闭，防止不成对 toggle
            stripped = line.strip()
            if stripped.startswith("```") or stripped.startswith("~~~"):
                if not in_fence:
                    in_fence = True
                elif stripped in ("```", "~~~"):
                    in_fence = False

            match = heading_re.match(line) if not in_fence else None

            if match:
                has_title = True
                _flush()  # 先把上一段结算落盘

                level = len(match.group(1))
                current_level = level
                current_title = line.strip()
                hierarchy[level] = current_title

                # 重点：出现新的上级标题，其下属的子标题足迹全清空
                for i in range(level + 1, 7):
                    hierarchy[i] = ""

                body_lines = []
            else:
                body_lines.append(line)

        _flush()  # 处理文档最后一段
        return sections, has_title

    # ------------------------------------------------------------------ #
    #                Step 4: 二次切分 + 合并短章节                          #
    # ------------------------------------------------------------------ #

    def _split_and_merge(
        self,
        sections: List[dict],
        max_length: int,
        min_length: int,
        overlap: int = 0,
    ) -> List[dict]:
        self.log_step("step_4", "二次切分和合并")

        if max_length <= 0:
            return sections

        # 4a: 对超长章节做二次切分
        split_result: List[dict] = []
        for section in sections:
            split_result.extend(self._split_long_section(section, max_length, overlap))

        # 4b: 只合并同一父标题下标题相同的相邻短段
        return self._merge_short_sections(split_result, min_length, max_length)

    def _split_long_section(
        self, section: dict, max_length: int, overlap: int = 0
    ) -> List[dict]:
        """
        引入 LangChain 的 RecursiveCharacterTextSplitter 对超长 body 优雅降级切分。
        降级顺序：\\n\\n → \\n → 中文标点 → 英文标点 → 空格。

        overlap > 0 时，相邻 chunk 之间保持句子级重叠——
        将前一个 chunk 的最后 N 句复制到后一个 chunk 的开头，而非字符级截断。
        """
        title = section.get("title", "")
        body = section.get("body", "")
        file_title = section.get("file_title", "")
        parent_title = section.get("parent_title", title)

        # title 作为前缀会占用一部分空间
        title_prefix = f"{title}\n\n" if title else ""
        total = len(title_prefix) + len(body)

        if total <= max_length:
            return [section]
        #5.切分 #5.1对谁切(body) #5.2切多少(available) #5.3怎么切(RecursiveCharacterTextSplitter)  / 手写
        available = max_length - len(title_prefix)
        if available <= 0:
            return [section]
        #定义递归切分器，按照优先级依次切分，直到满足长度要求
        splitter = RecursiveCharacterTextSplitter(
            chunk_size=available,
            chunk_overlap=0,
            separators=["\n\n", "\n", "。", "！", "？", "；", ".", "!", "?", ";", " "],
            keep_separator=False,
        )
        #
        pieces = splitter.split_text(body)  #sp lit_text得到List字符串

        # 防御性代码：万一没切开，原样返回
        if len(pieces) <= 1:
            return [section]

        # 句子级 overlap：前一个 piece 的最后 N 句 → 后一个 piece 开头
        if overlap > 0:
            sentence_re = re.compile(r"(?<=[。！？!?\n])\s*")
            overlapped = [pieces[0]]
            for i in range(1, len(pieces)):
                prev_sentences = [
                    s for s in sentence_re.split(pieces[i - 1]) if s.strip()
                ]
                prefix = (
                    "".join(prev_sentences[-overlap:])
                    if len(prev_sentences) >= overlap
                    else pieces[i - 1]
                )
                # 表格行首是异议预检的边界，不能与上个片段的尾句粘连。
                joiner = "\n" if pieces[i].startswith(("- ", "【")) else ""
                overlapped.append(prefix + joiner + pieces[i])
            pieces = overlapped
        # 组装切片结果
        sub_sections = []
        for i, piece in enumerate(pieces):
            sub_sections.append({
                "title": f"{title}-{i + 1}" if title else f"chunk-{i + 1}",
                "body": piece.strip(),
                "file_title": file_title,
                "parent_title": parent_title,
                "part": i + 1,
            })

        return sub_sections

    def _merge_short_sections(
        self, sections: List[dict], min_length: int, max_length: int
    ) -> List[dict]:
        """
        同一父标题下不同型号可能只有一行参数。空正文也不能跨标题合并。
        """
        if not sections:
            return []

        merged: List[dict] = []
        current = sections[0]

        for next_sec in sections[1:]:
            cur_body = current.get("body", "")
            cur_body_len = len(cur_body)
            next_body = next_sec.get("body", "")

            same_section = (
                current.get("parent_title")
                and current["parent_title"] == next_sec.get("parent_title")
                and current.get("title", "") == next_sec.get("title", "")
                # 自动编号生成的标题可能与另一真实型号重名。
                and "part" not in current and "part" not in next_sec
            )

            cur_empty = not cur_body.strip()
            next_empty = not next_body.strip()
            cur_short = cur_body_len < min_length
            next_short = len(next_body) < min_length

            should_merge = same_section and (cur_empty or cur_short or next_empty or next_short)

            if should_merge:
                merged_len = cur_body_len + len(next_body) + 2
                if merged_len <= max_length or cur_empty or next_empty:
                    sep = "\n\n" if cur_body and next_body else ""
                    current["body"] = cur_body + sep + next_body
                    continue

            merged.append(current)
            current = next_sec

        merged.append(current)
        return merged

    # ------------------------------------------------------------------ #
    #               Step 5: 组装最终 content                               #
    # ------------------------------------------------------------------ #

    def _assemble_content(self, sections: List[dict]) -> List[dict]:
        """
        将 title + body 组装为最终的 content 字段，
        清理内部临时字段 body，保留 parent_title 和 part 供下游使用。
        """
        self.log_step("step_5", "组装 content")

        result: List[dict] = []
        for sec in sections:
            title = sec.get("title", "")
            body = sec.get("body", "").strip()

            # 跳过空 content（非首个）
            if not title and not body and result:
                continue

            if title and body:
                content = f"{title}\n\n{body}"
            else:
                content = title or body

            chunk = {
                "title": title,
                "content": content.strip(),
                "file_title": sec.get("file_title", ""),
            }

            # 保留二次切分产生的字段，供下游合并/溯源使用
            if "parent_title" in sec:
                chunk["parent_title"] = sec["parent_title"]
            if "part" in sec:
                chunk["part"] = sec["part"]

            result.append(chunk)

        return result

    # ------------------------------------------------------------------ #
    #                       日志 & 备份                                    #
    # ------------------------------------------------------------------ #

    def _log_summary(self, raw_content: str, sections: List[dict], max_length: int):
        self.log_step("step_6", "输出统计")

        lines_count = raw_content.count("\n") + 1
        self.logger.info(f"原文档行数: {lines_count}")
        self.logger.info(f"最终切分章节数: {len(sections)}")
        self.logger.info(f"最大切片长度: {max_length}")

        if sections:
            self.logger.info("章节预览:")
            for i, sec in enumerate(sections[:5]):
                title = sec.get("title", "")[:50]
                content_len = len(sec.get("content", ""))
                self.logger.info(f"  {i + 1}. {title}... ({content_len} 字符)")
            if len(sections) > 5:
                self.logger.info(f"  ... 还有 {len(sections) - 5} 个章节")

    def _backup_chunks(self, state: ImportGraphState, sections: List[dict]):
        self.log_step("step_7", "备份切片")

        local_dir = state.get("file_dir", state.get("local_dir", ""))
        if not local_dir:
            self.logger.debug("未设置 file_dir/local_dir，跳过备份")
            return

        try:
            os.makedirs(local_dir, exist_ok=True)
            output_path = os.path.join(local_dir, "chunks.json")
            with open(output_path, "w", encoding="utf-8") as f:
                json.dump(sections, f, ensure_ascii=False, indent=2)
            self.logger.info(f"已备份到: {output_path}")
        except Exception as e:
            self.logger.warning(f"备份失败: {e}")


if __name__ == "__main__":
    file_path = (
        r".\knowledge\processor\import_process\output_temp_dir\hak180产品安全手册\hybrid_auto\hak180产品安全手册.md"
    )
    with open(file_path, "r", encoding="utf-8") as f:
        md_content = f.read()

    setup_logging()
    node = DocumentSplitNode()
    test_state = {
        "file_title": "万用表RS-12的使用",
        "md_content": md_content,
        "file_dir": os.path.dirname(file_path),
    }
    result = node.process(test_state)
    chunks = result.get("chunks", [])
    print(json.dumps(chunks, ensure_ascii=False, indent=2))
    print("\n" + "=" * 50)
    print(f"切分完成，共 {len(chunks)} 个 chunks")
    print("=" * 50)
    for c in chunks[:10]:
        print(f"title: {c.get('title', '')[:80]}")
        print(f"parent: {c.get('parent_title', 'N/A')[:60]}")
        print(f"content[{len(c.get('content', ''))}]: {c.get('content', '')[:120]}")
        print("---")
    if len(chunks) > 10:
        print(f"... 还有 {len(chunks) - 10} 个 chunk（详见 chunks.json）")
