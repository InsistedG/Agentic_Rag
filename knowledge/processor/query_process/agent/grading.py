"""商品事实判定。只有当前任务实际保留的原片进入证明集合。"""
from hashlib import sha256
from itertools import chain
import re
from typing import Literal

from ..retrieval.contracts import Contract, Ref
from ..retrieval.evidence import excluded_title, source_key
from .routing import CATALOG_MODEL, DISPLAY_ATTRIBUTES, Goal


class Citation(Contract):
    goal: Ref
    key: str
    chunk_id: str
    start: int
    end: int
    digest: str
    text: str
    polarity: Literal["supports", "refutes"]
    semantic: bool = False

    def public(self):
        return {"ref": self.ref, "goal": self.goal, "chunk_id": self.chunk_id,
                "start": self.start, "end": self.end, "digest": self.digest,
                "text": self.text, "polarity": self.polarity}

    @property
    def ref(self):
        return sha256(self.model_dump_json().encode()).hexdigest()


class Grade(Contract):
    goal: Goal
    citations: tuple[Citation, ...] = ()
    unavailable: bool = False

    @property
    def status(self):
        signs = {c.polarity for c in self.citations}
        if len(signs) > 1 or (self.goal.attribute == "接口"
                              and len({_port_counts(self.goal.item, c.text) for c in self.citations}) > 1):
            return "conflict"
        return next(iter(signs), "missing")


_PORT_NUMBERS = dict(zip("一二两三四五六七八九", "1223456789", strict=True))
_PORT_TYPE = r"(USB-[AC]|HDMI|DP|VGA)"
_PORT = re.compile(rf"([一二两三四五六七八九]|[1-9][0-9]*)个 {_PORT_TYPE} 接口")
_PORT_LABEL = r"(?:接口|端口|口)"
_COMPACT_PORT = re.compile(rf"([一二两三四五六七八九零十\d]+)个{_PORT_TYPE}{_PORT_LABEL}", re.I)


def _port_counts(item, text, *, compact=False):
    """只用于比较。宽松模式读入已去空白的句子，重复端口保留为异议，禁止覆盖计数。"""
    prefix = item + ("有" if compact else " 有")
    if not text.startswith(prefix) or (not compact and not text.endswith("。")):
        return None
    body = text[len(prefix):]
    parts = re.split(r"[和与、，,]", body) if compact else body[:-1].split("和")
    pattern = _COMPACT_PORT if compact else _PORT
    counts = []
    for part in parts:
        match = pattern.fullmatch(part)
        if not match:
            return None
        number, port = match.groups()
        counts.append((port.upper(), _PORT_NUMBERS.get(number, number)))
    if not compact and len({name for name, _ in counts}) != len(counts):
        return None
    return tuple(sorted(counts))


def _rule(goal, text):
    if goal.attribute == "接口" and not goal.condition:
        return "supports" if _port_counts(goal.item, text) else None
    prefix = goal.item + " " + (f"在 {goal.condition} 下" if goal.condition else "")
    for verb, label in (("不支持", "refutes"), ("支持", "supports")):
        if text == f"{prefix}{verb} {goal.attribute}。":
            return label
    return None


_DISPLAY_MODE = re.compile(r"[1-9][0-9]{2,3}p [1-9][0-9]{1,2}Hz")


def other_display_mode(goal: Goal, content: str) -> bool:
    """只排除可整片确认为另一模式的规范陈述。范围、例外和多句交给原有评分。"""
    if goal.attribute not in DISPLAY_ATTRIBUTES or not _DISPLAY_MODE.fullmatch(goal.condition):
        return False
    prefix = goal.item + " 在 "
    if not content.startswith(prefix):
        return False
    mode = _DISPLAY_MODE.match(content, len(prefix))
    if not mode or mode.group() == goal.condition:
        return False
    return _rule(goal.model_copy(update={"condition": mode.group()}), content) is not None


class Meaning(Contract):
    goal: Ref
    text: str
    polarity: Literal["supports", "refutes", "unknown"]


def _paraphrase(goal, text):
    # 同范围改写只标出潜在方向，裁判确认前不能单独支撑结论。
    if goal.attribute == "接口" and not goal.condition:
        return None
    prefix = goal.item + " " + (f"在 {goal.condition} 下" if goal.condition else "")
    verbs = {"可实现": "supports", "可提供": "supports", "无法实现": "refutes", "无法提供": "refutes"}
    return next((s for v, s in verbs.items() if text == f"{prefix}{v} {goal.attribute}。"), None)


def _confirmed(goal, clip, judge, decisions):
    if not clip.semantic:
        return True
    if judge is None:
        return False
    # ref 绑定运行、来源、原句坐标和摘要。失败同样留存，不能将重取当作新证据。
    key = (goal, clip.ref)
    if key in decisions:
        return decisions[key]
    try:
        finding = judge.ask("判断原句对目标的支持方向，原样返回目标 key 与原句，疑问选 unknown。",
                            {"goal": goal.model_dump(), "text": clip.text}, Meaning)
        decisions[key] = (finding.goal == goal.key and finding.text == clip.text
                          and finding.polarity == clip.polarity)
    except (ValueError, RuntimeError, TimeoutError):
        decisions[key] = False
    return decisions[key]


def applicable_manual(doc, goal, request, version=""):
    """候选排序与逐条核验共享的范围约束。无绑定版本时只使用无版本原片。"""
    return (doc.source == "local" and bool(doc.snapshot) and doc.snapshot == request.snapshot
            and doc.item_name == goal.item and doc.version == version and not excluded_title(doc.title))


def _candidates(goal, keys, pool, request, version, *, read_mode_paragraphs=False):
    clips, uncertain = [], []
    for key, digest in sorted(keys):
        doc = pool.evidence.get(key)
        if (doc is None or not applicable_manual(doc, goal, request, version)
                or key != source_key(request.run_ref, doc)
                or key in pool.conflicts or sha256(doc.content.encode()).hexdigest() != digest):
            continue
        sentences = _scoped_sentences(doc.content, goal, title=doc.title,
                                      read_mode_paragraphs=read_mode_paragraphs)
        if not sentences:
            uncertain.append(doc)
        for start, text, sign, semantic in sentences:
            clips.append(Citation(goal=goal.key, key=key, chunk_id=doc.chunk_id, start=start,
                                  end=start + len(text), digest=digest, text=text, polarity=sign,
                                  semantic=semantic))
    return clips, uncertain


_SENTENCES = re.compile(r"[^。！？\n]+[。！？]?|[。！？]")


def _manual_start(goal, title, content):
    """仅跳过分块器生成的同型号一级手册标题和一个空行，保留正文限定。"""
    if (goal.attribute in DISPLAY_ATTRIBUTES and _DISPLAY_MODE.fullmatch(goal.condition)
            and re.fullmatch(CATALOG_MODEL, goal.item) and title == f"# {goal.item} 手册"
            and content.startswith(title + "\n\n")):
        offset = len(title) + 2
        if offset < len(content) and not content[offset].isspace():
            return offset
    return 0


def _scoped_sentences(content, goal, *, title="", read_mode_paragraphs=False):
    """先检查完整原片再抽取，避免丢掉正文前后的适用条件和撤回声明。"""
    rows = []
    other_mode = False
    offset = _manual_start(goal, title, content) if read_mode_paragraphs is True else 0
    for match in _SENTENCES.finditer(content, offset):
        text = match.group().strip()
        if not text or text in ("说明书。", "附录。"):
            continue
        start = match.start() + len(match.group()) - len(match.group().lstrip())
        literal = _rule(goal, text)
        sign = literal or _paraphrase(goal, text)
        if not sign:
            if read_mode_paragraphs is True and other_display_mode(goal, text):
                other_mode = True
                continue
            return ()
        rows.append((start, text, sign, not literal))
    # 显式标题或多模式合片只接受逐句独立的规范陈述。混有改写时仍交给异议检查。
    if (offset or other_mode) and any(semantic for _, _, _, semantic in rows):
        return ()
    return rows


_EXAMPLE_LABEL = r"(?:(?:以下|下列)(?:是|为)?)?示例"
_EXAMPLE = re.compile(rf"(?:{_EXAMPLE_LABEL}|(?:以下|下列)?(?:假设|测试题|撤回声明))")
_RETRACTION = re.compile(r"但?(?:上述|以上|前述|此|该|本)?(?:说明|结论|说法|材料|内容)?"
                         r"(?:已经?)?(?:被?(?:撤销|撤回|作废)|无效|失效)")
_NOTICE = r"(?:请注意|注意(?:事项)?|(?:重要|特别|温馨)?提示|警告|备注|注|(?:重要|手册)?说明)"
_NOTICE_PREFIX = re.compile(
    rf"^(?:{_NOTICE}[:：，,]|(?:【{_NOTICE}】|（{_NOTICE}）|\({_NOTICE}\)|\[{_NOTICE}\])[:：]?)")
_TABLE_NOTICE = re.compile(rf"^[ \t]*-[ \t]+({_NOTICE}[ \t]*[:：][^。.！!；;？?]*)", re.M)


def _example_title(text):
    # 长章节的分段号位于标题末尾。括号内的附注不改变明确的示例标题。
    label = re.sub(r"-[1-9][0-9]*$", "", text.strip())
    label = re.split(r"[：:]", label, maxsplit=1)[0].strip()
    label = re.sub(r"(?:（[^（）]*）|\([^()]*\))$", "", label).strip()
    return bool(_EXAMPLE.fullmatch(label) or re.fullmatch(r"(?:以下|下列)(?:是|为)(?:假设|测试题)", label))


def _restricted_caption(label):
    label = _NOTICE_PREFIX.sub("", label).rstrip("：:")
    if _example_title(label) or re.fullmatch(r"(?:以下|下列)?(?:问题|疑问)", label):
        return True
    if re.search(r"(?:^|[（(])(?:(?:下|该|本)表)?(?:仅限|仅适用于|只限|并非)", label):
        return True
    # “上述说明已撤回”指向上一句，不能据此跳过后面的表。
    return label.startswith(("以下", "下列")) and bool(_RETRACTION.fullmatch(label[2:]))


def _table_intros(content):
    """表格行与普通引言分句。带明确限制的题注只约束紧接的一组表格行。"""
    lines = content.split("\n")
    prior, excluded = None, False
    for i, line in enumerate(lines):
        if not re.match(r"^[ \t]*-[ \t]+", line):
            excluded = False
            if line.strip():
                prior = i
            continue
        if prior is not None:
            label = "".join(lines[prior].split()).rstrip("。，,")
            if not label.startswith("#") and not re.fullmatch(r"无标题(?:-\d+)?", label):
                excluded = _restricted_caption(label)
                if excluded:
                    lines[prior] = "。"
                elif not lines[prior].rstrip().endswith(tuple("。.！!；;？?")):
                    lines[prior] += "。"
            prior = None
        if excluded:
            value = _NOTICE_PREFIX.sub("", "".join(line.split())[1:])
            if value.rstrip("。.") == "示例结束":
                excluded = False
            else:
                lines[i] = "。"
    return "\n".join(lines)


_DISPLAY_LIMIT = re.compile(r"[，,（(：:]?(?:仅限|仅适用于|只限|并非)")
_QUESTION_TAIL = re.compile(r"[，,]?(?:吗|么|呢|嘛|对吗|是吗|对不对|是不是|是否正确)？")


def _display_lines(lines):
    """整句已受检。逐行补查时只排除与相邻限定相连的行，保留其余独立陈述。"""
    rows = [line for line in lines if line]
    for i, line in enumerate(rows):
        if i and _DISPLAY_LIMIT.match(rows[i - 1]):
            continue
        if i + 1 < len(rows):
            after = rows[i + 1]
            # 换行后的独立提问不应撤销上一条反证，只识别附着于前句的疑问尾词。
            if _DISPLAY_LIMIT.match(after) or _QUESTION_TAIL.fullmatch(after):
                continue
        yield line


def _possible_statements(content, *, independent=None, display=False):
    """允许跨行排版，也检查独立一行。只排除直接标明示例或撤回的句子。"""
    # 只去掉表格说明的行首短横线。首句折行时保留完整限定，避免单独取行漏掉否定或疑问。
    example_section = False
    if _TABLE_NOTICE.search(content):
        content = _TABLE_NOTICE.sub(lambda m: m[1].replace("\n", ""), _table_intros(content))
        # 独立的示例标题约束整节，直到明确结束。普通标题和首行仍需分开。
        heading = re.match(r"^(?:#{1,6}[ \t]+([^\r\n]+)|无标题(?:-\d+)?)\r?\n\r?\n", content)
        if heading:
            example_section = _example_title(heading[1] or "")
            content = content[:heading.end()].rstrip() + "。" + content[heading.end():]
    compact = re.sub(r"[^\S\n]+", "", content)
    # 独占一行的结束标记也划分段落，不拼到示例末句或下一条真实说明中。
    compact = re.sub(r"(^|[。.！!；;？?\n])示例结束(?=[。.！!；;\n]|$)", r"\1。示例结束。", compact)
    rows = []
    # 只在异议预检中分开问答。保留问号使问句不能匹配陈述，连续标点按疑问处理。
    for body, marks in re.findall(r"([^。.！!；;？?]+)([。.！!；;？?]*)", compact):
        if body.strip():
            row = body.strip()
            # 仅允许紧跟问句的答复标签，保留后续限定、示例和撤回声明。
            if rows and rows[-1].endswith("？"):
                row = re.sub(r"^(?:回答|答案|答)[:：]", "", row).strip()
            row = _NOTICE_PREFIX.sub("", row).strip()
            rows.append(row + "？" if "？" in marks or "?" in marks else row)
    # 有明确起止标记时，示例段可跨多句。没有结束标记时保持原有的相邻句范围。
    last_end = max((i for i, row in enumerate(rows) if row == "示例结束"), default=-1)
    example, block = False, example_section
    for i, row in enumerate(rows):
        if row == "示例结束":
            example = block = False
            continue
        if i < last_end and re.match(rf"{_EXAMPLE_LABEL}(?:[:：\n]|$)", row):
            block = True
        if block:
            continue
        # 前置示例声明跨过问题继续约束紧邻的答句。
        skip = example
        example = bool(_EXAMPLE.match(row)) or (skip and row.endswith("？"))
        if skip:
            continue
        if i + 1 < len(rows) and _RETRACTION.fullmatch(rows[i + 1]):
            continue
        yield row.replace("\n", "")
        if "\n" in row:
            lines = row.splitlines()
            if (not _EXAMPLE.match(row) and not _RETRACTION.fullmatch(lines[-1])
                    and (independent is None or all(independent.match(line) for line in lines))):
                yield from _display_lines(lines) if display else lines


_NEGATIVE = r"(?:不支持|无法实现|无法提供|禁止|不能|不可|无法)"
_POSITIVE = r"(?:支持|可实现|可提供|允许|可以|可|能)"


def _contrary_pattern(goal, polarity):
    """仅用于阻断单侧结论。匹配完整型号与模式，不能丢弃尾部限制或疑问。"""
    negative = polarity == "supports"
    verb = _NEGATIVE if negative else _POSITIVE
    prefix = re.escape("".join(goal.item.split()))
    if goal.condition:
        condition = "".join(goal.condition.split())
        # 仅在同模式异议预检中接受中文单位，直接作证仍须满足原句规则。
        if _DISPLAY_MODE.fullmatch(goal.condition):
            pattern = re.escape(condition[:-2]) + r"(?:Hz|赫兹)"
        else:
            pattern = re.escape(condition)
        mode = "在" + pattern + r"(?:模式)?下[，,]?"
        # “在该模式下，D1 的 HDMI 与 VGA …”仍须完整匹配型号、端口和动作。
        prefix = rf"(?:{prefix}{mode}|{mode}{prefix}(?:的(?=HDMI|VGA))?)"
    attribute = "".join(goal.attribute.split())
    if attribute in ("VGA输入", "HDMI输入"):
        return re.compile(prefix + verb + attribute[:-2] + _PORT_LABEL + "?输入", re.ASCII | re.I)
    if attribute != "HDMI与VGA同时输出":
        return re.compile(prefix + verb + re.escape(attribute), re.ASCII | re.I)

    # 两端口并用是对称关系。输入方向、单口能力及其他端口不作同义替换。
    hdmi, vga = rf"HDMI{_PORT_LABEL}?", rf"VGA{_PORT_LABEL}?"
    pair = rf"(?:{hdmi}[与和、]{vga}|{vga}[与和、]{hdmi})(?:两个(?:接口|端口))?"
    action = r"同时(?:输出|工作|使用)"
    # “不能同时使用 HDMI 和 VGA”与“HDMI 和 VGA 不能同时使用”核对同一对端口。
    claim = rf"(?:(?:{verb}{pair}|{pair}{verb})(?:{action}|并用)|{verb}{action}{pair})"
    if negative:
        exclusive = r"(?:互斥|只能择一|只能选一个|(?:只能)?二选一)"
        tail = rf"(?:[，,](?:二者|两个端口|两个接口)?{exclusive}|（仅限单屏）|\(仅限单屏\))"
        claim = rf"(?:{claim}{tail}?|{pair}{exclusive})"
    return re.compile(prefix + claim, re.ASCII | re.I)


def _universal_statements(goal, content):
    """在单独的异议副本中检查全称条款，先核对连续型号，保留疑问和适用条件。"""
    if (goal.attribute not in DISPLAY_ATTRIBUTES or not _DISPLAY_MODE.fullmatch(goal.condition)
            or not re.fullmatch(CATALOG_MODEL, goal.item)
            or not any(word in content for word in ("任何", "任意", "所有"))):
        return
    item = rf"(?ai:{re.escape(goal.item)})"
    mode = r"在\s*(?:所有|任何|任意)\s*(?:显示模式|分辨率\s*[和与及]\s*刷新率)\s*下"
    prefix = rf"(?:{item}\s*{mode}|{mode}\s*[，,]?\s*{item})"

    def project(match):
        return re.sub(mode, f"在{goal.condition}下", match[0])

    projected, count = re.subn(prefix, project, content)
    if not count:
        return
    # 只允许各行均有独立的型号及范围时逐行检查，不能剥离“并非”或“仅限”等限定。
    leading = rf"(?:{item}在|在){goal.condition.replace(' ', '')}下"
    for row in _possible_statements(projected, independent=re.compile(leading)):
        yield re.sub(rf"[均都](?=(?:{_NEGATIVE}|{_POSITIVE}))", "", row, count=1)


def _normalize_display_separator(goal, content):
    """只在异议预检的副本上核对完整数值。去空白后无法区分 75 和 7 5。"""
    if (("@" not in content and "＠" not in content) or goal.attribute not in DISPLAY_ATTRIBUTES
            or not _DISPLAY_MODE.fullmatch(goal.condition)):
        return content
    resolution, rate = goal.condition.split()
    item = re.escape(goal.item)
    mode = rf"在\s*{resolution[:-1]}\s*p\s*[@＠]\s*{rate[:-2]}\s*(?:Hz|赫兹)"
    # 兼容“D1 在…下”和“在…下，D1”，不拼接拆开的型号。
    pattern = rf"(?:{item}\s*{mode}|{mode}(?:\s*模式)?\s*下(?:\s*[，,])?\s*{item})"
    return re.sub(pattern, lambda m: m[0].replace("@", "").replace("＠", ""), content, flags=re.I)


def _has_dissent(goal, reference, alternatives, uncertain):
    ports = _port_counts(goal.item, reference.text) if goal.attribute == "接口" else None
    for candidate in alternatives:
        if candidate.polarity != reference.polarity:
            return True
        if ports and _port_counts(goal.item, candidate.text) != ports:
            return True
    # 仅在相同来源范围内查找反向信号。宽松比对的句子不生成引用，也不送交模型。
    contrary = _contrary_pattern(goal, reference.polarity)
    item = "".join(goal.item.split())
    display = goal.attribute in DISPLAY_ATTRIBUTES and bool(_DISPLAY_MODE.fullmatch(goal.condition))
    for doc in uncertain:
        # 在原片上核对正文起点，使提示、示例和折行陈述与没有标题时一致。
        body = doc.content[_manual_start(goal, doc.title, doc.content):]
        exact = _possible_statements(_normalize_display_separator(goal, body), display=display)
        for statement in chain(exact, _universal_statements(goal, body)):
            if contrary.fullmatch(statement):
                return True
            if ports:
                other = _port_counts(item, statement, compact=True)
                if other and other != ports:
                    return True
    return False


def grade(intent, plan, pool, rankings, request, *, judge=None, versions=None, attempts=(),
          decisions: dict[tuple[Goal, str], bool] | None = None, read_mode_paragraphs=False):
    """收窄至本轮计划中同一目标的有效命中。不同轮次可复用同一原片。"""
    if type(read_mode_paragraphs) is not bool:
        raise ValueError("invalid_mode_paragraphs")
    if decisions is None:
        decisions = {}
    selected = {s.key: (s.goal, set(rankings.get(s.key, {}).get("selected", ())))
                for s in plan.steps}
    matches = {g.key: set() for g in intent.goals}
    omitted = {g.key: set() for g in intent.goals}
    corrupt = set()
    if pool.run_ref == request.run_ref:
        for hit in pool.hits:
            if hit.task in selected and hit.channel != "web":
                target, allowed = selected[hit.task]
                if target not in matches:
                    continue
                if hit.key in pool.conflicts:
                    corrupt.add(target)
                else:
                    bucket = matches if hit.key in allowed else omitted
                    bucket[target].add((hit.key, hit.digest))

    results = []
    for g in intent.goals:
        if g.key in corrupt:
            # 冲突键已在池内隔离，不能让同目标的另一片掩盖来源完整性故障。
            results.append(Grade(goal=g, unavailable=True))
            continue
        ok = matches[g.key]
        version = (versions or {}).get(g.item, "")
        candidates, uncertain = _candidates(g, ok, pool, request, version,
                                            read_mode_paragraphs=read_mode_paragraphs)
        clips = tuple(c for c in candidates if _confirmed(g, c, judge, decisions))
        current = Grade(goal=g, citations=clips)
        # 未决语义和截断异议只能阻断单侧结论。未选片不外发，未确认不入引用。
        if clips and current.status != "conflict":
            hidden, unselected = _candidates(g, omitted[g.key] - ok, pool, request, version,
                                              read_mode_paragraphs=read_mode_paragraphs)
            if _has_dissent(g, clips[0], chain(candidates, hidden), chain(uncertain, unselected)):
                current = Grade(goal=g)
        states = {a.status for a in attempts if a.task in selected and selected[a.task][0] == g.key}
        if not current.citations and "ok" not in states and states - {"empty"}:
            current = Grade(goal=g, unavailable=True)
        results.append(current)
    return tuple(results)


def verdict(grades, statuses=()):
    """一项没有同范围冲突的必要反证已经足以否决整个组合。"""
    states = {g.status for g in grades}
    if "refutes" in states:
        return "no"
    if any(g.unavailable for g in grades):
        return "failed"
    if "conflict" in states:
        return "conflict"
    if states == {"supports"}:
        return "facts" if all(g.goal.attribute == "接口" for g in grades) else "yes"
    if not any(g.citations for g in grades) and "ok" not in statuses and set(statuses) - {"empty"}:
        return "failed"
    return "unknown"
