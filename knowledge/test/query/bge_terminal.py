"""按冻结题目核对工作台两种传输。金标只用于验收，不能参与回答。"""
import json
import re

from .bge_cases import EXPECTED, cases, corpus, gold
from .bge_modes import mode_cases


_HEADINGS = {
    "no": "指定接法不可行。至少一个必要条件不满足。",
    "yes": "指定条件下可行。以下必要条件都有资料支持。",
    "unknown": "资料不足，尚无法确认。",
    "conflict": "资料冲突，尚无法确认。请核对对应版本的手册。",
    "facts": "已核实的接口规格",
}


# 60Hz 只认每份手册的第 0 片。判据独立于排序结果及原有 75Hz 金标。
_GOLD_60 = {
    "H1": "9100000000000021", "D1": "9100000000000031", "D2": "9100000000000041",
    "D3": "9100000000000051", "D5": "9100000000000061", "S1": "9100000000000071",
    "S2": "9100000000000081",
}


def _expected(case, intent, *, tables=False):
    if case.endswith("-60"):
        outcome = "yes"
        refs = {item: [_GOLD_60[item]] for item in intent.items}
    else:
        outcome = "unknown" if tables and case != "D5" else EXPECTED[case]
        refs = gold()
    if tables:
        # 这些型号的表格只能触发补查，正文仅可引用未改动的原片。
        for item in ("D1", "D2", "A1", "B2"):
            refs[item] = []
    docs = {(d["item_name"], d["chunk_id"]): d["content"] for d in corpus()}
    lines = [_HEADINGS[outcome]]
    origins = []
    # 独立否决或冲突在正文优先展示，来源列表按型号和字符串原片号排列。
    for item in sorted(intent.items, key=lambda name: not (name == case and outcome in ("no", "conflict"))):
        if not refs[item]:
            attribute = "接口" if case == "compare" else "HDMI 与 VGA 同时输出（1080p 75Hz）"
            lines.append(f"{item} 的{attribute}未找到适用依据。")
        for key in refs[item]:
            lines.append(f"{docs[item, key]}〔{item} · 原片 {key}〕")
            origins.append({"item": item, "chunk_id": key, "hits": [{"channel": "embedding", "round": 1}]})
    origins.sort(key=lambda label: (label["item"], label["chunk_id"]))
    done = ["路径与取证", "核对必要条件"]
    if outcome == "unknown":
        done.extend(["定向补查 1", "复核条件 1"])
    done.extend(["整理可见证据", "核验陈述和来源", "答案已核验"])
    expected = dict(answer="\n\n".join(lines), outcome=outcome, status="completed", error="",
                    done_list=done, running_list=[])
    if origins:
        expected["citation_origins"] = origins
    return expected


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate_json_field")
    return result


def _body(response, media):
    if response.status_code != 200 or response.headers.get("content-type", "").partition(";")[0] != media:
        raise ValueError("delivery_http")
    return response.content.decode("utf-8")


def _terminal(response, expected):
    done = expected["done_list"]
    permitted = [("ready", {})]
    for i in range(len(done) + 1):
        permitted.append(("progress", dict(status="processing", done_list=done[:i], running_list=done[i:i+1])))
    permitted.append(("node_log", {"msg": f"答案字数 {len(expected['answer'])}"}))

    # SSE 把单独的 CR 也视为换行，不能当作 JSON 内的可忽略空白。
    text = _body(response, "text/event-stream").replace("\r\n", "\n").replace("\r", "\n")
    if not text.endswith("\n\n"):
        raise ValueError("incomplete_sse")
    frames = []
    for block in text[:-2].split("\n\n"):
        name, data = block.split("\n")
        if not name.startswith("event: ") or not data.startswith("data: "):
            raise ValueError("invalid_sse_frame")
        frames.append((name[7:], json.loads(data[6:], object_pairs_hook=_unique)))
    if frames[:-1] != permitted or frames[-1][0] != "final":
        raise ValueError("invalid_sse_sequence")
    return frames[-1][1]


def submit(client, case, stream, *, tables=False, modes=False):
    """先核对实际响应，再为实验比较补齐零引文的空列表。"""
    if (type(case) is not str or any(type(flag) is not bool for flag in (stream, tables, modes))
            or (tables and modes)):
        raise ValueError("invalid_bge_delivery")
    questions = mode_cases() if modes else cases()
    if case not in questions:
        raise ValueError("invalid_bge_delivery")
    intent = questions[case]
    return checked_submit(client, intent, stream, _expected(case, intent, tables=tables))


def checked_submit(client, intent, stream, expected):
    """独立实验共用同一套 HTTP、SSE 与完整终态检查。"""
    response = client.post("/query", headers={"Prefer": 'include="citation-origins"'},
                           json={"query": intent.question, "is_stream": stream})
    row = json.loads(_body(response, "application/json"), object_pairs_hook=_unique)
    if not isinstance(row, dict):
        raise ValueError("invalid_query_response")
    session = row.pop("session_id", None)
    generation = row.pop("generation", None)
    if (type(session) is not str or not re.fullmatch("[0-9a-f]{48}", session)
            or type(generation) is not int or generation != 1
            or row.pop("message", None) != ("Query submitted" if stream else "处理完成")):
        raise ValueError("invalid_delivery_envelope")
    if stream:
        task = row.pop("task_id", None)
        if row or type(task) is not str or not re.fullmatch("q_[0-9a-f]{32}", task):
            raise ValueError("invalid_stream_submission")
        row = _terminal(client.get("/stream/" + task), expected)
    # 轮次要求整数。Python 的直接相等会把 true 或 1.0 当作 1。
    if json.dumps(row, sort_keys=True) != json.dumps(expected, sort_keys=True):
        raise ValueError("invalid_bge_terminal")
    row.setdefault("citation_origins", [])
    return row
