"""TEST-267 / SC-267 同一模式写成赫兹时，手册异议须阻断答案与会话写入。"""
import json

import pytest

from knowledge.test.query.decision_samples import chain
from knowledge.test.query.memory_preview import create_preview
from knowledge.test.query.test_memory_preview import ORIGIN, ask, client


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("device,case", [
    ("D2", "opposite"), ("D1", "opposite"), ("H1", "opposite"),
    ("S1", "opposite"), ("S2", "opposite"), ("D2", "other_mode"),
    ("D2", "question"), ("D2", "withdrawn"),
])
def test_hertz_delivery(isolated, monkeypatch, device, case, stream):
    """TEST-267 / SC-267 只阻断受影响的目标。额外说明不成为独立证据或会话条件。"""
    app = create_preview(monkeypatch, ORIGIN)
    lab = app.state.lab
    catalog = lab.catalog
    dock = "D1" if device == "D1" else "D2"
    literal, = catalog(device, "embedding")
    opposite = literal.replace("75Hz", "75 赫兹")
    opposite = opposite.replace("不支持", "支持") if dock == "D1" else opposite.replace("支持", "不支持")
    if case == "other_mode":
        opposite = opposite.replace("75 赫兹", "120 赫兹")
    elif case == "question":
        opposite = opposite[:-1] + "？"
    elif case == "withdrawn":
        opposite += "上述结论已撤回。"

    def changed(item, channel):
        rows = catalog(item, channel)
        return [*rows, opposite] if item == device and channel == "embedding" else rows

    monkeypatch.setattr(lab, "catalog", changed)
    with client(app) as c:
        result = ask(c, chain(dock).question, stream=stream)
        sid = result["session_id"]
        target = c.get(f"/history/{sid}/focus").json()["target"]
        answer = result["answer"]
        public = json.dumps(result, ensure_ascii=False)
        sources = result["citation_origins"]
        print("HERTZ", stream, device, case, result["outcome"], len(sources), bool(target))
        assert result["status"] == "completed"
        assert opposite not in public and str(lab.entry(device, opposite)["chunk_id"]) not in public
        expected = {"H1", dock, "S1", "S2"}
        if case == "opposite":
            assert result["outcome"] == "unknown" and target is None
            assert literal not in answer and "更新会话目标" not in result["done_list"]
            expected.remove(device)
            assert ask(c, "再查一下", sid, not stream)["outcome"] == "clarify"
        else:
            assert result["outcome"] == "yes" and target["item"] == "D2"
            assert ask(c, "再查一下", sid, not stream)["answer"] == answer
        assert len(sources) == answer.count("原片") == len(expected)
        assert {row["item"] for row in sources} == expected
        for row in sources:
            name = row["item"]
            original, = catalog(name, "embedding")
            assert original in answer
            assert row["chunk_id"] == str(lab.entry(name, original)["chunk_id"])
