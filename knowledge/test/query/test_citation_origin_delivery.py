"""SC-200 来源仅附在显式启用的本地多轮终态，正文先核验、进度不带原片。"""
import json
import re

import pytest

from knowledge.api import query_router
from knowledge.test.query.decision_samples import chain
from knowledge.test.query.test_memory_preview import ORIGIN, ask, client, create_preview
from knowledge.test.query.test_replan_delivery import FULL
from knowledge.utils import task_utils


FIELD = "citation_origins"
FAKE = [{"item": "D9", "chunk_id": "7", "hits": [{"round": 1, "channel": "kg"}]}]


def _submit(c, text, stream):
    payload = {"query": text, "is_stream": stream, FIELD: FAKE, "collect_origins": True}
    r = c.post("/query", json=payload)
    assert r.status_code == 200
    data = r.json()
    if stream:
        assert FIELD not in data
        task = data["task_id"]
        frames = c.get("/stream/" + task).text
        before, final = frames.split("event: final\ndata: ")
        assert FIELD not in before and "原片" not in before and "D9" not in before
        data = json.loads(final)
        assert task_utils.get_task_result(task, FIELD) == ""
        assert FIELD not in task_utils.query_progress(task)
    return data


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("question,extra", [
    (FULL, {"S5": ("hyde", 2), "S6": ("kg", 3)}),
    (chain("D4").question, {"D4": ("hyde", 2)}),
    (chain("D5").question, {}), ("A1 有哪些接口？", {}), (chain("D3").question, {}),
])
def test_citation_origin_delivery_verified(isolated, monkeypatch, stream, question, extra):
    """TEST-200 / SC-200 精确绑定每条实际引用，冲突、缺证和重规划都按原片核对。"""
    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c:
        row = _submit(c, question, stream)
        assert row["status"] == "completed" and "答案已核验" in row["done_list"]
        refs = re.findall(r"〔([A-Z][0-9]) · 原片 ([0-9]+)〕", row["answer"])
        assert refs and all(int(cid) > 2**53 for _, cid in refs)
        assert FIELD in row
        origins = row[FIELD]
        assert len(origins) == len(refs)
        for name, cid in refs:
            channel, turn = extra.get(name, ("embedding", 1))
            assert {"item": name, "chunk_id": cid, "hits": [{"channel": channel, "round": turn}]} in origins
        if question == FULL:
            assert [app.state.lab.calls[k] for k in ("embedding", "hyde", "kg_load")] == [4, 2, 1]


@pytest.mark.parametrize("stream", [False, True])
def test_citation_origin_delivery_default(isolated, monkeypatch, stream):
    """TEST-200 / SC-200 即便共享同一合成图和请求头，未启用的应用不附带来源。"""
    enabled = create_preview(monkeypatch, ORIGIN)
    with client(enabled) as a, client(query_router.create_query_app()) as b:
        row = _submit(b, FULL, stream)
        shown = _submit(a, FULL, stream)
        assert row["answer"] == shown["answer"] and row["outcome"] == "yes"
        assert FIELD not in row and FIELD in shown


@pytest.mark.parametrize("stream", [False, True])
def test_citation_origin_delivery_no_proof(isolated, monkeypatch, stream):
    """TEST-200 / SC-200 直接回答、澄清、空查、异常与遗忘均无来源字段。"""
    with client(create_preview(monkeypatch, ORIGIN)) as c:
        for question in ("你好", "A1 和 B 系列有哪些接口？", "C1 的接口", "T1 的接口", "忘记设备"):
            row = _submit(c, question, stream)
            assert FIELD not in row and "原片" not in row["answer"]


@pytest.mark.parametrize("action", ["forget", "replace", "clear", "other"])
def test_citation_origin_delivery_revoked(isolated, monkeypatch, action):
    """TEST-200 / SC-200 他人订阅不取走任务，已失效的排队结果不能发布标签或原片。"""
    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c:
        data = c.post("/query", json={"query": FULL, "is_stream": True}).json()
        sid, path = data["session_id"], "/stream/" + data["task_id"]
        if action == "other":
            with client(app) as b:
                ask(b, "你好")
                denied = b.get(path)
                assert denied.status_code == 404 and FIELD not in denied.text
                # 两个客户端共享宿主，退出任一 lifespan 会关闭本次内存存储。
                assert FIELD in c.get(path).text
            return
        if action == "clear":
            assert c.delete("/history/" + sid, headers={
                "Idempotency-Key": "withdraw", "If-Match": "1",
            }).status_code == 200
        else:
            ask(c, "忘记设备" if action == "forget" else "A1 的接口", sid)
        denied = c.get(path)
        assert FIELD not in denied.text and "原片" not in denied.text
        if action == "clear":
            assert denied.status_code == 404
        else:
            assert json.loads(denied.text.split("event: final\ndata: ")[1])["status"] == "failed"


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("fault", ["moved", "raw", "error"])
def test_citation_origin_delivery_optional(isolated, monkeypatch, stream, fault):
    """TEST-200 / SC-200 元数据故障不能破坏终态，错位、裸字典和异常正文不得外传。"""
    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c:
        normal = _submit(c, FULL, stream)
        assert FIELD in normal
        original = query_router.query_app.stream

        def damaged(state):
            for event in original(state):
                output = event["answer_output"]
                if fault == "moved":
                    output["answer"] = output["answer"].replace("〔H1 ·", "〔H9 ·")
                elif fault == "raw":
                    output[FIELD] = FAKE
                yield event

        def broken(*args):
            raise ValueError("SYNTHETIC_PRIVATE")

        if fault == "error":
            monkeypatch.setattr(app.state, "citation_projector", broken)
        else:
            monkeypatch.setattr(query_router.query_app, "stream", damaged)
        row = _submit(c, FULL, stream)
        assert row["status"] == "completed" and row["outcome"] == normal["outcome"]
        assert FIELD not in row and "SYNTHETIC_PRIVATE" not in str(row)
        if fault != "moved":
            assert row["answer"] == normal["answer"]


@pytest.mark.parametrize("hits", [
    [("embedding", 1), ("embedding", 1)],
    [("hyde", 2)],
    [("kg", 3)],
])
def test_citation_origin_delivery_malformed_hits(hits):
    """TEST-200 / SC-200 已生成的标签也要与本次交付阶段一致，重复命中或虚构轮次整体撤下。"""
    from knowledge.processor.query_process.agent.origins import CitationOrigin, OriginHit
    from knowledge.test.query.memory_preview import _project_origins

    labels = (CitationOrigin(item="A1", chunk_id="1", hits=tuple(
        OriginHit(channel=channel, round=turn) for channel, turn in hits)),)
    assert _project_origins(labels, "已核实。〔A1 · 原片 1〕", ("答案已核验",)) is None
