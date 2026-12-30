"""七种合成型号的实际短手册切片。只用于显式首轮实验。"""
from knowledge.processor.query_process.agent.planning import search_text
from .bge_modes import mode_cases
from .decision_samples import ATTR, chapters


_ITEMS = ("H1", "D1", "D2", "D3", "D5", "S1", "S2")


def questions():
    return {k: v for k, v in mode_cases().items() if k != "compare"}


def query_texts():
    return tuple(dict.fromkeys(search_text(g) for q in questions().values() for g in q.goals))


def corpus():
    from knowledge.processor.import_process.nodes.document_split_node import DocumentSplitNode

    splitter = DocumentSplitNode()
    docs = []
    for i, item in enumerate(_ITEMS):
        title = f"# {item} 手册"
        lines = [f"{item} 在 1080p 60Hz 下支持 {ATTR[item]}。"]
        if item != "D3":
            lines.extend(chapters(item, "embedding"))
        bodies = (f"{item} 的线缆应避免弯折。", "\n".join(lines), f"{item} 清洁前请关闭电源。",
                  f"{item} 售后服务请联系经销商。", f"{item} 包装中包含说明书。")
        for j, body in enumerate(bodies):
            text = title + "\n\n" + body
            chunk, = splitter.process({"md_content": text, "file_title": title[2:]})["chunks"]
            if chunk["title"] != title or chunk["content"] != text:
                raise ValueError("markdown_split_mismatch")
            docs.append(dict(item_name=item, title=chunk["title"], content=chunk["content"],
                             chunk_id=str(9300000000000001 + i * 10 + j)))
    return docs


def delivery_goals():
    from .bge_bindings import _QUERY, hyde_text

    goals = {search_text(g): g for q in questions().values() for g in q.goals}
    goals[hyde_text()] = goals[_QUERY]
    return goals


def verify_manifest(data, *, delivery=False):
    from .bge_probe import restore_manifest

    frozen = corpus()
    texts = tuple(delivery_goals()) if delivery else query_texts()
    if type(delivery) is not bool or len(frozen) != 35 or len(texts) != (15 if delivery else 14):
        raise ValueError("invalid_markdown_manifest")
    return restore_manifest(data, frozen, texts, "invalid_markdown_manifest")


# 独立于正文生成逻辑，按题、型号固定必要陈述。标注只参与事后检查。
_EXPECTED = {"D1": "no", "D2": "yes", "D3": "unknown", "D5": "conflict",
             "D1-60": "yes", "D2-60": "yes", "D3-60": "yes", "D5-60": "yes"}


def _gold(name, item):
    low = name.endswith("-60")
    if not low and item == "D3":
        return {}
    signs = ["supports"]
    if not low and item == "D1":
        signs = ["refutes"]
    if not low and item == "D5":
        signs.append("refutes")
    attr = {"H1": "双路输出", "S1": "VGA 输入", "S2": "HDMI 输入"}.get(item, "HDMI 与 VGA 同时输出")
    mode = "60Hz" if low else "75Hz"
    return {f"{item} 在 1080p {mode} 下{'不' if sign == 'refutes' else ''}支持 {attr}。": sign
            for sign in signs}


def _check(name, intent, grades, pool, rankings, originals, enabled):
    from hashlib import sha256
    from knowledge.processor.query_process.agent.grading import verdict

    outcome = verdict(grades)
    ok = outcome == (_EXPECTED[name] if enabled else "unknown")
    total = 0
    for goal, result in zip(intent.goals, grades, strict=True):
        ok &= goal == result.goal and not result.unavailable
        cid = str(9300000000000002 + 10 * _ITEMS.index(goal.item))
        doc = originals[cid]
        text = doc["content"]
        needed = _gold(name, goal.item) if enabled else {}
        for clip in result.citations:
            total += 1
            source = pool.evidence.get(clip.key)
            start = text.find(clip.text)
            ok &= (needed.pop(clip.text, None) == clip.polarity and not clip.semantic
                   and clip.goal == goal.key and clip.chunk_id == cid
                   and clip.key in rankings[goal.key]["selected"]
                   and source is not None and source.source == "local"
                   and source.chunk_id == cid and source.content == text
                   and source.title == doc["title"] and source.item_name == goal.item
                   and clip.digest == sha256(text.encode()).hexdigest()
                   and start >= 0 and clip.start == start and clip.end == start + len(clip.text))
        ok &= not needed
    return dict(ok=ok, outcome=outcome, citations=total)


def pair(name, intent, documents, queries, client):
    from knowledge.processor.query_process.agent.grading import grade
    from .bge_replay import _ranked

    plan, pool, rankings, request, rows = _ranked(intent, documents, queries, lite=client)
    originals = {d["chunk_id"]: d for d in documents}
    result = dict(searches=len(rows), hits=sum(len(r.candidates) for r in rows))
    attempts = [r.attempt for r in rows]
    for label, enabled in (("baseline", False), ("candidate", True)):
        grades = grade(intent, plan, pool, rankings, request, attempts=attempts, read_mode_paragraphs=enabled)
        result[label] = _check(name, intent, grades, pool, rankings, originals, enabled)
    return result


def compare(data):
    from .bge_milvus_store import load_corpus, open_lite

    documents, queries = verify_manifest(data)
    cases = questions()
    rows = {name: dict(error="not_run") for name in _EXPECTED}
    report = dict(ok=tuple(cases) == tuple(_EXPECTED), rows=rows, searches=0, hits=0, citations=0)
    try:
        with open_lite() as client:
            load_corpus(client, documents, markdown=True)
            for name in _EXPECTED:
                try:
                    row = pair(name, cases[name], documents, queries, client)
                except Exception:
                    rows[name] = dict(error="pair_failed")
                    report["ok"] = False
                    continue
                rows[name] = row
                report["searches"] += row["searches"]
                report["hits"] += row["hits"]
                report["citations"] += row["candidate"]["citations"]
                n = {"D3": 3, "D5": 5}.get(name, 4)
                if (row["searches"] != 4 or row["hits"] != 20
                        or row["baseline"] != dict(ok=True, outcome="unknown", citations=0)
                        or row["candidate"] != dict(ok=True, outcome=_EXPECTED[name], citations=n)):
                    report["ok"] = False
    except Exception:
        report.update(ok=False, error="database_failure")
    return report
