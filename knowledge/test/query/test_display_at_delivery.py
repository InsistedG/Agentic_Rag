"""SPEC-135 · 经单轮工作台与多轮目录核验同频异议。"""
import pytest

from knowledge.api.app import create_agent_app
from knowledge.api.session_workbench import create_session_workbench
from knowledge.processor.query_process.agent.catalog import B1Catalog
from knowledge.test.query.decision_samples import DecisionLab, chain, chapters
from knowledge.test.query.test_agent_query_service import _build
from knowledge.test.query.test_catalog_session_http import consume, focus, send
from knowledge.test.query.test_query_delivery import browser


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("session", [False, True])
@pytest.mark.parametrize("item,case", [
    ("D1", "opposite"), ("D2", "opposite"), ("H1", "opposite"), ("S1", "opposite"),
    ("S2", "opposite"), ("D2", "mode"), ("D2", "question"), ("D2", "withdrawn"),
    ("D2", "example"), ("D2", "same"),
])
def test_at_delivery(controls, monkeypatch, stream, session, item, case):
    """TEST-437 / SC-437 · 未决反向说明不可生成单侧结论、引文或设备记忆。"""
    dock = "D1" if item == "D1" else "D2"
    intent = chain(dock)
    primary, = chapters(item, "embedding")
    negative = dock == "D1"
    variant = primary.replace("1080p 75Hz", "1080p＠75 赫兹" if stream else "1080p@75Hz")
    if case != "same":
        variant = (variant.replace("不支持", "支持") if negative
                   else variant.replace("支持", "不支持"))
    if case == "mode":
        variant = variant.replace("75", "60")
    elif case == "question":
        variant = variant[:-1] + "？"
    elif case == "withdrawn":
        variant += "上述结论已撤回。"
    elif case == "example":
        variant = "以下示例。" + variant

    def catalog(name, tool):
        original = chapters(name, tool)
        return [*original, variant] if item == name and tool == "embedding" else original

    lab = DecisionLab(catalog)
    lab.install(monkeypatch)
    book = B1Catalog(layouts=(intent.items,))
    query = _build(catalog=book)
    app = (create_session_workbench(query=query, show_origins=True) if session else
           create_agent_app(service=query, public_catalog=book, simulated=True, show_origins=True))
    with browser(app) as c:
        row = send(c, intent.question.replace("p 75", "p@75"), stream=stream).json()
        sid = row["session_id"]
        if stream:
            assert "answer" not in row and "citation_origins" not in row
            row = consume(c, row["task_id"])[-1][1]
        assert row["status"] == "completed"
        expected = set(intent.items)
        if case == "opposite":
            assert row["outcome"] == "unknown" and primary not in row["answer"]
            expected.remove(item)
        else:
            assert row["outcome"] == "yes" and primary in row["answer"]
        assert str(lab.entry(item, variant)["chunk_id"]) not in str(row) and variant not in str(row)
        assert len(row["citation_origins"]) == row["answer"].count(" · 原片 ") == len(expected)
        assert {x["item"] for x in row["citation_origins"]} == expected
        for origin in row["citation_origins"]:
            name = origin["item"]
            original, = chapters(name, "embedding")
            assert origin["chunk_id"] == str(lab.entry(name, original)["chunk_id"])
            assert original in row["answer"]
        if session:
            saved = focus(c, sid)
            target = saved.json()["target"]
            if case == "opposite":
                assert target is None
            else:
                assert target["item"] == dock and target["mode"] == "1080p 75Hz"
            again = send(c, "再查一下", sid, version=saved.headers["X-Device-Version"]).json()
            assert again["outcome"] == ("clarify" if case == "opposite" else "yes")
            if case == "opposite":
                assert "citation_origins" not in again and "原片" not in again["answer"]
            else:
                assert again["answer"] == row["answer"]
    assert not controls.docs
