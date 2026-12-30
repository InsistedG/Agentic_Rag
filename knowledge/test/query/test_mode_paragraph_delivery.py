"""SC-358 / TEST-358 合片在真实决策、来源投影和回答之间保持一致。"""
import re

import pytest

from knowledge.processor.query_process.agent.origins import delivery_origins, project_origins
from knowledge.processor.query_process.agent.service import DecisionService
from knowledge.test.query.agent_samples import SamplePlanner
from knowledge.test.query.decision_samples import ATTR, DecisionLab, chain
from knowledge.test.query.test_agent_query_host import boundaries
from knowledge.test.query.test_agent_query_service import _build
from knowledge.test.query.test_agent_tools import run
from knowledge.test.query.test_query_delivery import browser, events
from knowledge.test.query.test_decision_service import service_lab


def _lines(item):
    low = f"{item} 在 1080p 60Hz 下支持 {ATTR[item]}。"
    high = low.replace("60Hz", "75Hz")
    if item == "D2":
        high = high.replace("支持", "不支持")
    return low, high


def _manual(item, *, reverse=False, split=False, conflict=False):
    rows = list(_lines(item))
    if conflict and item == "D2":
        rows.append(rows[1].replace("不支持", "支持"))
    if reverse:
        rows.reverse()
    return rows if split else ["\n".join(rows)]


@pytest.mark.parametrize("condition,code", [("1080p 60Hz", "yes"), ("1080p 75Hz", "no")])
@pytest.mark.parametrize("conflict", [False, True])
def test_coexisting_claims_and_origins(service_lab, condition, code, conflict):
    service_lab.catalog = lambda name, channel: _manual(name, conflict=conflict)
    intent = chain("D2", condition)
    result = DecisionService(run(), SamplePlanner(), collect_origins=True,
                             read_mode_paragraphs=True).respond(intent)
    expected = "conflict" if conflict and code == "no" else code
    assert result.code == expected and result.attempts == 4 and result.rounds == 0
    assert len(result.citations) == (5 if expected == "conflict" else 4)
    assert len(result.citation_origins) == 4
    assert all(condition in c.text for c in result.citations)
    assert all(o.hits[0].round == 1 and o.hits[0].channel == "embedding" for o in result.citation_origins)
    assert len(delivery_origins(result.citation_origins, result.text, ["答案已核验"])) == 4
    if expected == "conflict":
        assert "D2 在 1080p 75Hz 下不支持" in result.text and "D2 在 1080p 75Hz 下支持" in result.text
        assert not result.eligible


@pytest.mark.parametrize("fault", ["off", "offset", "digest", "sentence", "item", "polarity"])
def test_project_only_exact_claims(service_lab, fault):
    service_lab.catalog = lambda name, channel: _manual(name)
    intent = chain("D2")
    service = DecisionService(run(), SamplePlanner(), read_mode_paragraphs=True)
    result = service.controller.invoke(intent)
    clip, = result.grades[1].citations
    assert clip.text == _lines("D2")[1]
    args = service.run.request, intent, result
    assert len(project_origins(*args, [clip], read_mode_paragraphs=True)) == 1
    if fault == "off":
        assert not project_origins(*args, [clip])
        return
    changes = {"offset": {"start": 0}, "digest": {"digest": "f"*64},
               "sentence": {"text": _lines("D2")[0]}, "item": {"goal": "g3"},
               "polarity": {"polarity": "supports"}}
    assert not project_origins(*args, [clip.model_copy(update=changes[fault])], read_mode_paragraphs=True)


@pytest.mark.parametrize("flag", [1, 0, None, {}, "yes"])
def test_decision_option_is_boolean(service_lab, flag):
    with pytest.raises(ValueError, match="invalid_mode_paragraphs"):
        DecisionService(run(), SamplePlanner(), read_mode_paragraphs=flag)


# SC-359 / TEST-359 不经浏览器脚本装配候选工作台，验证真实路由和发布。
def _app(**options):
    from knowledge.api.app import create_agent_app

    service = _build(**options)
    return create_agent_app(service=service, public_catalog=service.catalog, simulated=True, show_origins=True)


def _query(client, sid, mode, stream, override):
    post = client.post("/query", json={"query": chain("D2", mode).question, "session_id": sid,
                                       "is_stream": stream, "read_mode_paragraphs": override},
                       headers={"Prefer": 'include="citation-origins"'})
    assert post.status_code == 200
    row = post.json()
    current = row["session_id"]
    assert sid is None or sid == current
    if stream:
        assert "answer" not in row
        frames = events(client.get("/stream/" + row["task_id"]))
        assert frames[-1][0] == "final"
        assert all("answer" not in data and "citation_origins" not in data for _, data in frames[:-1])
        row = frames[-1][1]
    assert row["status"] == "completed" and "答案已核验" in row["done_list"]
    return current, row


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("split", [False, True])
@pytest.mark.parametrize("filtered", [False, True])
def test_split_and_joined_match(boundaries, stream, reverse, split, filtered):
    lab, _ = boundaries
    lab.catalog = lambda item, channel: _manual(item, reverse=reverse, split=split)
    sid = None
    with browser(_app(read_mode_paragraphs=True, filter_display_modes=filtered)) as client:
        for rate, verdict, index in [("75Hz", "no", 1), ("60Hz", "yes", 0), ("75Hz", "no", 1)]:
            sid, row = _query(client, sid, "1080p " + rate, stream, False)
            assert row["outcome"] == verdict and len(row["done_list"]) == 5
            assert len(row["citation_origins"]) == len(re.findall(" · 原片 ", row["answer"])) == 4
            for item in ("H1", "D2", "S1", "S2"):
                chosen = _lines(item)[index]
                full = chosen if split else lab.catalog(item, "embedding")[0]
                cid = str(DecisionLab.entry(item, full)["chunk_id"])
                assert f"{chosen}〔{item} · 原片 {cid}〕" in row["answer"]
                assert _lines(item)[1-index] not in row["answer"]
                assert dict(item=item, chunk_id=cid, hits=[dict(channel="embedding", round=1)]) in row["citation_origins"]
    assert lab.calls["embedding"] == 12 and not lab.calls["hyde"]


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("options", [{}, {"filter_display_modes": True}, {"read_mode_paragraphs": False}])
def test_disabled_even_with_request_override(boundaries, stream, options):
    lab, _ = boundaries
    lab.catalog = lambda item, channel: _manual(item)
    with browser(_app(**options)) as client:
        _, row = _query(client, None, "1080p 75Hz", stream, True)
        assert row["outcome"] == "unknown" and not row.get("citation_origins")
        assert " · 原片 " not in row["answer"] and "定向补查 1" in row["done_list"]


@pytest.mark.parametrize("bad", [1, 0, None, "true", []])
def test_invalid_service_settings(boundaries, bad):
    with pytest.raises(ValueError, match="invalid_agent_resources"):
        _app(read_mode_paragraphs=bad)


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("extra", ["此说明作废。", "仅限海外版。", "说明示例。", "还需外接显卡。"])
def test_context_lost_never_published(boundaries, extra, stream):
    lab, _ = boundaries
    lab.catalog = lambda item, channel: [_manual(item)[0] + (extra if item == "D2" else "")]
    with browser(_app(read_mode_paragraphs=True)) as client:
        _, row = _query(client, None, "1080p 60Hz", stream, False)
        assert row["outcome"] == "unknown" and "D2 · 原片" not in row["answer"]
        assert {r["item"] for r in row["citation_origins"]} == {"H1", "S1", "S2"}
        assert extra not in row["answer"]
