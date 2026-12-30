"""SPEC-136 · 服务端实例选择单项补查，不改变公开交付或设备范围。"""
import json

import pytest

from knowledge.api.app import create_agent_app
from knowledge.api.session_workbench import create_session_workbench
from knowledge.processor.query_process.agent.catalog import B1Catalog
from knowledge.test.query.decision_samples import DecisionLab, chain
from knowledge.test.query.test_agent_loop import Replanner, progressive
from knowledge.test.query.test_agent_query_service import _build
from knowledge.test.query.test_catalog_session_http import consume, focus, send
from knowledge.test.query.test_query_delivery import browser
from knowledge.test.query.test_single_step_replan import staged


def application(book, client, session=False, **settings):
    query = _build(catalog=book, planner=client, **settings)
    if session:
        return create_session_workbench(query=query, show_origins=True)
    return create_agent_app(service=query, public_catalog=book, simulated=True, show_origins=True)


def use_served_page(c, patch, tmp_path):
    """用本实例实际返回的脚本回放。测试期间不改写模板。"""
    from knowledge.test.query import test_workbench_form as form

    result = c.get("/front/chat.html")
    assert result.status_code == 200
    path = tmp_path / "served.html"
    path.write_bytes(result.content)
    patch.setattr(form, "PAGE", path)


def submit(c, question, stream, *, override, origins=True):
    headers = {"Prefer": 'include="citation-origins"'} if origins else {}
    reply = c.post("/query", headers=headers, json={
        "query": question, "is_stream": stream, "reuse_single_step": override,
        "allowed_actions": [[3, "D2", "kg"]], "tool": "web",
    })
    assert reply.status_code == 200
    row = reply.json()
    sid = row["session_id"]
    if stream:
        assert "answer" not in row and "citation_origins" not in row
        row = consume(c, row["task_id"])[-1][1]
    assert "reuse_single_step" not in row and "allowed_actions" not in row
    return sid, row


@pytest.mark.parametrize("bad", [0, 1, None, "false", "true", [], {}])
def test_invalid_host_setting(controls, bad):
    """SC-438 / TEST-438 · 非布尔配置须在装配时失败。"""
    with pytest.raises(ValueError, match="invalid_agent_resources"):
        _build(reuse_single_step=bad)
    assert not controls.docs


@pytest.mark.parametrize("session", [False, True])
@pytest.mark.parametrize("stream", [False, True])
def test_service_configuration_is_local(controls, monkeypatch, session, stream):
    """SC-438 / TEST-438 · 三个宿主交错，客户端无法启用、禁用或更换工具。"""
    intent = chain("D2")
    catalog = B1Catalog(layouts=(intent.items,))
    lab = DecisionLab(staged("D2", "H1"))
    lab.install(monkeypatch)
    default, disabled, enabled = [Replanner("ok") for _ in range(3)]
    plain = application(catalog, default, session)
    off = application(catalog, disabled, session, reuse_single_step=False)
    on = application(catalog, enabled, session, reuse_single_step=True)
    with browser(plain) as a, browser(off) as b, browser(on) as c:
        for app in (a, c, b, c, a):
            _, row = submit(app, intent.question, stream, override=app is not c, origins=False)
            assert row["outcome"] == "yes" and "citation_origins" not in row
            assert row["done_list"].count("重排剩余任务") == int(app is not c)
            assert row["done_list"].count("定向补查 2") == 1
    assert [len(p.payloads) for p in (default, disabled, enabled)] == [2, 1, 0]
    assert lab.calls["kg_load"] == 5 and not controls.docs


@pytest.mark.parametrize("dock,code,count", [
    ("D1", "no", 4), ("D2", "yes", 4), ("D3", "unknown", 3), ("D5", "conflict", 5),
])
@pytest.mark.parametrize("missing", ["H1", "S1", "S2"])
@pytest.mark.parametrize("session", [False, True])
@pytest.mark.parametrize("stream", [False, True])
def test_catalog_pair(controls, monkeypatch, dock, code, count, missing, session, stream):
    """SC-439 / TEST-439 · 交叉两种应用和两种传输，逐题比对真实终态。"""
    intent = chain(dock)
    book = B1Catalog(layouts=(intent.items,))
    results = []
    for reuse in (False, True):
        with monkeypatch.context() as patch:
            lab = DecisionLab(staged(dock, missing))
            lab.install(patch)
            client = Replanner("ok")
            settings = {"reuse_single_step": True} if reuse else {}
            with browser(application(book, client, session, **settings)) as c:
                sid, row = submit(c, intent.question, stream, override=not reuse)
                assert (row["status"], row["outcome"]) == ("completed", code)
                assert row["done_list"].count("重排剩余任务") == int(not reuse)
                assert row["done_list"].count("定向补查 2") == 1
                assert row["done_list"][-1] == "答案已核验"
                assert len(client.payloads) == int(not reuse)
                assert [lab.calls[k] for k in ("embedding", "hyde", "kg_load", "hyde_model", "kg_model")] == [
                    4, 2, 1, 2, 1]
                assert len(row["citation_origins"]) == row["answer"].count(" · 原片 ") == count
                for origin in row["citation_origins"]:
                    item = origin["item"]
                    channel, turn = {missing: ("hyde", 2), dock: ("kg", 3)}.get(item, ("embedding", 1))
                    assert origin["hits"] == [{"channel": channel, "round": turn}]
                    assert f"〔{item} · 原片 {origin['chunk_id']}〕" in row["answer"]
                target = focus(c, sid).json()["target"] if session else None
                if session and code in ("yes", "no"):
                    assert target["item"] == dock and target["mode"] == "1080p 75Hz"
                else:
                    assert target is None
                done = [x for x in row["done_list"] if x != "重排剩余任务"]
                results.append((row["answer"], row["citation_origins"], done, target, lab.calls.copy()))
    assert results[0] == results[1]
    assert not controls.docs


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("reuse", [False, True])
def test_cross_channel_page(controls, monkeypatch, tmp_path, stream, reuse):
    """SC-439 / TEST-439 · 已有页面的 S5、S6 组合仍分别显示两次补查的来源。"""
    from knowledge.test.query.memory_samples import preview_chapters
    from knowledge.test.query.test_workbench_form import replay
    from knowledge.test.query.test_workbench_roundtrip import _REPLAY, _PREFER

    lab = DecisionLab(preview_chapters)
    lab.install(monkeypatch)
    client = Replanner("ok")
    book = B1Catalog(layouts=(("H1", "D2", "S5", "S6"),))
    question = "H1 通过 D2 同时连接 S5 和 S6，1080p 75Hz 可行吗？"
    with browser(application(book, client, reuse_single_step=reuse)) as c:
        use_served_page(c, monkeypatch, tmp_path)
        receipt = send(c, question, stream=stream).json()
        frames = consume(c, receipt["task_id"]) if stream else []
        terminal = frames[-1][1] if frames else receipt
        assert terminal["outcome"] == "yes"
        assert len(client.payloads) == terminal["done_list"].count("重排剩余任务") == int(not reuse)
    rows = [{"query": question, "post": receipt, "frames": frames}]
    shown, = replay("const rows=" + json.dumps(rows) + ";" + _REPLAY,
                    dict(layouts=book.layouts, interfaces=book.interfaces, simulated=True))
    label, clips, header = shown
    assert label == "可行" and header == _PREFER and len(clips) == 4
    assert {item.split(" · ")[0]: caption for item, caption in clips} == {
        "H1": "首轮 · 向量检索", "D2": "首轮 · 向量检索",
        "S5": "补查 1 · HyDE 检索", "S6": "补查 2 · 图谱回查",
    }


@pytest.mark.parametrize("stream", [False, True])
def test_reused_sequence_requires_complete_checks(controls, monkeypatch, tmp_path, stream):
    """SC-439 / TEST-439 · 只多接受一次完整的两轮补查，越轮及不完整来源继续整组隐藏。"""
    from knowledge.test.query.test_workbench_labels import _FIRST, _NEXT, _row, _show, _terminal

    book = B1Catalog(layouts=(chain("D2").items,))
    with browser(application(book, Replanner("ok"), reuse_single_step=True)) as c:
        use_served_page(c, monkeypatch, tmp_path)
    origins = [_FIRST, _NEXT]
    sequence = ["定向补查 1", "复核条件 1", "定向补查 2", "复核条件 2"]
    valid = _terminal(origins, sequence)
    cases = [dict(valid, citation_origins=origins)]
    for partial in ([*sequence, "复核条件 2"], sequence[::-1], sequence[2:] + sequence[:2],
                    [*sequence[:2], "重排剩余任务", *sequence[3:]],
                    [*sequence[:2], "重排剩余任务", "重排剩余任务", *sequence[2:]],
                    *(sequence[:i] + sequence[i+1:] for i in range(len(sequence)))):
        cases.append(dict(_terminal(origins, partial), citation_origins=origins))
    for bad in ([_FIRST], [_FIRST, dict(_NEXT, item="D1")],
                [_FIRST, _row("D5", _NEXT["chunk_id"], ("kg", 4))]):
        cases.append(dict(valid, citation_origins=bad))
    good, *failed = _show(stream, *cases)
    assert "补查 2 · 图谱回查" in str(good["articles"])
    for view in failed:
        assert "origin" not in str(view["articles"]) and view["summary"] == good["summary"]


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("session", [False, True])
@pytest.mark.parametrize("case", ["chain", "cycle", "covered", "web", "denied"])
def test_rejection_and_real_dependencies(controls, monkeypatch, session, stream, case):
    """SC-440 / TEST-440 · 不存在第二次补查权限，或两项增量需要规划时，不能走捷径。"""
    from knowledge.test.query.test_scoped_fallback import first

    denied = case == "denied"
    intent = chain("D2" if denied else "D4")
    book = B1Catalog(layouts=(intent.items,))
    scope = first(intent) | {(2, "D2", "hyde"), (2, "S1", "hyde")} if denied else None
    pairs = []
    for reuse in (False, True):
        with monkeypatch.context() as patch:
            lab = DecisionLab(staged("D2", "S1") if denied else progressive)
            lab.install(patch)
            planner = Replanner(case)
            app = application(book, planner, session, allowed_actions=scope, reuse_single_step=reuse)
            with browser(app) as c:
                sid, out = submit(c, intent.question, stream, override=not reuse)
                assert len(planner.payloads) == int(not denied)
                if denied:
                    assert out["status"] == out["outcome"] == "failed"
                    assert not out["answer"] and "citation_origins" not in out
                else:
                    assert len(planner.payloads[0]["allowed"]) == 2
                    assert out["done_list"].count("重排剩余任务") == 1
                    assert out["status"] == "completed"
                    assert out["outcome"] == ("no" if case == "chain" else "unknown")
                    assert len(out["citation_origins"]) == (4 if case == "chain" else 2)
                assert lab.calls["kg_model"] == lab.calls["kg_load"] == (2 if case == "chain" else 0)
                if session:
                    assert bool(focus(c, sid).json()["target"]) is (case == "chain")
                pairs.append((out["answer"], out["done_list"], out.get("citation_origins"), lab.calls.copy()))
    assert pairs[0] == pairs[1]


@pytest.mark.parametrize("reuse", [False, True])
def test_requery_and_delayed_result(controls, monkeypatch, reuse):
    """SC-440 / TEST-440 · 只省规划。重查仍回源，撤回后拒绝旧答案。"""
    client = Replanner("ok")
    lab = DecisionLab(staged("D2", "H1"))
    lab.install(monkeypatch)
    intent = chain("D2")
    book = B1Catalog(layouts=(intent.items,))
    with browser(application(book, client, True, reuse_single_step=reuse)) as c:
        sid, first = submit(c, intent.question, False, override=not reuse)
        assert first["outcome"] == "yes" and lab.calls["kg_load"] == 1
        version = focus(c, sid).headers["X-Device-Version"]
        pending = send(c, "再查一下", sid, stream=True, version=version).json()
        assert "answer" not in pending and "citation_origins" not in pending
        assert lab.calls["kg_load"] == 2 and len(client.payloads) == 2 * int(not reuse)
        version = focus(c, sid).headers["X-Device-Version"]
        removed = send(c, "忘记设备", sid, version=version).json()
        assert removed["outcome"] == "forgotten" and focus(c, sid).json()["target"] is None
        frames = consume(c, pending["task_id"])
        assert frames[-1][1]["outcome"] == "failed" and not frames[-1][1]["answer"]
        assert all(label not in str(frames) for label in ("原片", "D2", "citation_origins", "75Hz"))
        assert lab.calls["kg_load"] == 2


@pytest.mark.parametrize("reuse", [False, True])
def test_pair_keeps_one_round(controls, monkeypatch, reuse):
    """SC-440 / TEST-440 · 对比服务每侧只允许一轮，不触发增量规划或额外图谱。"""
    from knowledge.api.query_access import session_for
    from knowledge.services.display_comparison_service import DisplayComparisonService
    from knowledge.test.query.test_catalog_session_query import request
    from knowledge.test.query.test_display_comparison import pair

    client = Replanner("ok")
    lab = DecisionLab(staged("D2", "H1"))
    lab.install(monkeypatch)
    catalog = B1Catalog(layouts=(chain("D1").items, chain("D2").items))
    host = DisplayComparisonService(_build(catalog=catalog, planner=client, reuse_single_step=reuse))
    with request(session_for("a", None), pair(), host) as state:
        result = host.compare(state, collect_origins=True)
    assert result.status == "compared"
    left, right = [r.outcome for r in result.rows]
    assert left.code == "no" and left.rounds == 0
    assert right.code == "unknown" and right.attempts == 6 and right.rounds == 1
    assert not client.payloads and not lab.calls["kg_model"]


@pytest.mark.parametrize("reuse", [False, True])
def test_template_is_instance_local(controls, reuse):
    """SC-439 / TEST-439 · 旧模板逐字节保留。请求参数不能改变装配选择。"""
    from pathlib import Path
    from knowledge.test.query.test_workbench_form import PAGE

    book = B1Catalog(layouts=(chain("D2").items,))
    raw = Path(PAGE).read_text(encoding="utf8")
    data = json.dumps(dict(interfaces=book.interfaces, layouts=book.layouts, simulated=True))
    legacy = raw.replace("__WORKBENCH_DATA__", data)
    with browser(application(book, Replanner("ok"), reuse_single_step=reuse)) as c:
        page = c.get("/front/chat.html", params={"reuse_single_step": not reuse})
        assert page.status_code == 200
        assert (page.text == legacy) is (not reuse)
        assert page.content == c.get("/front/chat.html").content
        assert "reuse_single_step" not in page.text
        assert "connect-src 'self'" in page.headers["content-security-policy"]


@pytest.mark.parametrize("fault", ["missing", "duplicate"])
def test_invalid_reuse_template(controls, monkeypatch, fault):
    from pathlib import Path
    from knowledge.api import app as entry

    book = B1Catalog(layouts=(chain("D2").items,))
    path = Path(entry.__file__).with_name("agent_workbench.html")
    original = Path.read_text
    raw = original(path, encoding="utf8")
    damaged = (raw.replace("重排剩余任务", "未知阶段") if fault == "missing"
               else raw + raw.replace("__WORKBENCH_DATA__", ""))
    monkeypatch.setattr(Path, "read_text", lambda p, *a, **kw:
                        damaged if p == path else original(p, *a, **kw))
    with pytest.raises(ValueError, match="invalid_workbench_template"):
        application(book, Replanner("ok"), reuse_single_step=True)
