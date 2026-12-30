"""SPEC-139 · 合成目录与真实候选会话，直接核对回执和当前设备。"""
from fastapi.testclient import TestClient
import pytest

from knowledge.test.query.decision_samples import chain
from knowledge.test.query.test_catalog_session_http import focus, send, submit_result


ORIGIN = "http://127.0.0.1:18780"
PAGE = "/front/chat.html"


@pytest.fixture
def client(isolated, monkeypatch):
    from knowledge.test.query.b1_lab_preview import create_preview

    app = create_preview(monkeypatch, ORIGIN)
    with TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}) as c:
        yield c
    assert app.state.session_service._closed


@pytest.mark.parametrize("stream", [True, False])
@pytest.mark.parametrize("rate", [60, 75])
@pytest.mark.parametrize("dock", ["D1", "D2", "D6", "D7", "D8"])
def test_scenario(client, stream, rate, dock):
    """TEST-447 / SC-447 · 同一输入的同步与 SSE 都须给出真实原片、轮次和当前设备。"""
    mode = f"1080p {rate}Hz"
    sid, row = submit_result(client, f"H1 通过 {dock} 同时连接 S1 和 S2，{mode} 可行吗？", stream)
    assert list(client.cookies) == ["b1_lab_18780"]
    code = "unknown" if dock == "D6" else ("no" if dock == "D1" and rate == 75 else "yes")
    assert row["outcome"] == code
    assert "重排剩余任务" not in row["done_list"]
    assert row["done_list"].count("定向补查 1") == 1
    assert row["done_list"].count("定向补查 2") == int(dock in ("D1", "D2", "D6"))
    lab = client.app.state.lab
    assert lab.calls["embedding"] == 4 and lab.calls["hyde"] == 2
    assert lab.calls["kg_model"] == int(dock in ("D1", "D2", "D6"))
    expected = {"H1": ("embedding", 1), "S1": ("hyde", 2), "S2": ("embedding", 1)}
    if dock != "D6":
        expected[dock] = ("kg", 3) if dock in ("D1", "D2") else ("embedding", 1)
    assert len(row["citation_origins"]) == row["answer"].count("原片") == len(expected)
    assert {x["item"] for x in row["citation_origins"]} == set(expected)
    for ref in row["citation_origins"]:
        item = ref["item"]
        tool, turn = expected[item]
        assert ref["hits"] == [{"channel": tool, "round": turn}]
        text, = [s for s in lab.catalog(item, tool) if mode in s]
        assert text in row["answer"] and ref["chunk_id"] == str(lab.entry(item, text)["chunk_id"])
    assert "所有显示模式" not in str(row) and "SYNTHETIC" not in str(row)
    target = focus(client, sid).json()["target"]
    if dock in ("D6", "D7"):
        assert target is None
        _, again = submit_result(client, "再查一下", not stream, sid)
        assert again["outcome"] == "clarify" and lab.calls["embedding"] == 4
    else:
        assert target["item"] == dock and target["mode"] == mode
        _, again = submit_result(client, "再查一下", not stream, sid)
        assert again["answer"] == row["answer"] and lab.calls["embedding"] == 8


def test_change_forget_and_refill(client):
    """TEST-447 / SC-447 · 更正、失效、补齐与撤回均由服务器控制。"""
    sid = None
    for i, (text, code, item) in enumerate([
        (chain("D1").question, "no", "D1"), ("改为 60 Hz", "yes", "D1"),
        ("更正为 D7", "yes", None), ("再查一下", "clarify", None),
        (chain("D1").question.replace("D1", "扩展坞"), "clarify", "pending"),
        ("D8", "yes", "D8"), ("忘记设备", "forgotten", None), ("再查一下", "clarify", None),
    ]):
        sid, row = submit_result(client, text, bool(i % 2), sid)
        assert row["outcome"] == code
        target = focus(client, sid).json()["target"]
        if item == "pending":
            assert target["kind"] == item
        else:
            assert (target and target["item"]) == item


def test_isolation_and_stale(client):
    """TEST-447 / SC-447 · 旧版本不能更正，另一个会话和未绑定型号不使用同一目标。"""
    sid, _ = submit_result(client, chain("D2").question, True)
    version = focus(client, sid).headers["X-Device-Version"]
    _, row = submit_result(client, "改为 60 Hz", False, sid)
    assert row["outcome"] == "yes"
    assert send(client, "忘记设备", sid, version=version).status_code == 409
    for q in ("再查一下", chain("D4").question):
        other, row = submit_result(client, q, False)
        assert other != sid and row["outcome"] == "clarify" and not focus(client, other).json()["target"]
    assert focus(client, sid).json()["target"]["mode"] == "1080p 60Hz"
    assert client.app.state.lab.calls["embedding"] == 8
