"""SPEC-149 开发探针。真实模型计费，仅显式运行，沿用 Phase 8 样本、指纹与两库核验。"""
import argparse
import logging
import os
from pathlib import Path
from unittest.mock import patch

import json
from time import monotonic
from knowledge.test import live_phase8_probe as baseline


def events(client, path):
    frames = []
    with client.stream("GET", path + "/events") as response:
        response.raise_for_status()
        for line in response.iter_lines():
            if line.startswith("data: "):
                row = json.loads(line[6:])
                assert row["run_id"] == path.split("/")[-1]
                if frames:
                    assert frames[-1]["status"] == "running"
                    assert frames[-1]["revision"] < row["revision"]
                assert ("data" in row) == (row["status"] == "completed")
                frames.append(row)
    assert frames and frames[-1]["status"] != "running"
    return frames[-1]


def query(client, items, question):
    start = monotonic()
    assert client.get("/api/runs").json()["ttl"] == 1800
    body = dict(items=items, question=question)
    path = "/api/runs/" + client.post("/api/runs", json=body).raise_for_status().json()["run_id"]
    assert events(client, path)["status"] == "queued"
    assert client.post(path + "/plan").status_code == 202
    paused = events(client, path)
    first = monotonic()
    assert paused["status"] == "paused" and paused["step"] == 1
    assert events(client, path) == paused
    assert client.post(path + "/continue").status_code == 202
    final = events(client, path)
    elapsed = monotonic() - start
    assert final["status"] == "completed" and final["items"] == items
    assert client.post(path + "/continue").status_code == 409
    assert events(client, path) == final
    return final["data"], round(first - start, 3), round(elapsed, 3)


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
        # 仅替换探针发起请求的传输流程。数据库、裁决条件和题目保持不变。
        with patch.object(baseline, "query", query):
            raise SystemExit(baseline.audit(args.config))
    except Exception as exc:
        raise SystemExit(type(exc).__name__) from None
