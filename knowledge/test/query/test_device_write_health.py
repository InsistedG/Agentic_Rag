"""SPEC-137 · 可展示的证据并不自动授予写入或恢复资格。"""
import json
import sqlite3
from dataclasses import replace

import pytest

from knowledge.processor.query_process.agent.catalog import B1Catalog
from knowledge.processor.query_process.agent.service import DecisionService
from knowledge.processor.query_process.memory.contracts import Target, qualifies
from knowledge.test.query.agent_samples import SamplePlanner
from knowledge.test.query.decision_samples import DecisionLab, chain, chapters
from knowledge.test.query.test_agent_tools import run
from knowledge.test.query.test_catalog_session_http import focus, submit_result
from knowledge.test.query.test_query_delivery import browser
from knowledge.test.query.test_recovery_manager import lab
from knowledge.test.query.test_single_step_delivery import application


class TwoChannels(SamplePlanner):
    def __init__(self, channel):
        self.channel = channel

    def invoke(self, messages):
        response = super().invoke(messages)
        data = json.loads(response.content)
        if len(data.get("steps", [])) == 4:
            data["steps"].append(dict(key="extra", goal="g2", tool=self.channel))
            response.content = json.dumps(data)
        return response


def setup(dock):
    return Target(kind="setup", item=dock, host="H1", left="S1", right="S2", mode="1080p 75Hz")


def install(patch, dock, channel, fault):
    def catalog(item, tool):
        if item == dock and tool == channel:
            if fault == "empty":
                return []
            if fault == "timeout":
                raise TimeoutError("SYNTHETIC_TIMEOUT")
            if fault == "error":
                raise RuntimeError("SYNTHETIC_ERROR")
        return chapters(item, tool)

    tools = DecisionLab(catalog)
    tools.install(patch)
    return tools


@pytest.mark.parametrize("dock,code", [("D1", "no"), ("D2", "yes")])
@pytest.mark.parametrize("channel", ["hyde", "kg"])
@pytest.mark.parametrize("fault", ["ok", "empty", "timeout", "error"])
def test_auxiliary_receipts(isolated, monkeypatch, dock, code, channel, fault):
    """SC-441 / TEST-441 · 同目标保留真实向量结果，多余渠道失败不能入库。"""
    intent = chain(dock)
    with monkeypatch.context() as patch:
        install(patch, dock, channel, "ok")
        reference = DecisionService(run(), SamplePlanner(), collect_origins=True).respond(intent)
    tools = install(monkeypatch, dock, channel, fault)
    service = DecisionService(run(), TwoChannels(channel), collect_origins=True)
    invoke = service.controller.invoke
    receipts = []

    def trace(question):
        result = invoke(question)
        receipts.extend(a.status for a in result.attempts if a.task == "extra")
        return result

    monkeypatch.setattr(service.controller, "invoke", trace)
    out = service.respond(intent)
    assert receipts == [fault]
    assert out.code == reference.code == code and out.text == reference.text
    assert out.attempts == 5 and out.rounds == 0 and service.run.remaining == 7
    assert tools.calls["embedding"] == 4 and tools.calls[channel + "_model"] == 1
    assert service.budget.calls == service.budget.tool_calls == 1
    assert len(out.citation_origins) == len(out.citations) == 4
    assert "SYNTHETIC" not in out.text
    if fault != "ok":
        assert out.citation_origins == reference.citation_origins
    allowed = fault in ("ok", "empty")
    assert service.verified_for(intent, out) is allowed
    assert out.eligible is allowed
    assert qualifies(setup(dock), out, explicit=True) is allowed


@pytest.mark.parametrize("case", ["missing", "skipped"])
def test_incomplete_receipt_set(isolated, monkeypatch, case):
    """SC-441 / TEST-441 · 在服务边界注入零回执或跳过，防止空集全称判断误放行。"""
    intent = chain("D2")
    install(monkeypatch, "D2", "hyde", "empty")
    service = DecisionService(run(), TwoChannels("hyde"))
    result = service.controller.invoke(intent)
    attempts = tuple(a.model_copy(update=dict(status="skipped", started=False, reason="capacity"))
                     if a.task == "extra" else a for a in result.attempts)
    assert sum(a.status == "skipped" for a in attempts) == 1
    event = replace(result, attempts=attempts if case == "skipped" else ())
    monkeypatch.setattr(service.controller, "invoke", lambda _: event)
    out = service.respond(intent)
    assert out.code == "yes" and len(out.citations) == 4
    assert not out.eligible and not service.verified_for(intent, out)
    assert not qualifies(setup("D2"), out, explicit=True)


@pytest.mark.parametrize("dock,code", [("D1", "no"), ("D2", "yes")])
@pytest.mark.parametrize("channel", ["hyde", "kg"])
@pytest.mark.parametrize("fault", ["ok", "empty", "timeout", "error"])
@pytest.mark.parametrize("stream", [False, True])
def test_http_write_boundary(controls, monkeypatch, dock, code, channel, fault, stream):
    """SC-442 / TEST-442 · 两种宿主终态一致，只有健康的多轮取证可供下轮沿用。"""
    intent = chain(dock)
    book = B1Catalog(layouts=(intent.items,))
    tools = install(monkeypatch, dock, channel, fault)
    answers = []
    for session in (False, True):
        with browser(application(book, TwoChannels(channel), session)) as c:
            sid, row = submit_result(c, intent.question, stream)
            assert row["outcome"] == code and row["done_list"][-1] == "答案已核验"
            assert len(row["citation_origins"]) == row["answer"].count(" · 原片 ") == 4
            assert "SYNTHETIC" not in str(row)
            for origin in row["citation_origins"]:
                item = origin["item"]
                hits = {h["channel"] for h in origin["hits"]}
                assert hits == ({"embedding", channel} if item == dock and fault == "ok" else {"embedding"})
                assert f"〔{item} · 原片 {origin['chunk_id']}〕" in row["answer"]
            answers.append((row["answer"], row["citation_origins"]))
            if session:
                target = focus(c, sid).json()["target"]
                assert tools.calls["embedding"] == 8 and tools.calls[channel + "_model"] == 2
                if fault in ("ok", "empty"):
                    assert target["item"] == dock and target["mode"] == "1080p 75Hz"
                else:
                    assert target is None
                    _, later = submit_result(c, "再查一下", not stream, sid)
                    assert later["outcome"] == "clarify" and "citation_origins" not in later
                    assert tools.calls["embedding"] == 8 and tools.calls[channel + "_model"] == 2
    assert answers[0] == answers[1]


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("first", ["confirmed", "pending"])
@pytest.mark.parametrize("channel,fault", [("hyde", "timeout"), ("kg", "error")])
def test_replace_then_recover(controls, monkeypatch, stream, first, channel, fault):
    """SC-442 / TEST-442 · 已有目标或待补条件在更正失败后清空，恢复时需要重新指明。"""
    book = B1Catalog(layouts=(chain("D1").items, chain("D2").items))
    tools = install(monkeypatch, "D2", channel, fault)
    with browser(application(book, TwoChannels(channel), session=True)) as c:
        pending = first == "pending"
        text = chain("D1").question.replace("D1", "扩展坞") if pending else chain("D1").question
        sid, row = submit_result(c, text, stream)
        assert row["outcome"] == ("clarify" if pending else "no")
        before = focus(c, sid)
        assert before.json()["target"]["kind"] == ("pending" if pending else "setup")
        assert tools.calls["embedding"] == (0 if pending else 4)
        _, row = submit_result(c, "我选 D2" if pending else chain("D2").question, not stream, sid)
        assert row["outcome"] == "yes" and len(row["citation_origins"]) == 4
        after = focus(c, sid)
        assert after.json()["target"] is None
        assert int(after.headers["X-Device-Version"]) > int(before.headers["X-Device-Version"])
        tools.catalog = chapters
        _, later = submit_result(c, "再查一下", stream, sid)
        assert later["outcome"] == "clarify" and focus(c, sid).json()["target"] is None
        _, fresh = submit_result(c, chain("D2").question, not stream, sid)
        assert fresh["outcome"] == "yes" and focus(c, sid).json()["target"]["item"] == "D2"
        assert tools.calls["embedding"] == (8 if pending else 12)


@pytest.mark.parametrize("dock,code", [("D3", "unknown"), ("D5", "conflict")])
def test_reviewed_but_inconclusive(isolated, monkeypatch, dock, code):
    """SC-442 / TEST-442 · 回执健康也不能将缺证或冲突视为设备确认。"""
    install(monkeypatch, dock, "hyde", "ok")
    service = DecisionService(run(), TwoChannels("hyde"))
    intent = chain(dock)
    out = service.respond(intent)
    assert out.code == code and service.verified_for(intent, out)
    assert out.eligible is False and not qualifies(setup(dock), out, explicit=True)


@pytest.mark.parametrize("dock,code", [("D1", "no"), ("D2", "yes")])
@pytest.mark.parametrize("channel", ["hyde", "kg"])
@pytest.mark.parametrize("fault", ["ok", "empty", "timeout", "error"])
@pytest.mark.parametrize("pause", [True, False])
def test_delivery_requires_healthy_attempts(lab, monkeypatch, dock, code, channel, fault, pause):
    """SC-443 / TEST-443 · 失败不建交付快照，重放不会重取证或提高写入资格。"""
    tools = install(monkeypatch, dock, channel, fault)
    results = []

    def evaluate():
        outcome = DecisionService(run(), TwoChannels(channel)).respond(chain(dock))
        results.append(outcome)
        return outcome

    target = setup(dock)
    job = lab.manager.start(lab.access, target, evaluate, pause=pause)
    assert len(results) == 1 and results[0].code == code and len(results[0].citations) == 4
    if fault in ("timeout", "error"):
        assert job.status == "failed" and not job.answer
        assert lab.manager.resume(lab.access, job.run_id) == job and not lab.advances
        assert lab.memory.read(lab.access).target is None
        with sqlite3.connect(lab.store.path) as db:
            assert db.execute("SELECT payload, effect FROM runs").fetchall() == [(None, None)]
    else:
        if pause:
            assert job.status == "paused" and not job.answer
            assert lab.memory.read(lab.access).target is None
            job = lab.manager.resume(lab.access, job.run_id)
        assert job.status == "completed" and job.answer == results[0].text
        assert lab.manager.resume(lab.access, job.run_id) == job
        assert lab.memory.read(lab.access).target == target
        assert lab.advances == ([(False, True), (True, False)] if pause else [(False, False)])
    assert len(results) == 1 and tools.calls["embedding"] == 4 and tools.calls[channel + "_model"] == 1
