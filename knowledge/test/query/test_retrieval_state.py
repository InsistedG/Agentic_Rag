"""状态输入、事件合并与图通道的隔离测试。"""
import json
from copy import deepcopy
from itertools import permutations

import pytest
from pydantic import ValidationError

from knowledge.processor.query_process.retrieval.contracts import Attempt, RetrievalRequest
from knowledge.processor.query_process import state


def request():
    return RetrievalRequest(run_ref="run-1", deadline=123.0, grants={"kg": "kg-1"})


def event(channel="kg", **kwargs):
    return dict(dict(run_ref="run-1", task="root", round=1, attempt=channel + "-1",
                     channel=channel, status="ok", started=True, elapsed_ms=1.25), **kwargs)


def test_state_boundary_new_runs():
    """SC-040 / TEST-040 每次运行和旧的默认值完全隔离。"""
    a = RetrievalRequest(deadline=0)
    b = RetrievalRequest(deadline=0)
    assert a.run_ref and b.run_ref and a.run_ref != b.run_ref
    assert a.task == b.task == "root" and a.round == b.round == 1
    assert "retrieval_request" in state.GovernedState.__annotations__
    assert "retrieval_request" not in state.QueryGraphState.__annotations__
    assert not state.create_default_state().get("retrieval_events")
    raw = {"kg": "kg-1"}
    c = RetrievalRequest(deadline=1., grants=raw)
    raw["kg"] = "changed"
    assert c.grants == {"kg": "kg-1"}


@pytest.mark.parametrize("bad", [
    {"schema_version": 2}, {"schema_version": True}, {"deadline": float("inf")},
    {"round": 0}, {"round": 1.0}, {"run_ref": ""}, {"snapshot": 1.24},
    {"grants": {"rogue": "x"}}, {"grants": {"kg": ""}}, {"client": object()},
    {"token": "not-a-credential"}, {"session": {"authorization": "forbidden"}},
])
def test_state_boundary_wire(bad):
    """SC-041 / TEST-041 新版本与非有限数值不可静默还原。"""
    obj = request()
    assert RetrievalRequest.model_validate_json(obj.model_dump_json()) == obj
    with pytest.raises(ValidationError):
        RetrievalRequest.model_validate({**obj.model_dump(), **bad})


@pytest.mark.parametrize("bad", [
    {"run_ref": "elsewhere"}, {"task": "elsewhere"}, {"round": 2}, {"channel": "web"},
    {"attempt": "another"}, {"answer": "forbidden"}, {"outcome": "answer"},
    {"history": []}, {"grants": {}}, {"tokens": True}, {"cost": -1.0}, {"elapsed_ms": -1.},
    {"reason": "synthetic secret"}, {"status": "custom"},
])
def test_state_boundary_patch(bad):
    """SC-042 / TEST-042 归属及写入白名单。"""
    valid = Attempt.receive(event(), request(), "kg")
    assert valid.channel == "kg"
    with pytest.raises(ValueError):
        Attempt.receive(event(**bad), request(), "kg")
    assert valid.model_dump()["run_ref"] == "run-1"


def patch(source, **kw):
    from knowledge.processor.query_process.retrieval.merge import event_patch
    return event_patch(Attempt.model_validate(event(source, **kw)), "a" * 64)


def test_merge_permutations():
    """SC-043 / TEST-043 四个事件的 24 种排列和三种分组完全等价。"""
    from knowledge.processor.query_process.retrieval.merge import merge_events as merge
    from knowledge.processor.query_process.retrieval.contracts import CHANNELS
    original = [patch(name, tokens=i) for i, name in enumerate(CHANNELS)]
    saved = deepcopy(original)
    expected = None
    for a, b, c, d in permutations(original):
        left = merge(merge(merge(a, b), c), d)
        right = merge(a, merge(b, merge(c, d)))
        pair = merge(merge(a, b), merge(c, d))
        assert len(left) == 4
        expected = expected or json.dumps(left)
        assert all(json.dumps(x) == expected for x in (left, right, pair, merge({}, left)))
    assert original == saved


def test_merge_replay():
    """SC-044 / TEST-044 重放去重，未知用量不充零，独立尝试分别结算。"""
    from knowledge.processor.query_process.retrieval.merge import merge_events as merge, usage
    a, b = patch("kg", tokens=2, cost=.2), patch("web", tokens=3, cost=.3)
    ab = merge(a, b)
    assert merge(ab, a) == merge(b, a) == ab
    assert usage(merge(ab, ab)) == {"attempts": 2, "tokens": 5, "cost": .5}
    assert usage(merge(ab, patch("kg", attempt="kg-2"))) == {
        "attempts": 3, "tokens": None, "cost": None}
    assert usage(merge(ab, patch("hyde", status="skipped", started=False))) == usage(ab)
    assert "retrieval_events" in state.GovernedState.__annotations__


@pytest.mark.parametrize("other", ["body", "status", "tokens"])
def test_merge_conflict(other):
    """SC-045 / TEST-045 相同事件号、不同载荷产生与分组无关的吸收冲突。"""
    from knowledge.processor.query_process.retrieval.merge import event_patch, merge_events, usage
    a = patch("kg")
    b = (event_patch(Attempt.model_validate(event()), "b" * 64) if other == "body"
         else patch("kg", **{other: "error" if other == "status" else 5}))
    conflict = merge_events(a, b)
    assert conflict == merge_events(b, a) == merge_events(conflict, a)
    with pytest.raises(ValueError, match="event_conflict"):
        usage(conflict)
    assert "synthetic" not in json.dumps(conflict)
