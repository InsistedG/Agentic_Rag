"""Phase 8 开发样例。仅显式启动，调用收费的本机真实服务，独立只读回查。"""
import argparse
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
from time import monotonic

CASES = [[["华为显示器 B3-241H"],"如何使用 HDMI 连接计算机？"],[["华为显示器 B3-241H","华为显示器 B3-211H"],"对比这两款显示器，分别如何使用 HDMI 连接计算机？"],[["华为显示器 B3-241H"],"是否支持 8K 240Hz 和雷电 5 同时输出？"]]
ROOT = "http://127.0.0.1:18781"


def digest(obj):
    return sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def query(client, items, question):
    start = monotonic()
    first = None
    terminal = None
    with client.stream("POST", "/api/agent", json=dict(items=items, question=question)) as r:
        r.raise_for_status()
        for line in r.iter_lines():
            if not line.startswith("data: "):
                continue
            event = json.loads(line[6:])
            assert not terminal
            if event["type"] == "progress":
                assert set(event) == {"type", "stage"}
                first = first or monotonic()
            else:
                assert event["type"] == "result"
                terminal = event["data"]
    assert first and terminal
    return terminal, round(first-start, 3), round(monotonic()-start, 3)


def audit(config):
    import httpx
    from dotenv import dotenv_values
    from neo4j import GraphDatabase, READ_ACCESS, Query
    from pymilvus import MilvusClient

    cfg = dotenv_values(config, interpolate=False)
    db = MilvusClient(uri=cfg["MILVUS_URL"])
    passed = 0
    with httpx.Client(base_url=ROOT, headers={"Origin": ROOT}, trust_env=False, timeout=42) as c, \
            GraphDatabase.driver(cfg["NEO4J_URI"], auth=(cfg["NEO4J_USERNAME"], cfg["NEO4J_PASSWORD"]),
                                 max_transaction_retry_time=0) as driver, \
            driver.session(database=cfg["NEO4J_DATABASE"], default_access_mode=READ_ACCESS) as graph:
        assert digest(CASES) == "3683c3d49019eb14d499587fb5826bee7847f8d9db222cd96ac0a4d41fd64b8e"
        assert digest(c.get("/api/products").json()) == "4f1ffa92d19d984192b3ebba0b4b2c86c88663e6d472fda98e6a151d909268d1"
        for i, (items, question) in enumerate(CASES, 1):
            try:
                data, first, elapsed = query(c, items, question)
                sources = data["sources"]
                print(i, first, elapsed, data["path"], data["reason"], data["steps"], data["retrieved"],
                      data["checked"], len(sources), data["usage"], digest(sources), flush=True)
                for row in sources:
                    cid = row["chunk_id"]
                    assert type(cid) is str and cid.isdecimal() and row["item"] in items
                    hits = db.query(cfg["CHUNKS_COLLECTION"], filter=f"chunk_id in [{int(cid)}]",
                                    output_fields=["content", "item_name", "title"], limit=2, timeout=5)
                    assert len(hits) == 1 and hits[0]["item_name"] == row["item"]
                    assert row["text"] == hits[0]["content"][row["start"]:row["end"]]
                    assert graph.run(Query("MATCH (c:Chunk {id:$cid, item_name:$name}) RETURN count(c) AS n",
                                           timeout=4), cid=cid, name=row["item"]).single()["n"] == 1
                if i < 3:
                    assert not data["missing"] and all(any("HDMI" in s["text"].upper() and s["item"] == name
                                                          for s in sources) for name in items)
                else:
                    assert not sources and data["missing"] == items and not data["eligible"]
                passed += 1
            except Exception as exc:
                print(i, "FAILED", type(exc).__name__, flush=True)
    db.close()
    print("DEVELOPMENT", passed, "/", len(CASES))
    return int(passed != len(CASES))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--run-paid-live", action="store_true", required=True)
    args = parser.parse_args()
    logging.disable(logging.CRITICAL)
    for name in list(os.environ):
        if name.lower().endswith("_proxy"):
            os.environ.pop(name)
    try:
        raise SystemExit(audit(args.config))
    except Exception as exc:
        raise SystemExit(type(exc).__name__) from None
