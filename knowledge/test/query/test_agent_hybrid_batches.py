"""TEST-323 / SC-323 验证真实双通道节点对单查询响应的整体约束。"""
from dataclasses import replace

import pytest

from knowledge.processor.query_process.agent.tools import ToolRun
from knowledge.processor.query_process.config import get_config
from knowledge.processor.query_process.retrieval.registry import Registry
from knowledge.test.query.phase2_fixtures import Lab
from knowledge.test.query.test_agent_tools import action
from knowledge.test.query.test_milvus_hit_identity import ID, _sdk
from knowledge.test.query.test_retrieval_adapters import branch


@pytest.fixture(params=["embedding", "hyde"])
def fetch(request, isolated, monkeypatch):
    lab = Lab()
    lab.install(monkeypatch)
    channel = request.param

    def perform(response, k=None, *, guarded=True):
        options = {"use_search_limits": k is not None, "embedding_search_limit": 7, "hyde_search_limit": 13}
        if k is not None:
            options[channel + "_search_limit"] = k
        calls = []

        def search(**kwargs):
            dense, sparse = kwargs["reqs"]
            calls.append((kwargs["limit"], dense.limit, sparse.limit))
            return response

        monkeypatch.setattr(lab, "hybrid_search", search)
        if guarded:
            run = ToolRun(Registry(replace(get_config(), **options)), isolated=True, snapshot="test")
            result = run.perform(*action(tool=channel))
        else:
            result = branch(channel, **options)
        assert calls == [(k or 10,) * 3]
        assert result.attempt.started and result.attempt.channel == channel
        return result

    return perform


def _reject(result):
    assert (result.attempt.status, result.attempt.reason) == ("error", "invalid_response")
    assert not result.candidates and not result.extras


@pytest.mark.parametrize("bad", [None, False, 0, {}, "", (), [None], [()], [False], [{}], [[], []]])
def test_bad_container_cannot_be_empty(fetch, bad):
    _reject(fetch(bad))


@pytest.mark.parametrize("shape", ["head", "tail", "both", "tuple", "mapping"])
def test_extra_group_or_wrong_container(fetch, shape):
    good = _sdk([ID], [ID])[0]
    groups = {"head": [good, []], "tail": [[], good], "both": [good, good],
              "tuple": (good,), "mapping": {0: good}}
    _reject(fetch(groups[shape]))


@pytest.mark.parametrize("k", [None, 1, 2, 7, 13])
@pytest.mark.parametrize("overflow", [False, True])
def test_sdk_result_limit_before_row_filtering(fetch, k, overflow):
    primary = list(range(ID, ID + (k or 10) + int(overflow)))
    nested = primary.copy()
    if overflow:
        nested[-1] += 1  # 即使最后一行会在适配器里因错号被剔除，原回包仍超限。
    result = fetch(_sdk(primary, nested), k)
    if overflow:
        _reject(result)
    else:
        assert result.attempt.status == "ok" and not result.attempt.warnings
        assert [(c.rank, c.chunk_id) for c in result.candidates] == list(enumerate(map(str, primary), 1))


@pytest.mark.parametrize("empty", [[], [[]]])
def test_empty_stays_empty(fetch, empty):
    result = fetch(empty)
    assert result.attempt.status == "empty" and not result.attempt.reason and not result.candidates


def test_legacy_first_group_unchanged(fetch):
    group = _sdk([ID, ID + 1], [ID, ID + 1])[0]
    result = fetch([group, []], k=1, guarded=False)
    assert result.attempt.status == "ok"
    assert [c.chunk_id for c in result.candidates] == [str(ID), str(ID + 1)]
