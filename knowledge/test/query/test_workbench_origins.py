"""TEST-231 / SC-231 单轮工作台按请求选择交付已核验原片的实际渠道。"""
import re
from unittest.mock import Mock

from fastapi.testclient import TestClient
import pytest

from knowledge.api import query_router
from knowledge.api.app import create_agent_app
from knowledge.processor.query_process.agent import origins, service
from knowledge.services.agent_query_service import AgentQueryService
from knowledge.test.query.decision_samples import chain
from knowledge.test.query.test_query_delivery import browser, events
from knowledge.test.query.test_query_runner_scope import Runner
from knowledge.test.query.test_workbench_app import resources
from knowledge.test.query.workbench_preview import create_preview
from knowledge.utils import task_utils as tasks


ORIGIN = "http://127.0.0.1:18767"
PREFER = 'include="citation-origins"'
FIELD = "citation_origins"
FAKE = [{"item": "FAKE", "chunk_id": "0", "hits": [{"channel": "kg", "round": 3}]}]
FULL = "H1 通过 D2 同时连接 S5 和 S6，1080p 75Hz 可行吗？"


def _post(client, stream, question="A1 的接口", prefer=(PREFER,)):
    response = client.post("/query", headers=[("Prefer", value) for value in prefer],
                           json={"query": question, "is_stream": stream, "collect_origins": True,
                                 "show_origins": True, FIELD: FAKE})
    assert response.status_code == 200
    data = response.json()
    if stream:
        assert FIELD not in data
        task = data["task_id"]
        frames = events(client.get("/stream/" + task))
        assert frames[-1][0] == "final" and [k for k, _ in frames].count("final") == 1
        assert FIELD not in str(frames[:-1]) and "原片" not in str(frames[:-1])
        data = frames[-1][1]
        assert FIELD not in tasks._tasks_result[task] and FIELD not in tasks.query_progress(task)
    assert "FAKE" not in str(data) and "SYNTHETIC_PRIVATE" not in str(data)
    return data


@pytest.mark.parametrize("flag", [None, 0, 1, "false", "true", (), {}])
def test_workbench_origins_boolean(resources, flag):
    """TEST-231 / SC-231 部署方必须显式传布尔值。"""
    runner, catalog, _ = resources
    with pytest.raises(ValueError):
        create_agent_app(service=runner, public_catalog=catalog, show_origins=flag)


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("switch,prefer", [
    ("default", (PREFER,)), (False, (PREFER,)), (True, ()), (True, ("",)),
    (True, (PREFER, PREFER)), (True, (PREFER, "other")), (True, ("other", PREFER)),
    (True, (PREFER.upper(),)), (True, (PREFER + ", other",)), (True, (PREFER + " ",)),
    (True, ("include=citation-origins",)), (True, (PREFER,)),
])
def test_workbench_origins_negotiation(resources, controls, monkeypatch, stream, switch, prefer):
    """TEST-231 / SC-231 仅服务端允许且偏好头唯一、逐字相同时才启用，状态字段保持原样。"""
    runner, catalog, _ = resources
    calls = []

    def record(state, **options):
        calls.append((set(state), options))
        tasks.add_done_task(state["task_id"], "答案已核验")
        yield {"answer_output": {"answer": "结论\n\n合成正文〔P_X · 原片 -9223372036854775808〕",
                                 "outcome": "facts", FIELD: (origins.CitationOrigin(
                                     item="P_X", chunk_id="-9223372036854775808",
                                     hits=(origins.OriginHit(channel="embedding", round=1),)),)}}

    monkeypatch.setattr(runner, "stream", record)
    options = {} if switch == "default" else {"show_origins": switch}
    app = create_agent_app(service=runner, public_catalog=catalog, **options)
    with browser(app) as client:
        row = _post(client, stream, prefer=prefer)
    enabled = switch is True and prefer == (PREFER,)
    assert calls == [({"original_query", "task_id", "session_id", "is_stream"},
                      {"collect_origins": True} if enabled else {})]
    assert row["status"] == "completed" and (FIELD in row) == enabled
    if enabled:
        assert row[FIELD] == [{"item": "P_X", "chunk_id": "-9223372036854775808",
                               "hits": [{"channel": "embedding", "round": 1}]}]


@pytest.mark.parametrize("stream", [False, True])
def test_workbench_origins_legacy(controls, monkeypatch, stream):
    """TEST-231 / SC-231 偏好头不能改变原宿主或通用查询工厂的调用签名。"""
    legacy = Runner("单参数调用")
    monkeypatch.setattr(query_router, "query_app", legacy)
    for runner in (None, legacy):
        with browser(query_router.create_query_app(query_runner=runner)) as client:
            row = _post(client, stream)
        assert row["answer"] == legacy.answer and FIELD not in row
    assert len(legacy.calls) == 2


@pytest.fixture
def preview(isolated, monkeypatch):
    app = create_preview(monkeypatch, ORIGIN)
    seen = []
    original = AgentQueryService.stream

    def observe(self, state, **options):
        seen.append((state["task_id"], options))
        yield from original(self, state, **options)

    monkeypatch.setattr(AgentQueryService, "stream", observe)
    with TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}) as client:
        yield app, client, seen
    for task, _ in seen:
        assert FIELD not in tasks._tasks_result[task] and not tasks.get_task_result(task, "answer")


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("question,code,refs", [
    ("A1 的接口", "facts", 1), (FULL, "yes", 4), (chain("D4").question, "no", 4),
    (chain("D5").question, "conflict", 5), (chain("D3").question, "unknown", 3),
    ("C1 的接口", "unknown", 0), ("请再说一遍", "clarify", 0), ("你好", "direct", 0),
    ("T1 的接口", "failed", 0),
])
def test_workbench_origins_result(preview, question, code, refs, stream):
    """TEST-231 / SC-231 真实合成工作台同题开、关对照，不改答案、尝试次数与工具调用。"""
    app, client, seen = preview
    plain = _post(client, stream, question, ())
    before = app.state.lab.calls.copy()
    row = _post(client, stream, question)
    assert app.state.lab.calls - before == before
    assert [opts for _, opts in seen] == [{}, {"collect_origins": True}]
    assert FIELD not in plain and row["outcome"] == code
    for key in ("answer", "outcome", "error", "status", "done_list", "running_list"):
        assert row[key] == plain[key]
    if not refs:
        assert FIELD not in row
        return
    assert len(row[FIELD]) == refs
    labels = {(r["item"], r["chunk_id"]): r["hits"] for r in row[FIELD]}
    assert set(labels) == set(re.findall(r"〔(\w+) · 原片 (-?[0-9]+)〕", row["answer"]))
    for r in row[FIELD]:
        assert set(r) == {"item", "chunk_id", "hits"}
        channel, turn = {"S5": ("hyde", 2), "S6": ("kg", 3), "D4": ("hyde", 2)}.get(
            r["item"], ("embedding", 1))
        assert r["hits"] == [{"channel": channel, "round": turn}]


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("fault", ["trace", "project", "raw", "mismatch", "serialize"])
def test_workbench_origins_optional(preview, monkeypatch, stream, fault):
    """TEST-231 / SC-231 来源反查、投影或序列化失败均只丢弃扩展，不能重投查询。"""
    app, client, seen = preview
    plain = _post(client, stream, prefer=())
    failure = Mock(side_effect=RuntimeError("SYNTHETIC_PRIVATE"))
    if fault == "trace":
        monkeypatch.setattr(origins, "_verified_hits", failure)
    elif fault == "project":
        monkeypatch.setattr(app.state, "citation_projector", failure)
    elif fault == "serialize":
        monkeypatch.setattr(origins.CitationOrigin, "model_dump", failure)
    else:
        failure = Mock(return_value=FAKE if fault == "raw" else (origins.CitationOrigin(
            item="B2", chunk_id="2", hits=(origins.OriginHit(channel="kg", round=1),)),))
        monkeypatch.setattr(service, "project_origins", failure)
    row = _post(client, stream)
    assert failure.called and FIELD not in row
    assert row["outcome"] == "facts" and row["answer"] == plain["answer"]
    assert len(seen) == app.state.lab.calls["embedding"] == 2


def test_workbench_origins_shared_projection():
    """TEST-231 / SC-231 多轮页继续引用同一组字段检查。"""
    from knowledge.test.query.memory_preview import _project_origins

    assert _project_origins is getattr(origins, "delivery_origins", None)


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("multi", [False, True])
@pytest.mark.parametrize("fault", ["extra", "wrong_hit", "wrong_id", "bool_round", "not_json", "no_labels"])
def test_workbench_origins_callback(isolated, monkeypatch, stream, multi, fault):
    """TEST-231 / SC-231 不能直接信任回调返回值。多轮和单轮任一来源错位都只交付正文。"""
    if multi:
        from knowledge.test.query.test_memory_preview import ORIGIN as url, create_preview as factory
    else:
        url, factory = ORIGIN, create_preview
    app = factory(monkeypatch, url)
    original = app.state.citation_projector

    def damaged(*args):
        labels = original(*args)
        if fault == "extra":
            labels[0]["extra"] = "SYNTHETIC_PRIVATE"
        elif fault == "wrong_hit":
            labels[0]["hits"][0]["channel"] = "kg"
        elif fault == "wrong_id":
            labels[0]["chunk_id"] = "0"
        elif fault == "bool_round":
            labels[0]["hits"][0]["round"] = True
        elif fault == "not_json":
            return [{"hits": {object()}}]
        else:
            return None
        return labels

    with TestClient(app, base_url=url, headers={"Origin": url}) as client:
        normal = _post(client, stream)
        assert normal[FIELD] and normal["outcome"] == "facts"
        corrupt = Mock(side_effect=damaged)
        monkeypatch.setattr(app.state, "citation_projector", corrupt)
        row = _post(client, stream)
        corrupt.assert_called_once()
        assert FIELD not in row and row["answer"] == normal["answer"]
        assert row["outcome"] == normal["outcome"] and app.state.lab.calls["embedding"] == 2


def test_workbench_origins_disagreement():
    """TEST-231 / SC-231 保守退出与核验完成矛盾时禁止输出标签。"""
    clip = origins.CitationOrigin(item="A1", chunk_id="1",
                                  hits=(origins.OriginHit(channel="embedding", round=1),))
    assert origins.delivery_origins((clip,), "正文〔A1 · 原片 1〕", ("答案已核验", "保守退出")) is None
