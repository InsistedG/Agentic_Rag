"""多轮页答非所问时要让用户知道为何需重新提供完整问题。"""
import pytest

from knowledge.test.query.memory_preview import create_preview
from knowledge.test.query.test_memory_preview import ORIGIN, PENDING, _dock_clients, _dock_query, client
from knowledge.test.query.test_pending_delivery import COMPARE, MODE, PAIR, PART, _start
from knowledge.test.query.test_spoken_delivery import DOCK


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("first,target,label,value,expired", [
    (PENDING, DOCK, "扩展坞型号", "75Hz", "D2"),
    (PENDING, DOCK, "扩展坞型号", "B1", "D1"),
    (PENDING, DOCK, "扩展坞型号", "选 B2", "D1"),
    (COMPARE, PAIR, "对比型号", "D2", "B1"),
    (COMPARE, PAIR, "对比型号", "1080p", "B2"),
    (MODE, PART, "刷新率", "D4", "75Hz"),
    (MODE, PART, "刷新率", "1080p", "75Hz"),
    (MODE.replace("1080p", "75Hz"), dict(PART, mode="75Hz"), "分辨率", "120 赫兹", "1080p"),
])
def test_fill_mismatch_hint(isolated, monkeypatch, stream, first, target, label, value, expired):
    """TEST-186 / SC-186 错位短回复不冒充追问完成，不泄漏历史，明确说明需重发完整问题。"""
    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c:
        sid, path, focus = _start(c, first, target, stream)
        out = _dock_query(c, sid, focus, value, stream)
        assert out["outcome"] == "clarify"
        assert all(part in out["answer"] for part in (label, "已撤回", "重新发送完整问题"))
        assert not any(part in out["answer"] for part in ("原片", "A1", "D2", "H1", "S2", "75Hz"))
        fresh = c.get(path)
        assert fresh.json()["target"] is None
        assert _dock_query(c, sid, fresh, expired, stream)["outcome"] == "clarify"
        assert not _dock_clients(app)


@pytest.mark.parametrize("first,target", [(PENDING, DOCK), (COMPARE, PAIR), (MODE, PART)])
def test_fill_mismatch_switch(isolated, monkeypatch, first, target):
    """TEST-186 / SC-186 待补时问候不撤回，完整新查询仍能切题。"""
    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c:
        sid, path, focus = _start(c, first, target, True)
        greeting = _dock_query(c, sid, focus, "hi", True)
        assert greeting["outcome"] == "direct" and "已撤回" not in greeting["answer"]
        assert c.get(path).json()["target"] == target and not _dock_clients(app)
        result = _dock_query(c, sid, focus, "B2 的接口", False)
        assert result["outcome"] == "facts" and "已撤回" not in result["answer"]
        assert c.get(path).json()["target"]["item"] == "B2"
