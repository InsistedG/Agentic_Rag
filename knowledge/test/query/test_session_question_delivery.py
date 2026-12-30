"""TEST-259 / SC-259 冻结十二段本机咨询，逐轮核对结果、工具和实际会话投影。"""
import re

import pytest

from knowledge.test.query.memory_preview import create_preview
from knowledge.test.query.test_memory_preview import ORIGIN, _dock_clients, ask, client
from knowledge.test.query.test_pending_delivery import COMPARE, PAIR, SETUP
from knowledge.test.query.test_replan_delivery import TARGET, _verified


FULL = "H1 通过 D2 同时连接 S1 和 S2，1080p 75Hz 可行吗？"
SINGLE = dict(kind="single", item="A1", host="", left="", right="", mode="")
DISPLAYS = ("H1", "D2", "S1", "S2")
EXTRA = ("H1", "D2", "S5", "S6")


def _decline(*questions):
    return [(text, "clarify", None, ()) for text in questions]


CASES = {
    "joined": _decline(FULL.replace("S2，", "S2"), "再查一下"),
    "lookalike": _decline(FULL.replace("S1", "ſ1").replace("D2", "扩展坞"), "D2"),
    "split": _decline(FULL.replace("同时", "同 时"), "再查一下"),
    "joined_partial": _decline(FULL.replace("S2，", "S2").replace(" 75Hz", ""), "75Hz"),
    "joined_extra": _decline(FULL.replace("S1 和 S2，", "S5 和 S6"), "再查一下"),
    "and": [(FULL.replace("和", "与"), "yes", SETUP, DISPLAYS),
            ("再查一下", "yes", SETUP, DISPLAYS)],
    "dock": [("请问 h1 经扩展坞同时接 s5 与 s6，1080p 75 赫兹能用吗？", "clarify",
              dict(TARGET, kind="pending", item=""), ()),
             ("选 D2", "yes", TARGET, EXTRA)],
    "resolution": [("H1 通过 D2 同时连接 S1 与 S2，75Hz", "clarify",
                    dict(SETUP, kind="pending_mode", mode="75Hz"), ()),
                   ("分辨率是 1080p", "yes", SETUP, DISPLAYS)],
    "single": [("A1 接口有哪些？", "facts", SINGLE, ("A1",)),
               ("它有哪些接口？", "facts", SINGLE, ("A1",))],
    "difference": [("A1 与 B2 的接口有什么区别？", "facts", None, ("A1", "B2"))],
    "missing": _decline("对比 A1 接口", "再查一下"),
    "series": [(COMPARE, "clarify", PAIR, ()), ("选 B2", "facts", None, ("A1", "B2"))],
}


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("case", CASES)
def test_session_question_delivery(isolated, monkeypatch, stream, case):
    """TEST-259 / SC-259 各轮直接请求真实多轮 ASGI，无有效目标不能重查。"""
    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c:
        sid = None
        count = 0
        for question, code, target, devices in CASES[case]:
            result = ask(c, question, sid, stream)
            sid = sid or result["session_id"]
            saved = c.get(f"/history/{sid}/focus").json()["target"]
            calls = _dock_clients(app)
            answer = result["answer"]
            refs = re.findall(r"〔([A-Z0-9]+) · 原片 ([0-9]+)〕", answer)
            print("SESSION", case, stream, result["outcome"], len(refs),
                  saved and saved["kind"], calls.get("embedding", 0))
            assert result["status"] == "completed" and result["outcome"] == code
            assert result["session_id"] == sid and saved == target and answer
            assert len(refs) == len(devices) and {n for n, _ in refs} == set(devices)
            count += len(devices)
            assert calls.get("embedding", 0) == count
            if not count:
                assert not calls and "原片" not in answer
            if case == "missing" and question == "对比 A1 接口":
                assert "另一款" in answer
            if devices == EXTRA:
                _verified(app, result)
            elif devices:
                assert not calls.get("hyde") and not calls.get("kg_load")
                for name in devices:
                    sentence, = app.state.lab.catalog(name, "embedding")
                    assert sentence in answer
                    assert dict(refs)[name] == str(app.state.lab.entry(name, sentence)["chunk_id"])
