"""核对真实切片经候选图交付的陈述和来源。"""
from . import bge_markdown as lab, bge_terminal


def _expected(name, intent):
    outcome = lab._EXPECTED[name]
    lines = [bge_terminal._HEADINGS[outcome]]
    origins = []
    # 正文优先呈现否决或冲突。相同原片可呈现多句，来源表只列一次。
    for item in sorted(intent.items, key=lambda k: not (k == name and outcome in ("no", "conflict"))):
        cid = str(9300000000000002 + lab._ITEMS.index(item) * 10)
        statements = lab._gold(name, item)
        if not statements:
            lines.append(f"{item} 的HDMI 与 VGA 同时输出（1080p 75Hz）未找到适用依据。")
            continue
        lines.extend(f"{text}〔{item} · 原片 {cid}〕" for text in statements)
        origins.append(dict(item=item, chunk_id=cid, hits=[dict(channel="embedding", round=1)]))
    done = ["路径与取证", "核对必要条件"]
    if name == "D3":
        done.extend(["定向补查 1", "复核条件 1"])
    done.extend(["整理可见证据", "核验陈述和来源", "答案已核验"])
    return dict(answer="\n\n".join(lines), status="completed", outcome=outcome, error="", done_list=done,
                running_list=[], citation_origins=sorted(origins, key=lambda r: r["item"]))


def submit(client, name, stream):
    if type(stream) is not bool or type(name) is not str or name not in lab._EXPECTED:
        raise ValueError("invalid_markdown_question")
    intent = lab.questions()[name]
    return bge_terminal.checked_submit(client, intent, stream, _expected(name, intent))


def verify_groups(client, index):
    from collections import Counter
    from knowledge.processor.query_process.agent.planning import search_text
    from .bge_bindings import hyde_text
    from .bge_milvus_probe import _Session

    cases = lab.questions()
    report = {"ok": True}
    tests = {key: [(name, stream) for name in lab._EXPECTED] for key, stream in (("sync", False), ("sse", True))}
    tests["switch"] = [("D5", False), ("D5-60", True), ("D5", False)]
    for group, calls in tests.items():
        target = _Session(client) if group == "switch" else client
        rows = []
        for name, stream in calls:
            start = len(index.search_log)
            row = dict(case=name, outcome=None, citations=0, origins=0)
            try:
                expected = [search_text(g) for g in cases[name].goals]
                if name == "D3":
                    expected.append(hyde_text())
                result = submit(target, name, stream)
                row.update(outcome=result["outcome"], citations=result["answer"].count(" · 原片 "),
                           origins=len(result["citation_origins"]))
                if (row["outcome"] != lab._EXPECTED[name] or row["origins"] != (3 if name == "D3" else 4)
                        or row["citations"] != row["origins"] + int(name == "D5")):
                    row["error"] = "invalid_evidence"
                if Counter(index.search_log[start:]) != Counter(expected):
                    row["error"] = "target_mismatch"
            except Exception:
                row["error"] = "terminal_failed"
            row["searches"] = len(index.search_log) - start
            rows.append(row)
        n, refs, origins = (sum(r[k] for r in rows) for k in ("searches", "citations", "origins"))
        totals = (3, 12, 14, 12) if group == "switch" else (8, 33, 32, 31)
        if (len(rows), n, refs, origins) != totals or any("error" in r for r in rows):
            report["ok"] = False
        report[group] = dict(rows=rows, searches=n, hits=5*n, citations=refs, origins=origins)
    return report
