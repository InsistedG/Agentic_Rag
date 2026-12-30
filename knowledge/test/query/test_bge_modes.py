"""SC-338 / TEST-338 固定题序及双传输的逐题原片，检查同一设备切换刷新率。"""
import json

import httpx
import pytest

from knowledge.test.query.bge_cases import cases, corpus, gold
from knowledge.test.query.decision_samples import chain

_DOCKS = ("D1", "D2", "D3", "D5")


def test_mode_cases_only_append_60hz_questions():
    from knowledge.test.query.bge_modes import mode_cases

    base, docs, refs = cases(), corpus(), gold()
    questions = mode_cases()
    assert tuple(questions) == (*_DOCKS, "compare", "D1-60", "D2-60", "D3-60", "D5-60")
    assert {case: questions[case] for case in base} == base
    for dock in _DOCKS:
        intent = questions[f"{dock}-60"]
        assert intent == chain(dock, "1080p 60Hz")
        assert intent.question == base[dock].question.replace("75Hz", "60Hz")
        assert intent.items == base[dock].items
        assert [goal.condition for goal in intent.goals] == ["1080p 60Hz"] * 4

    questions.clear()
    assert len(mode_cases()) == 9
    assert (cases(), corpus(), gold()) == (base, docs, refs)


@pytest.mark.parametrize("case, stream, options", [
    ("D1-60", True, {}), ("D1-60", False, {"tables": True}),
    ("D1", False, {"modes": True, "tables": True}),
    ("D1", 1, {"modes": True}), ("D1", False, {"tables": 0, "modes": True}),
    ("D1", False, {"modes": 1}), ("D1", False, {"modes": None}),
    ("D4-60", False, {"modes": True}), ("D3-75", False, {"modes": True}),
    ("D3-60 ", True, {"modes": True}), ([], True, {"modes": True}),
])
def test_reject_before_submission(case, stream, options):
    from knowledge.test.query.bge_terminal import submit

    with pytest.raises(ValueError, match="invalid_bge_delivery"):
        submit(None, case, stream, **options)


def _answer(dock):
    # 在测试中直接冻结 60Hz 文本和原片号，不调用被测模块生成期望值。
    dock_keys = {"D1": "9100000000000031", "D2": "9100000000000041",
                 "D3": "9100000000000051", "D5": "9100000000000061"}
    docs = [
        ("H1", "9100000000000021", "双路输出"),
        (dock, dock_keys[dock], "HDMI 与 VGA 同时输出"),
        ("S1", "9100000000000071", "VGA 输入"),
        ("S2", "9100000000000081", "HDMI 输入"),
    ]
    lines = ["指定条件下可行。以下必要条件都有资料支持。"]
    lines.extend(f"{item} 在 1080p 60Hz 下支持 {attr}。〔{item} · 原片 {key}〕" for item, key, attr in docs)
    origins = [dict(item=item, chunk_id=key, hits=[dict(channel="embedding", round=1)])
               for item, key, _ in sorted(docs)]
    return dict(answer="\n\n".join(lines), citation_origins=origins, outcome="yes",
                status="completed", error="", running_list=[],
                done_list=["路径与取证", "核对必要条件", "整理可见证据", "核验陈述和来源", "答案已核验"])


def _deliver(case, stream, row):
    from knowledge.test.query.bge_modes import mode_cases
    from knowledge.test.query.bge_terminal import submit

    expected = _answer(case.split("-")[0])
    task = "q_" + "b" * 32

    def send(request):
        if request.method == "POST":
            assert request.url.path == "/query"
            assert request.headers["Prefer"] == 'include="citation-origins"'
            assert json.loads(request.content) == {"query": mode_cases()[case].question, "is_stream": stream}
            body = dict(session_id="a" * 48, generation=1, message="Query submitted" if stream else "处理完成")
            body.update({"task_id": task} if stream else row)
            return httpx.Response(200, json=body)
        assert stream and request.url.path == "/stream/" + task
        # 保持前置事件正确，只篡改 final，避免错误仅被字数或步骤检查拦下。
        done = expected["done_list"]
        frames = [("ready", {})]
        for i in range(len(done) + 1):
            frames.append(("progress", dict(status="processing", done_list=done[:i], running_list=done[i:i+1])))
        frames.append(("node_log", {"msg": f"答案字数 {len(expected['answer'])}"}))
        frames.append(("final", row))
        text = "".join(f"event: {name}\ndata: {json.dumps(payload)}\n\n" for name, payload in frames)
        return httpx.Response(200, text=text, headers={"Content-Type": "text/event-stream"})

    with httpx.Client(transport=httpx.MockTransport(send), base_url="https://testserver") as client:
        return submit(client, case, stream, modes=True)


@pytest.mark.parametrize("dock", _DOCKS)
@pytest.mark.parametrize("stream", [False, True])
def test_exact_60hz_terminal(dock, stream):
    assert _deliver(f"{dock}-60", stream, _answer(dock)) == _answer(dock)


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("fault", [
    "75Hz", "answer_id", "old_id", "numeric", "model", "channel", "retry", "bool", "float",
    "missing", "extra", "steps", "outcome", "other_case", "old_case",
])
def test_reject_incorrect_mode_terminal(stream, fault):
    row = _answer("D2")
    refs = row["citation_origins"]
    dock = refs[0]
    key = dock["chunk_id"]
    old = gold()["D2"][0]
    if fault in ("75Hz", "old_case"):
        row["answer"] = row["answer"].replace("60Hz", "75Hz")
    if fault == "old_case":
        # D2 两种条件都肯定，仅检查结论和引文总数会误放。
        for ref in refs:
            stale = gold()[ref["item"]][0]
            row["answer"] = row["answer"].replace(ref["chunk_id"], stale)
            ref["chunk_id"] = stale
    if fault == "answer_id":
        row["answer"] = row["answer"].replace(key, old)
    if fault == "old_id":
        dock["chunk_id"] = old
    if fault == "numeric":
        dock["chunk_id"] = int(key)
    if fault == "model":
        dock["item"] = "D3"
    if fault == "channel":
        dock["hits"][0]["channel"] = "hyde"
    if fault in ("retry", "bool", "float"):
        dock["hits"][0]["round"] = {"retry": 2, "bool": True, "float": 1.0}[fault]
    if fault == "missing":
        refs.pop()
    if fault == "extra":
        refs.append(dock)
    if fault == "steps":
        row["done_list"][2:2] = ["定向补查 1", "复核条件 1"]
    if fault == "outcome":
        row["outcome"] = "unknown"
    if fault == "other_case":
        row = _answer("D3")
    if fault == "old_case":
        assert _deliver("D2", stream, row) == row
    with pytest.raises(ValueError, match="invalid_bge_terminal"):
        _deliver("D2-60", stream, row)
