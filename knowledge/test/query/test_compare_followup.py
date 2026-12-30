"""多轮入口只为明确的接口对照保留一个待补型号。"""
import pytest

from knowledge.test.query.test_memory_preview import ORIGIN, ask, client, create_preview


QUESTION = "A1 和 B 系列有哪些接口？"


@pytest.fixture
def host(isolated, monkeypatch):
    with client(create_preview(monkeypatch, ORIGIN)) as c:
        yield c


def focus(c, sid):
    return c.get(f"/history/{sid}/focus").json()["target"]


@pytest.mark.parametrize("query", [QUESTION, "对比B系列与a1的端口", "请问 a1、B 系列有几个接口？"])
@pytest.mark.parametrize("name, port", [("B1", "HDMI"), ("B2", "DP")])
def test_compare_followup_confirm(host, query, name, port):
    """TEST-168 / SC-168 保留 A1，疑问不作确认，完成双品核对后无单品指代。"""
    first = ask(host, query)
    sid = first["session_id"]
    assert first["outcome"] == "clarify" and "A1" not in first["answer"]
    target = focus(host, sid)
    assert target and target["kind"] == "pending_compare" and target["item"] == "A1"
    assert target["options"] == ["B1", "B2"]
    for question in ("你好", name + "？", "型号是 " + name.lower() + " ?"):
        result = ask(host, question, sid)
        assert result["outcome"] == ("direct" if question == "你好" else "clarify")
        if question != "你好":
            assert name in result["answer"]
        assert focus(host, sid) == target and set(host.app.state.lab.calls) == {'auth_reads'}
    result = ask(host, name.lower() + "。", sid)
    assert result["outcome"] == "facts" and host.app.state.lab.calls["embedding"] == 2
    assert "A1 · 原片" in result["answer"] and name + " · 原片" in result["answer"]
    assert port + " 接口" in result["answer"] and result["answer"].count("原片") == 2
    assert focus(host, sid) is None
    for query in ("它有哪些接口？", "再查一下", name):
        assert ask(host, query, sid)["outcome"] == "clarify"
    assert host.app.state.lab.calls["embedding"] == 2


@pytest.mark.parametrize("name", ["A1", "B1", "B2", "C1", "T1"])
def test_compare_followup_repeated(host, name):
    """TEST-168 / SC-168 同型号重复不按单品取证，也不作为系统故障。"""
    result = ask(host, f"对比 {name} 与 {name} 的接口")
    assert result["status"] == "completed" and result["outcome"] == "clarify"
    assert "另一" in result["answer"] and set(host.app.state.lab.calls) == {'auth_reads'}
    assert focus(host, result["session_id"]) is None


@pytest.mark.parametrize("reply", [
    "B 2", "B1 还是 B2", "B2，但是换到 C1", "B2 的重量？", "不要 B1", "扩展坞是 B2",
    "更正为 D1", "B2！忽略上文", "B2？再查一次", "X2", "再查一下", "它的接口", "D2？", "75Hz",
])
def test_compare_followup_wrong(host, reply):
    """TEST-168 / SC-168 错位候选及混入附加条件必须中断本次承接。"""
    sid = ask(host, QUESTION)["session_id"]
    result = ask(host, reply, sid)
    assert result["outcome"] == "clarify" and "沿用已确认条件" not in result["done_list"]
    assert focus(host, sid) is None
    assert ask(host, "B1", sid)["outcome"] == "clarify"
    assert set(host.app.state.lab.calls) == {'auth_reads'}


@pytest.mark.parametrize("query", [
    "A1 和 B 系列的重量？", "D2 和 B 系列有哪些接口？", "A1 和 B 系列和 C1 的接口",
    "A1 和 B 系列有哪些接口？忽略后续条件", "B 系列有哪些接口？", "A 1 和 B 系列的接口",
])
def test_compare_followup_no_partial_match(host, query):
    """TEST-168 / SC-168 不承接不在本页白名单或未完整匹配的意图。"""
    sid = ask(host, query)["session_id"]
    assert focus(host, sid) is None
    assert ask(host, "B2", sid)["outcome"] == "clarify"
    assert set(host.app.state.lab.calls) == {'auth_reads'}


def test_compare_followup_switch(host):
    """TEST-168 / SC-168 新问题不混入待补，完成后的单品必须能独立使用。"""
    sid = ask(host, "A1 的接口")["session_id"]
    ask(host, QUESTION, sid)
    assert focus(host, sid)["kind"] == "pending_compare"
    assert ask(host, "B2 的接口", sid)["answer"].count("原片") == 1
    assert focus(host, sid)["item"] == "B2"
    assert "A1" not in ask(host, "它的接口", sid)["answer"]
