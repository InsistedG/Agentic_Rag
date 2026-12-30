"""TEST-272 / SC-272 从系列比较到两款设备重新取证，全程检查会话归属。"""
import pytest

from knowledge.test.query.memory_preview import create_preview
from knowledge.test.query.test_memory_preview import ORIGIN, VERSION, _dock_clients, ask, client
from knowledge.test.query.test_pending_delivery import PAIR


@pytest.mark.parametrize("stream", [True, False])
@pytest.mark.parametrize("question,choice", [
    ("A1 与 B 系列接口有什么区别？", "B2"),
    ("B 系列与 A1 接口有什么不同？", "B1"),
    ("请问 b系列和 a1 分别有哪些端口？", "B2"),
    ("对比 A1、B　系列的端口有哪些", "B1"),
    ("A1 和 B 系列有哪些接口？", "B1"),
])
def test_series_delivery_choice(isolated, monkeypatch, stream, question, choice):
    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c, client(app) as other:
        first = ask(c, question, stream=stream)
        sid = first["session_id"]
        path = f"/history/{sid}/focus"
        initial = c.get(path)
        assert first["outcome"] == "clarify" and initial.json()["target"] == PAIR
        assert all(n in first["answer"] for n in ("B1", "B2"))
        assert "A1" not in first["answer"] and "原片" not in first["answer"]
        assert other.get(path).status_code == 401
        assert ask(other, choice, stream=stream)["outcome"] == "clarify"
        assert other.get(path).status_code == 404
        assert ask(c, choice, stream=stream)["outcome"] == "clarify"
        trial = ask(c, choice + "？", sid, not stream)
        assert trial["outcome"] == "clarify" and not _dock_clients(app)
        assert c.get(path).headers[VERSION] == initial.headers[VERSION]
        result = ask(c, "选 " + choice, sid, stream)
        assert result["outcome"] == "facts" and result["answer"].count("原片") == 2
        assert c.get(path).json()["target"] is None
        assert c.get(path).headers[VERSION] != initial.headers[VERSION]
        origins = result["citation_origins"]
        assert len(origins) == 2 and {s["item"] for s in origins} == {"A1", choice}
        for origin in origins:
            name = origin["item"]
            literal, = app.state.lab.catalog(name, "embedding")
            assert literal in result["answer"]
            assert str(app.state.lab.entry(name, literal)["chunk_id"]) == origin["chunk_id"]
        assert ask(c, "再查一下", sid, not stream)["outcome"] == "clarify"
        assert _dock_clients(app)["embedding"] == 2


@pytest.mark.parametrize("stream", [True, False])
@pytest.mark.parametrize("bad", ["A1 与 B 系列和 C1 接口有什么区别？", "B系列 与 A1 接口和重量有何区别？"])
def test_series_delivery_reject(isolated, monkeypatch, stream, bad):
    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c:
        first = ask(c, bad, stream=stream)
        sid = first["session_id"]
        assert first["outcome"] == "clarify" and c.get(f"/history/{sid}/focus").json()["target"] is None
        assert ask(c, "选 B2", sid, not stream)["outcome"] == "clarify"
        assert not _dock_clients(app)
