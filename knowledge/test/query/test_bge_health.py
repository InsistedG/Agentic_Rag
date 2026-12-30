"""TEST-566 / SC-566 · 只读取证的成功必须经过完整链路和逐款核对。"""
import json
from types import SimpleNamespace

import pytest

from knowledge.test import live_phase18_probe as probe
from knowledge.test.query.test_inference_retrieval import sample, A, B

pytestmark = pytest.mark.usefixtures("isolated")


@pytest.fixture
def trial(monkeypatch):
    service, client, lab, case = sample(monkeypatch)
    service.client = service.hyde_client = service.kg_client = None
    docs = {(name, case["gold"][i]): lab.catalog(name, "embedding")[0]
            for i, name in enumerate((A, B))}
    case = {key: case[key] for key in ("items", "question")}
    case["id"] = "U04"
    yield service, lab, case, docs
    assert not client.sent


def measure(row):
    service, lab, case, docs = row
    output = probe.measure(service, case, docs)
    body = json.dumps(output, ensure_ascii=False, allow_nan=False)
    assert not any(part in body for part in (*case["items"], case["question"], *docs.values(),
                                               *(k[1] for k in docs), "unsafe"))
    assert lab.calls["embedding"] <= 2 and not lab.calls["hyde"] and not lab.calls["kg_load"]
    return output


@pytest.mark.parametrize("width", [1, 2])
def test_healthy_graph_and_stable_signature(trial, width):
    service, lab, case, docs = trial
    if width == 1:
        case.update(items=[A], question="怎样接 HDMI？")
    result = measure(trial)
    assert result["state"] == "ok" and result["id"] == case["id"]
    assert 0 < result["ms"] < result["budget_ms"] <= 25000
    assert len(result["slots"]) == width and lab.calls["embedding"] == width
    for slot in result["slots"]:
        assert slot["status"] == "ok" and len(slot["signature"]) == 64
        assert slot["candidates"] == slot["fused"] == slot["ranked"] == slot["owned"] == slot["visible"] == 1
    again = probe.measure(service, case, docs)
    assert result["slots"] == again["slots"]


@pytest.mark.parametrize("name", ["client", "kg_client", "hyde_client"])
def test_one_hidden_model_forbids_all_requests(trial, name):
    service, lab, *_ = trial
    setattr(service, name, object())
    assert measure(trial)["state"] == "blocked"
    assert not lab.calls["embedding"]


@pytest.mark.parametrize("failure", ["missing", "timeout", "empty", "exception", "private", "changed", "unowned"])
@pytest.mark.parametrize("item", [A, B])
def test_partial_result_cannot_pass(trial, item, failure):
    service, lab, _, docs = trial
    original = lab.catalog
    def content(name, channel):
        if name == item:
            if failure == "empty":
                return []
            if failure == "timeout":
                raise TimeoutError("unsafe")
            if failure == "exception":
                raise ValueError("unsafe")
            if failure == "private":
                return ["https://example.invalid/unsafe"]
        return original(name, channel)

    lab.catalog = content
    key = next(k for k in docs if k[0] == item)
    if failure == "private":
        text = lab.catalog(item, "embedding")[0]
        docs[item, str(lab.entry(item, text)["chunk_id"])] = text
    if failure == "missing":
        del docs[key]
    if failure == "changed":
        docs[key] = "不同来源。"
    if failure == "unowned":
        service.confirm = lambda keys: set(keys) - {key}
    result = measure(trial)
    expected = dict(missing="ownership", changed="ownership", unowned="ownership", private="visible",
                    exception="retrieval", empty="retrieval", timeout="retrieval")
    assert result["state"] == expected[failure]
    assert len(result["slots"]) == 2
    assert not all(s["signature"] for s in result["slots"])


def test_owner_lookup_failure_is_sanitized(trial):
    def down(_):
        raise RuntimeError("unsafe")
    trial[0].confirm = down
    assert measure(trial)["state"] == "ownership"


@pytest.mark.parametrize("mode", ["filtered", "leak", "lost", "mismatch", "absent", "original_changed"])
def test_known_missing_graph_rows_are_filtered_exactly(monkeypatch, trial, mode):
    """TEST-566 / SC-566 · 检查实时归属与快照交集。"""
    service, lab, case, docs = trial
    extra = "额外的未确认来源。"
    original = lab.catalog
    lab.catalog = lambda name, channel: original(name, channel) + ([extra] if name == B else [])
    key = (B, str(lab.entry(B, extra)["chunk_id"]))
    originals = {**docs, key: extra}
    if mode == "absent":
        del originals[key]
    if mode == "original_changed":
        originals[key] = "不同版本。"
    if mode != "leak":
        service.confirm = lambda keys: set(keys) - {key}
    if mode == "lost":
        service.confirm = lambda keys: {k for k in keys if k[0] == A}
    if mode == "mismatch":
        docs[key] = extra
    result = probe.measure(service, case, docs, originals=originals)
    assert result["state"] == ("ok" if mode == "filtered" else "ownership")
    if mode == "filtered":
        slot = result["slots"][1]
        assert slot["candidates"] == slot["ranked"] == 2
        assert slot["owned"] == slot["filtered"] == slot["visible"] == 1
        assert extra not in str(result)


@pytest.mark.parametrize("scores", [None, [], [float("nan")]])
def test_no_reranking_fallback_in_readiness(trial, monkeypatch, scores):
    from knowledge.tools import reranker_utils
    ranker = None if scores is None else SimpleNamespace(compute_score=lambda _: scores)
    monkeypatch.setattr(reranker_utils, "get_reranker_model", lambda: ranker)
    assert measure(trial)["state"] == "ranking"


def test_clarification_and_extra_fields_cannot_trigger_test(trial):
    _, lab, case, _ = trial
    case.update(items=[A], question="两款分别提供什么接口？")
    assert measure(trial)["state"] == "selection"
    case.update(question="怎样连接 HDMI？", gold=["unused"])
    assert measure(trial)["state"] == "blocked"
    assert not lab.calls["embedding"]


def test_timeout_before_first_dispatch(trial, monkeypatch):
    from knowledge.services.live_agent import LiveRun
    monkeypatch.setattr(LiveRun, "check", lambda _: (_ for _ in ()).throw(TimeoutError("unsafe")))
    assert measure(trial)["state"] == "timeout"
    assert not trial[1].calls["embedding"]


def test_deadline_checked_after_visible_window(trial, monkeypatch):
    from knowledge.test.live_phase13_retrieval import _Inspect
    real = _Inspect._select
    def expire(self, *args):
        rows = real(self, *args)
        self.graph.run.authority.clock = lambda: self.graph.run.request.deadline
        return rows
    monkeypatch.setattr(_Inspect, "_select", expire)
    assert measure(trial)["state"] == "timeout"
