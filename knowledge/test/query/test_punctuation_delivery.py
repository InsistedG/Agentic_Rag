"""手册标题和问答排版经过真实多轮应用后的证据及会话边界。"""
import json

import pytest

from knowledge.test.query.decision_samples import chain
from knowledge.test.query.memory_preview import create_preview
from knowledge.test.query.test_memory_preview import ORIGIN, ask, client


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("name,item,label,prefix", [
    ("expired", "D2", "（已作废！）", None),
    ("example", "D1", "【错误示例!】", None),
    ("retired", "A1", "（已撤回！！）", None),
    ("against", "D2", "", "能同时用吗？"),
    ("in_favor", "D1", "", "可以吗?"),
    ("question", "D2", "", ""),
])
def test_punctuation_delivery(isolated, monkeypatch, stream, name, item, label, prefix):
    """TEST-248 / SC-248 异议不直接作证。缺少可靠依据不保存目标，纯问句保留正常结论。"""
    app = create_preview(monkeypatch, ORIGIN)
    lab = app.state.lab
    catalog, entry = lab.catalog, lab.entry
    original, = catalog(item, "embedding")
    extra = None
    if label:
        def marked(device, text):
            row = entry(device, text)
            if item == device:
                row["title"] += label
            return row

        monkeypatch.setattr(lab, "entry", marked)
    else:
        verb = "支持" if item == "D1" else "不支持"
        opposite = f"{item} 在 1080p 75Hz 下{verb} HDMI 与 VGA 同时输出"
        extra = prefix + opposite + ("。" if prefix else "？")

        def changed(device, channel):
            docs = catalog(device, channel)
            return [*docs, extra] if item == device and channel == "embedding" else docs

        monkeypatch.setattr(lab, "catalog", changed)

    with client(app) as c:
        q = "A1 有哪些接口？" if item == "A1" else chain(item).question
        result = ask(c, q, stream=stream)
        sid = result["session_id"]
        focus = c.get(f"/history/{sid}/focus").json()["target"]
        outcome = result["outcome"]
        answer = result["answer"]
        print("PUNCT", name, stream, outcome, answer.count("原片"), bool(focus))
        assert result["status"] == "completed"
        public = json.dumps(result, ensure_ascii=False)
        if extra:
            assert extra not in public and str(entry(item, extra)["chunk_id"]) not in public
        if item != "A1":
            for device in ("H1", "S1", "S2"):
                sentence, = catalog(device, "embedding")
                assert sentence in answer and str(entry(device, sentence)["chunk_id"]) in answer
        if name == "question":
            assert outcome == "yes" and focus["item"] == "D2"
            assert original in answer and answer.count("原片") == 4
            assert ask(c, "再查一下", sid, not stream)["outcome"] == "yes"
        else:
            assert outcome == "unknown" and focus is None
            assert "更新会话目标" not in result["done_list"]
            assert original not in public and str(entry(item, original)["chunk_id"]) not in public
            assert not label or label not in public
            assert answer.count("原片") == (0 if item == "A1" else 3)
            assert ask(c, "再查一下", sid, not stream)["outcome"] == "clarify"
