"""TEST-254 / SC-254 在工作台实际比较原始口语与同条件标准问法。"""
import json

import pytest

from knowledge.test.query.agent_samples import SamplePlanner
from knowledge.test.query.test_workbench_origins import FIELD, _post, preview


def _standard(dock, mode="1080p 75Hz", screens="S1 和 S2"):
    return f"H1 通过 {dock} 同时连接 {screens}，{mode} 可行吗？"


# 问句、独立对照、应有终态、原片数与调用数（向量、HyDE、图谱、规划）。
_NONE = (0, 0, 0, 0)
_FIRST = (4, 0, 0, 1)
_RETRY = (4, 1, 0, 1)
CASES = [
    ("请问，H1 经 D1 同时接 S1 和 S2，1080p 75Hz 可行吗？", _standard("D1"), "no", 4, _FIRST),
    ("H1 通过 D2 同时连接 S1 和 S2，1080p 75 赫兹 能用吗？", _standard("D2"), "yes", 4, _FIRST),
    ("H1 经 D3 同时接 S1 与 S2，1080p 75Hz 可以吗？", _standard("D3"), "unknown", 3, _RETRY),
    ("请问H1通过D4同时接S1和S2，1080p75赫兹", _standard("D4"), "no", 4, _RETRY),
    ("h1 经 d5 同时接 s1 和 s2 1080 P 75 Hz 能用吗?", _standard("D5"), "conflict", 5, _FIRST),
    ("请问，h1 经 d2 同时接 s5 和 s6，1080p 75 赫兹 能用吗？",
     _standard("D2", screens="S5 和 S6"), "yes", 4, (4, 2, 1, 2)),
    ("请问 H1 经 D2 同时接 S1 与 S2，1080p 能用吗？", _standard("D2", "1080p"), "clarify", 0, _NONE),
    ("H1 经 D2 同时接 S1 和 S2，75 赫兹 能用吗？", _standard("D2", "75Hz"), "clarify", 0, _NONE),
    ("请问,H1 通过扩展坞同时连接 S1 和 S2，1080p 75赫兹 能用吗？", _standard("扩展坞"), "clarify", 0, _NONE),
    ("请问 H1 经 D2 同时接 S1 和 S2，1080p 7 5赫兹 能用吗？", _standard("D2", "1080p 7 5Hz"), "clarify", 0, _NONE),
    ("H1 经 D2 同时接 S1 和 S2，1080p 75赫兹 能用吗？还需 HDR", _standard("D2") + "还需 HDR", "clarify", 0, _NONE),
    ("H1 经 D2 同时接 S2 与 S1，1080p 75赫兹 能用吗？", _standard("D2", screens="S2 和 S1"), "clarify", 0, _NONE),
]


@pytest.mark.parametrize("stream", [False, True], ids=["sync", "sse"])
@pytest.mark.parametrize("case", range(len(CASES)), ids=[f"P{i:02}" for i in range(1, len(CASES) + 1)])
def test_display_delivery(preview, monkeypatch, stream, case):
    """TEST-254 / SC-254 判据冻结，原问传给规划器，拒绝项零派发，实际引用和工具用量与对照相同。"""
    app, client, _ = preview
    lab = app.state.lab
    requests = []
    invoke = SamplePlanner.invoke

    def observe(planner, messages):
        requests.append(json.loads(messages[-1].content))
        return invoke(planner, messages)

    monkeypatch.setattr(SamplePlanner, "invoke", observe)
    question, control, expected, refs, counts = CASES[case]
    baseline = _post(client, stream, control)
    assert baseline["outcome"] == expected
    previous = lab.calls.copy()
    assert len(requests) == counts[-1]
    requests.clear()
    row = _post(client, stream, question)
    used = lab.calls - previous
    actual = (used["embedding"], used["hyde"], used["kg_load"], len(requests))
    print("DISPLAY", case + 1, "sse" if stream else "sync", row["outcome"],
          actual, len(row.get(FIELD, [])), row["answer"] == baseline["answer"])
    assert row["status"] == "completed" and not row["error"] and not row["running_list"]
    assert row["outcome"] == expected and row["answer"] == baseline["answer"]
    assert row["done_list"] == baseline["done_list"] and row.get(FIELD) == baseline.get(FIELD)
    assert len(row.get(FIELD, [])) == refs == row["answer"].count("原片")
    assert used == previous and actual == counts
    if counts[-1]:
        assert requests[0]["question"] == question
        assert [g["item"] for g in requests[0]["goals"]] == [
            "H1", f"D{case + 1}" if case < 5 else "D2", *(("S5", "S6") if case == 5 else ("S1", "S2"))]
        assert all(g["condition"] == "1080p 75Hz" for g in requests[0]["goals"])
        assert "答案已核验" in row["done_list"]
    else:
        assert not requests and FIELD not in row and not used["encode"]
