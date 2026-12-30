"""固定用于改动前后对照的合成样本。"""
import hashlib
from pathlib import Path

from fastapi.testclient import TestClient


def test_paths(replay):
    """TEST-010 / SC-010 同一编译图的两条路径。"""
    from knowledge.processor.query_process.main_graph import query_app

    path = Path("knowledge/evaluation/data/testset_mixed.json")
    assert hashlib.sha256(path.read_bytes()).hexdigest() == (
        "5c8a209659d015f0387dfa6d61489947eeea70e1bc2b55c135389276c975d23b")
    for query in ("?", "D"):
        nodes = [name for update in query_app.stream({
            "original_query": query, "session_id": "fixture", "is_stream": False,
        }) for name in update]
        if query == "?":
            assert nodes == ["item_name_confirm", "answer_output"]
            assert not replay.prompts
        else:
            assert nodes[:2] == ["item_name_confirm", "multi_search"]
            assert sorted(nodes[2:6]) == [
                "query_kg", "search_embedding", "search_embedding_hyde", "web_search_mcp"]
            assert nodes[6:] == ["join", "rrf", "rerank", "answer_output"]
    assert len(replay.prompts) == 1
    assert "SYNTH-A" in replay.prompts[0] and "SYNTH-W" in replay.prompts[0]
    assert sorted(replay.count.values()) == [1, 1, 1, 1]
    assert replay.writes.count("assistant") == 2
    print("replay", dict(replay.count), "visible A/W",
          [replay.prompts[0].count(k) for k in ("SYNTH-A", "SYNTH-W")], "assistant", 2)


def test_api_fields(controls, replay):
    """TEST-039 / SC-039 固定既有成功响应字段和流式事件。"""
    from knowledge.api.query_router import create_query_app
    from knowledge.utils.sse_util import get_sse_queue

    with TestClient(create_query_app(), base_url="https://testserver",
                    headers={"Origin": "https://testserver"}) as client:
        sync = client.post("/query", json={"query": "D"}).json()
        assert {"message", "session_id", "status", "answer", "error"} <= sync.keys()
        assert sync["answer"] == "ok" and sync["status"] == "completed"
        response = client.post("/query", json={"query": "D", "is_stream": True}).json()
        assert {"message", "session_id", "task_id"} <= response.keys()
        events = get_sse_queue(response["task_id"])
        names = [row["event"] for row in list(events.queue)]
        assert set(names) >= {"progress", "node_log", "delta", "final"}
        assert names[-1] == "final" and names.count("final") == 1


def test_paired_replay(replay, capsys):
    """TEST-010、TEST-013 / SC-010、SC-013 同一观察器按题捕获入模与调用计数。"""
    import json
    import time
    from knowledge.processor.query_process.main_graph import query_app
    from knowledge.processor.query_process.config import get_config
    from langsmith import tracing_context

    source = Path("knowledge/evaluation/data/testset_mixed.json")
    assert hashlib.sha256(source.read_bytes()).hexdigest() == (
        "5c8a209659d015f0387dfa6d61489947eeea70e1bc2b55c135389276c975d23b")
    data = json.loads(source.read_bytes())
    assert len(data) == 25
    rows = []
    candidate = hasattr(get_config(), "search_limit")
    for i, item in enumerate(data, 1):
        previous = replay.count.copy()
        start = time.perf_counter()
        with tracing_context(enabled=False):
            result = query_app.invoke({"original_query": item["query"], "session_id": f"fixture-{i}",
                                       "is_stream": False})
        ms = round((time.perf_counter() - start) * 1000, 3)
        capsys.readouterr()  # 丢弃旧节点打印的原文。
        prompt = replay.prompts[-1]
        hits = [prompt.count(label) for label in ("SYNTH-A", "SYNTH-W")]
        assert hits == [1, 1 if candidate else 2]
        assert result["answer"] == "ok" and len(replay.prompts) == i
        assert sorted((replay.count - previous).values()) == [1] * 4
        assert replay.writes.count("assistant") == i
        if candidate:
            assert result["outcome"] == "answer"
            assert [d["text"] for d in result["visible_evidence"]] == ["SYNTH-A", "SYNTH-W"]
        rows.append([i, *hits, ms])
    with capsys.disabled():
        print("PAIR", "candidate" if candidate else "base", json.dumps(rows))
