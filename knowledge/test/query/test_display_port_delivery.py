"""TEST-282 / SC-282 屏幕端口的明确标注只绑定角色，不能替代查证。"""
import json

import pytest

from knowledge.test.query.agent_samples import SamplePlanner
from knowledge.test.query.test_workbench_origins import FIELD, _post, preview


@pytest.fixture
def plans(monkeypatch):
    requests = []
    invoke = SamplePlanner.invoke

    def observe(planner, messages):
        requests.append(json.loads(messages[-1].content))
        return invoke(planner, messages)

    monkeypatch.setattr(SamplePlanner, "invoke", observe)
    return requests


def _question(screens, dock="D2", mode="，1080p 75Hz"):
    return f"H1 通过 {dock} 同时连接 {screens}{mode} 可行吗？"


@pytest.mark.parametrize("stream", [False, True], ids=["sync", "sse"])
@pytest.mark.parametrize("reverse", [False, True], ids=["vga-first", "hdmi-first"])
@pytest.mark.parametrize("dock,left,right,code,refs,hyde,kg", [
    ("D1", "S1", "S2", "no", 4, 0, 0),
    ("D2", "S1", "S2", "yes", 4, 0, 0),
    ("D3", "S1", "S2", "unknown", 3, 1, 0),
    ("D4", "S1", "S2", "no", 4, 1, 0),
    ("D5", "S1", "S2", "conflict", 5, 0, 0),
    ("D2", "S5", "S6", "yes", 4, 2, 1),
])
def test_display_port_delivery(preview, plans, stream, reverse, dock, left, right, code, refs, hyde, kg):
    """两种传输、两种顺序都核对原问、补查目标、执行消耗和每份手册的引用。"""
    app, client, _ = preview
    lab = app.state.lab
    baseline = _post(client, stream, _question(f"{left} 和 {right}", dock))
    assert baseline["outcome"] == code and len(baseline[FIELD]) == refs
    previous = lab.calls.copy()
    control = plans.copy()
    plans.clear()

    screens = f"{right}(HDMI) 和 {left}(VGA)" if reverse else f"{left}（VGA）和 {right}（HDMI）"
    question = _question(screens, dock)
    row = _post(client, stream, question)
    assert row["outcome"] == code and row["status"] == "completed"
    assert not row["error"] and not row["running_list"]
    assert row["answer"] == baseline["answer"] and row[FIELD] == baseline[FIELD]
    assert row["done_list"] == baseline["done_list"] and "答案已核验" in row["done_list"]
    assert ("重排剩余任务" in row["done_list"]) == bool(kg)
    assert ("复核条件 2" in row["done_list"]) == bool(kg)
    assert ("复核条件 1" in row["done_list"]) == bool(hyde)

    assert len(plans) == len(control) == 1 + kg
    assert plans[0] == {**control[0], "question": question}
    assert plans[1:] == control[1:]
    assert [(g["item"], g["attribute"], g["condition"]) for g in plans[0]["goals"]] == [
        ("H1", "双路输出", "1080p 75Hz"), (dock, "HDMI 与 VGA 同时输出", "1080p 75Hz"),
        (left, "VGA 输入", "1080p 75Hz"), (right, "HDMI 输入", "1080p 75Hz"),
    ]
    if kg:
        assert [g["item"] for g in plans[1]["goals"]] == ["S6"]
        assert [s["tool"] for s in plans[1]["allowed"]] == ["kg"]
    used = lab.calls - previous
    assert used == previous
    assert (used["embedding"], used["hyde"], used["kg_load"]) == (4, hyde, kg)
    assert (used["hyde_model"], used["kg_model"]) == (hyde, kg)

    expected = []
    for item in ("H1", dock, left, right):
        if item == "D3":
            continue
        channel, turn = {"D4": ("hyde", 2), "S5": ("hyde", 2), "S6": ("kg", 3)}.get(item, ("embedding", 1))
        for sentence in lab.catalog(item, channel):
            cid = str(lab.entry(item, sentence)["chunk_id"])
            assert f"{sentence}〔{item} · 原片 {cid}〕" in row["answer"]
            expected.append(dict(item=item, chunk_id=cid, hits=[dict(channel=channel, round=turn)]))
    assert row[FIELD] == sorted(expected, key=lambda r: (r["item"], r["chunk_id"]))
    assert row["answer"].count("原片") == refs


_SCREENS = "S2 ( hdmi ) 与 S1　（　vGa　）"
_FALLBACK = "目录内的型号与完整查询条件"


@pytest.mark.parametrize("stream", [False, True], ids=["sync", "sse"])
@pytest.mark.parametrize("question,missing", [
    (_question(_SCREENS, "扩展坞"), "扩展坞型号"),
    (_question(_SCREENS, mode="，75 赫兹"), "目标分辨率"),
    (_question(_SCREENS, mode="，1080p"), "刷新率"),
    (_question(_SCREENS, "扩展坞", ""), "扩展坞型号、目标分辨率、刷新率"),
    (_question("S1（HDMI）和 S2（VGA）"), _FALLBACK),
    (_question("S2 和 S1"), _FALLBACK),
    (_question("S1 和 S2(HDMI)"), _FALLBACK),
    (_question("S1(VGA) 和 S2"), _FALLBACK),
    (_question("S1(VGA) 和 S2(VGA)"), _FALLBACK),
    (_question("S1(DP) 和 S2(HDMI)"), _FALLBACK),
    (_question("S1(VGA）和 S2（HDMI)"), _FALLBACK),
    (_question("S1(VGA) 和 S6(HDMI)"), _FALLBACK),
    (_question("S5(VGA) 和 S6(HDMI)", "D1"), _FALLBACK),
    (_question("S1(VGA) 和 S1(HDMI)"), _FALLBACK),
    (_question("S1(VGA) 和 S2(HDMI)") + "还要 HDR", _FALLBACK),
    (_question("S1(VGA 转 HDMI) 和 S2(HDMI)"), _FALLBACK),
    (_question("S1(VGA) 和 S2(HDMI)", mode="，1080p 75Hz 或 60Hz"), _FALLBACK),
])
def test_display_port_no_dispatch(preview, plans, stream, question, missing):
    """缺项精确追问。错配、未经许可接法与额外限制不投递给模型或检索工具。"""
    app, client, _ = preview
    row = _post(client, stream, question)
    assert row["outcome"] == "clarify" and row["status"] == "completed"
    assert not row["error"] and not row["running_list"]
    assert FIELD not in row and "答案已核验" not in row["done_list"]
    assert not plans and not app.state.lab.calls
    assert row["answer"] == f"请补充或确认{missing}。"
