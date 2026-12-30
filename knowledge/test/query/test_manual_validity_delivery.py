"""手册有效性从本机合成检索响应经候选决策、会话和 ASGI 两种交付入口验证。"""
import json

import pytest

from knowledge.test.query.decision_samples import chain
from knowledge.test.query.memory_preview import create_preview
from knowledge.test.query.test_memory_preview import ORIGIN, VERSION, _dock_headers, ask, client


def _delivered(c, sid, focus, question, stream, forbidden):
    raw = c.post("/query", headers=_dock_headers(focus),
                 json={"session_id": sid, "query": question, "is_stream": stream})
    assert raw.status_code == 200
    result = raw.json()
    assert result["session_id"] == sid and result["generation"] == focus.json()["generation"]
    payload = raw.text
    if stream:
        frames = c.get("/stream/" + result["task_id"]).text
        assert frames.count("event: final") == 1 and "event: delta" not in frames
        before, final = frames.split("event: final\ndata: ")
        assert "event: progress" in before and "原片" not in before
        result = json.loads(final)
        payload += frames
    assert result["status"] == "completed" and not result["running_list"]
    assert result["outcome"] == "unknown"
    assert all(value not in payload and value not in result["answer"] for value in forbidden)
    assert "更新会话目标" not in result["done_list"]
    return result


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("item,title,code", [
    ("D2", "D2 模拟手册（已作废）", "yes"),
    ("D1", "D1 模拟手册（错误示例）", "no"),
    ("A1", "A1 模拟手册（已作废）", "facts"),
])
def test_manual_validity_delivery_retired(isolated, monkeypatch, stream, item, title, code):
    """TEST-198 / SC-198 重查不复用旧答案，重新指定设备时撤去旧目标，不能引用失效原文。"""
    app = create_preview(monkeypatch, ORIGIN)
    question = "A1 有哪些接口？" if item == "A1" else chain(item).question
    with client(app) as c:
        old = ask(c, question, stream=not stream)
        assert old["outcome"] == code
        sid, lab = old["session_id"], app.state.lab
        path = f"/history/{sid}/focus"
        saved = c.get(path)
        assert saved.json()["target"]["item"] == item
        original = lab.entry
        sentence, = lab.catalog(item, "embedding")
        number = str(original(item, sentence)["chunk_id"])
        assert sentence in old["answer"] and number in old["answer"]

        def entry(name, text):
            row = original(name, text)
            return dict(row, title=title) if name == item else row

        monkeypatch.setattr(lab, "entry", entry)
        for text in ("再查一下", question):
            result = _delivered(c, sid, saved, text, stream, [title, number, sentence, f"{item} · 原片"])
            assert result["answer"].count("原片") == (0 if item == "A1" else 3)
            current = c.get(path)
            if text == "再查一下":
                assert current.json() == saved.json() and current.headers[VERSION] == saved.headers[VERSION]
            else:
                assert current.json()["target"] is None and current.headers[VERSION] != saved.headers[VERSION]
        assert ask(c, "再查一下", sid)["outcome"] == "clarify"


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("item,verb", [("D2", "不能"), ("D1", "可以")])
def test_manual_validity_delivery_mode_first(isolated, monkeypatch, stream, item, verb):
    """TEST-198 / SC-198 模式前置的相反说明在首轮出现即阻断正反两向，不发布歧义原片。"""
    app = create_preview(monkeypatch, ORIGIN)
    lab = app.state.lab
    extra = f"在 1080p 75Hz 下，{item} 的 HDMI 与 VGA {verb}同时输出。"
    catalog = lab.catalog

    def changed(name, channel):
        docs = catalog(name, channel)
        return [*docs, extra] if name == item and channel == "embedding" else docs

    with client(app) as c:
        old = ask(c, chain(item).question, stream=not stream)
        assert old["outcome"] == ("yes" if item == "D2" else "no")
        sid = old["session_id"]
        path = f"/history/{sid}/focus"
        saved = c.get(path)
        sentence, = catalog(item, "embedding")
        monkeypatch.setattr(lab, "catalog", changed)
        ids = [str(lab.entry(item, text)["chunk_id"]) for text in (extra, sentence)]
        result = _delivered(c, sid, saved, chain(item).question, stream,
                            [extra, sentence, *ids, f"{item} · 原片"])
        assert "定向补查 1" in result["done_list"] and result["answer"].count("原片") == 3
        assert c.get(path).json()["target"] is None
        assert ask(c, "再查一下", sid, not stream)["outcome"] == "clarify"


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("marked_first", [False, True])
def test_manual_validity_delivery_duplicate(isolated, monkeypatch, stream, marked_first):
    """TEST-198 / SC-198 同一原片的正常标题和错误示例同时命中，换序和后续正常补查均不得恢复结论。"""
    app = create_preview(monkeypatch, ORIGIN)
    lab = app.state.lab
    search = lab.hybrid_search
    title = "错误示例"
    sentence, = lab.catalog("D2", "embedding")
    number = str(lab.entry("D2", sentence)["chunk_id"])

    def duplicate(**options):
        hits = search(**options)
        if options["collection_name"] == "chunks" and not lab.calls["hyde"]:
            for row in hits[0]:
                if row["entity"]["item_name"] == "D2":
                    marked = dict(row, entity=dict(row["entity"], title=title))
                    hits[0].insert(0 if marked_first else len(hits[0]), marked)
                    break
        return hits

    with client(app) as c:
        sid = ask(c, "你好")["session_id"]
        path = f"/history/{sid}/focus"
        with monkeypatch.context() as patch:
            patch.setattr(lab, "hybrid_search", duplicate)
            result = _delivered(c, sid, c.get(path), chain("D2").question, stream,
                                [title, sentence, number, "D2 · 原片"])
            assert lab.calls["hyde"] == 1
            assert result["answer"].count("原片") == 3 and c.get(path).json()["target"] is None
        # 新运行的正常原片不能被前一运行的错误标题永久屏蔽。
        valid = ask(c, chain("D2").question, sid, not stream)
        assert valid["outcome"] == "yes" and number in valid["answer"]
        assert c.get(path).json()["target"]["item"] == "D2"


@pytest.mark.parametrize("stream", [False, True])
def test_manual_validity_delivery_independent(isolated, monkeypatch, stream):
    """TEST-198 / SC-198 排首位的错误示例不得盖过另一份有效原片，后续单品和缺证查询不受影响。"""
    app = create_preview(monkeypatch, ORIGIN)
    lab = app.state.lab
    catalog, entry = lab.catalog, lab.entry
    valid, = catalog("D2", "embedding")
    invalid = valid.replace("下支持", "下不支持")
    good_id, bad_id = (str(entry("D2", text)["chunk_id"]) for text in (valid, invalid))

    def separate(name, channel):
        return [invalid, valid] if name == "D2" else catalog(name, channel)

    def marked(name, text):
        row = entry(name, text)
        return dict(row, title="错误示例：双屏输出") if text == invalid else row

    monkeypatch.setattr(lab, "catalog", separate)
    monkeypatch.setattr(lab, "entry", marked)
    with client(app) as c:
        result = ask(c, chain("D2").question, stream=stream)
        assert result["outcome"] == "yes" and result["answer"].count("原片") == 4
        assert valid in result["answer"] and f"〔D2 · 原片 {good_id}〕" in result["answer"]
        assert all(value not in result["answer"] for value in (bad_id, invalid, "错误示例"))
        sid = result["session_id"]
        path = f"/history/{sid}/focus"
        assert c.get(path).json()["target"]["item"] == "D2"
        single = ask(c, "A1 有哪些接口？", sid, not stream)
        assert single["outcome"] == "facts" and single["answer"].count("原片") == 1
        assert c.get(path).json()["target"]["item"] == "A1"
        empty = ask(c, "C1 有哪些接口？", sid, stream)
        assert empty["outcome"] == "unknown" and "原片" not in empty["answer"]
        assert c.get(path).json()["target"] is None
