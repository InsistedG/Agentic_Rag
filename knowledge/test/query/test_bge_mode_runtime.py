"""TEST-340 / SC-340 九题宿主走真实 ASGI 与图，使用合成向量和可核对分数。"""
from collections import Counter
from types import SimpleNamespace
from unittest.mock import Mock

from fastapi.testclient import TestClient
import pytest

from knowledge.processor.query_process.agent.planning import search_text
from knowledge.test.query import bge_live_preview as preview
from knowledge.test.query.bge_cases import corpus
from knowledge.test.query.bge_live_index import LiveIndex, query_texts
from knowledge.test.query.bge_modes import mode_cases
from knowledge.test.query.test_bge_live_preview import _data, _scores, _send


_CASES = mode_cases()
_SIXTY = _CASES["D1-60"].question


def _factory():
    factory = getattr(preview, "create_mode_preview", None)
    assert callable(factory), "缺少固定九题的独立宿主"
    return factory


def _client(app, origin=preview.ORIGIN):
    return TestClient(app, base_url=origin, headers={"Origin": origin})


def _assert_failure(row):
    assert row["status"] == row["outcome"] == "failed"
    assert not row["answer"] and not row.get("citation_origins")
    assert "答案已核验" not in row["done_list"]


@pytest.mark.parametrize("origin", [preview.QWEN_ORIGIN, preview.ORIGIN + "/", None, ""])
def test_exact_origin(monkeypatch, isolated, origin):
    with pytest.raises(ValueError, match="invalid_live_origin"):
        _factory()(monkeypatch, origin, None, None)


@pytest.mark.parametrize("stream", [False, True])
def test_no_new_questions_on_old_hosts(monkeypatch, isolated, stream):
    from knowledge.test.query.agent_samples import SamplePlanner

    for origin in (preview.ORIGIN, preview.QWEN_ORIGIN):
        index, model = Mock(), Mock()
        with monkeypatch.context() as patch:
            if origin == preview.ORIGIN:
                app = preview.create_preview(patch, origin, index, model)
            else:
                app = preview.create_qwen_preview(patch, origin, index, model, planner=SamplePlanner())
            with _client(app, origin) as client:
                assert client.get("/front/chat.html").status_code == 200
                result = _send(client, _SIXTY, stream)
                if origin == preview.ORIGIN:
                    assert result["outcome"] == "clarify"
                else:
                    _assert_failure(result)
        index.embed.assert_not_called()
        model.compute_score.assert_not_called()


@pytest.mark.parametrize("stream", [False, True])
def test_scope_rejects_before_planning(monkeypatch, isolated, stream):
    from knowledge.test.query.agent_samples import SamplePlanner

    invoke = Mock(side_effect=AssertionError("不应调用规划"))
    monkeypatch.setattr(SamplePlanner, "invoke", invoke)
    index, model = Mock(), Mock()
    app = _factory()(monkeypatch, preview.ORIGIN, index, model)
    with _client(app) as client:
        assert client.get("/front/chat.html").status_code == 404
        for question in ("A1 有哪些接口？", "你好", _SIXTY + " ", _SIXTY.replace("60Hz", "120Hz"),
                         _SIXTY.replace(" 60Hz", ""), _SIXTY.replace("1080p", "1440p"),
                         _SIXTY.replace("S1 和 S2", "S1（HDMI）和 S2（VGA）"),
                         _SIXTY.replace("D1", "D4"), _SIXTY.replace("D1", "扩展坞")):
            _assert_failure(_send(client, question, stream))
    invoke.assert_not_called()
    index.embed.assert_not_called()
    model.compute_score.assert_not_called()


def _score(pairs):
    if pairs[0][0].endswith("60Hz"):
        supports = {doc["content"] for doc in corpus()[::5]}
        return [.99 if text in supports else .01 for _, text in pairs]
    return _scores(pairs)


@pytest.fixture
def lab(isolated):
    data = _data()
    for key in query_texts(modes=True):
        data["queries"].setdefault(key, data["queries"][key.replace("60Hz", "75Hz")].copy())
    index = LiveIndex(data, modes=True)
    index.embed = Mock(wraps=index.embed)
    return SimpleNamespace(index=index, model=SimpleNamespace(compute_score=Mock(side_effect=_score)))


@pytest.mark.parametrize("stream", [False, True])
def test_two_rates_reach_real_ranker_and_terminal(lab, monkeypatch, stream):
    from knowledge.test.query.bge_bindings import hyde_text
    from knowledge.test.query.bge_terminal import submit

    app = _factory()(monkeypatch, preview.ORIGIN, lab.index, lab.model)
    with _client(app) as client:
        for case, intent in _CASES.items():
            lab.index.embed.reset_mock()
            lab.model.compute_score.reset_mock()
            row = submit(client, case, stream, modes=True)
            expected = Counter(search_text(g) for g in intent.goals)
            embedded = Counter(c.args[0][0] for c in lab.index.embed.call_args_list)
            if case == "D3":
                assert embedded == expected + Counter([hyde_text()])
                expected.update([search_text(intent.goals[1])])
            else:
                assert embedded == expected
            actual = []
            for call in lab.model.compute_score.call_args_list:
                pairs, = call.args
                question, = {q for q, _ in pairs}
                item = question.split()[0]
                assert {text for _, text in pairs} == {d["content"] for d in corpus() if d["item_name"] == item}
                actual.append(question)
            assert Counter(actual) == expected
            if case.endswith("-60"):
                assert row["outcome"] == "yes"
                assert len(row["citation_origins"]) == 4 and "75Hz" not in row["answer"]


@pytest.mark.parametrize("rate", ["60", "75"])
@pytest.mark.parametrize("fault", ["one", "all", "missing", "wrong_key"])
def test_wrong_goals_stop_before_scoring(monkeypatch, lab, rate, fault):
    """真实检索后、排序前，模拟单目标、整批或编号漂移。即使全部目标来自另一合法题也必须拒绝。"""
    from knowledge.processor.query_process.agent.graph import AgentGraph

    original = AgentGraph._collect
    seen = []

    def shifted(graph, state):
        goals = state["intent"]["goals"]
        seen.append(len(goals))
        if fault == "missing":
            goals.pop()
        elif fault == "wrong_key":
            goals[0]["key"], goals[1]["key"] = goals[1]["key"], goals[0]["key"]
        else:
            for goal in goals if fault == "all" else goals[:1]:
                goal["condition"] = "1080p 75Hz" if rate == "60" else "1080p 60Hz"
        return original(graph, state)

    monkeypatch.setattr(AgentGraph, "_collect", shifted)
    app = _factory()(monkeypatch, preview.ORIGIN, lab.index, lab.model)
    with _client(app) as client:
        _assert_failure(_send(client, _SIXTY.replace("60", rate), False))
    assert seen == [4]
    lab.model.compute_score.assert_not_called()


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("fault", ["single_lookup", "batch_lookup", "rank", "swapped", "previous", "missing"])
def test_cross_frequency_and_ranker_failures(monkeypatch, lab, stream, fault):
    """两个频率的检索都能返回相同的五片。坏调用不能因最终仍能找到正确原片就被接受。"""
    from knowledge.processor.query_process.agent import graph, tools

    rank = graph.AgentGraph.rank
    rerank = graph.RerankNode.rank_task
    cache = []
    injected = []

    def query(goal):
        text = search_text(goal)
        if "60Hz" in text and (fault == "batch_lookup" or fault == "single_lookup" and goal.item == "D1"):
            injected.append(True)
            return text.replace("60Hz", "75Hz")
        return text

    def score(node, question, docs):
        if fault == "rank" and question.startswith("D1 ") and question.endswith("60Hz"):
            injected.append(True)
            question = question.replace("60Hz", "75Hz")
        selected, reason = rerank(node, question, docs)
        if fault == "swapped" and question.endswith("60Hz"):
            injected.append(True)
            selected.reverse()
        return selected, reason

    def recorded(self, rows, steps, goals, previous):
        output = rank(self, rows, steps, goals, previous)
        if fault == "previous" and cache:
            injected.append(True)
            output["rankings"] = cache[0]
        cache.append(output["rankings"])
        return output

    monkeypatch.setattr(tools, "search_text", query)
    monkeypatch.setattr(graph.RerankNode, "rank_task", score)
    monkeypatch.setattr(graph.AgentGraph, "rank", recorded)
    app = _factory()(monkeypatch, preview.ORIGIN, lab.index, lab.model)
    with _client(app) as client:
        assert _send(client, _CASES["D1"].question, stream)["outcome"] == "no"
        lab.index.embed.reset_mock()
        lab.model.compute_score.reset_mock()
        if fault == "missing":
            lab.model.compute_score = None
        _assert_failure(_send(client, _SIXTY, stream))
        if fault != "missing":
            assert injected
            assert all("75Hz" not in call.args[0][0] for call in lab.index.embed.call_args_list)
            assert all("75Hz" not in call.args[0][0][0] for call in lab.model.compute_score.call_args_list)
        fault = ""
        lab.model.compute_score = Mock(side_effect=_score)
        assert _send(client, _SIXTY, stream)["outcome"] == "yes"


def test_bound_goals_expire_with_task():
    expected = _CASES["D1-60"].goals
    run = SimpleNamespace(authority=SimpleNamespace(task_id="active"))
    def stream(state, **kwargs):
        yield "first"
        raise RuntimeError("synthetic")

    runner = preview.LiveRunner(SimpleNamespace(stream=stream), targets={_SIXTY: expected})
    with pytest.raises(ValueError):
        runner.bound_goals(run)
    work = runner.stream({"original_query": _SIXTY, "task_id": "active"})
    assert next(work) == "first" and runner.bound_goals(run) == expected
    with pytest.raises(ValueError):
        runner.bound_goals(SimpleNamespace(authority=SimpleNamespace(task_id="stale")))
    with pytest.raises(RuntimeError):
        next(work)
    with pytest.raises(ValueError):
        runner.bound_goals(run)
