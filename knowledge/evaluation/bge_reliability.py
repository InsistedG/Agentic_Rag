"""Phase 18 · 可复算的本地取证恢复记录。导入、冻结和复算均不发起网络操作。"""
from contextlib import contextmanager
from hashlib import sha256
import json
import math
from pathlib import Path
import re
from time import perf_counter

from . import inference_cases as catalog, trial_cases as trial


BASE = Path(__file__).resolve().parents[1]
ROOT = BASE / "evaluation/reports/phase18"
INJECT = 128
TOTAL = 134
SNAPSHOT = dict(corpus=catalog.CORPUS, ownership=catalog.OWNERS, original=616)
FILES = (
    "api/isolated_manual.py", "api/live_manual.py", "tools/bge_protocol.py", "tools/bge_worker.py",
    "tools/bge_process.py", "tools/bge_runtime.py", "tools/embedding_utils.py", "tools/reranker_utils.py",
    "tools/milvus_utils.py", "tools/normalize_sparse_vector.py", "services/live_agent.py",
    "services/live_evidence.py", "services/live_manual_service.py", "test/live_phase10_probe.py",
    "test/live_phase13_retrieval.py", "test/live_phase18_probe.py", "evaluation/bge_reliability.py",
    "evaluation/data/live_manual_v6.json", "evaluation/trial_cases.py", "evaluation/inference_cases.py",
    "processor/import_process/config.py", "processor/query_process/base.py",
    "processor/query_process/config.py", "processor/query_process/agent/tools.py",
    "processor/query_process/agent/graph.py", "processor/query_process/agent/planning.py",
    "processor/query_process/agent/grading.py", "processor/query_process/nodes/search_embedding.py",
    "processor/query_process/nodes/rerank.py", "processor/query_process/retrieval/registry.py",
    "processor/query_process/retrieval/adapters.py", "processor/query_process/retrieval/contracts.py",
    "processor/query_process/retrieval/evidence.py", "processor/query_process/retrieval/executor.py",
)


def _require(condition):
    if not condition:
        raise ValueError("invalid_trial")


def schedule():
    raw = trial.DATA.read_bytes().replace(b"\r\n", b"\n")
    _require(sha256(raw).hexdigest() == trial.SAMPLES)
    group = json.loads(raw)[:18]
    return [{k: group[i % 18][k] for k in ("id", "items", "question")} for i in range(TOTAL)]


def _positive(v, limit):
    return type(v) in (float, int) and 0 < v <= limit and math.isfinite(v)


def _signature(v):
    return type(v) is str and re.fullmatch("[a-f0-9]{64}", v) is not None


def _slot_ok(slot, number, fault):
    fields = ("candidates", "fused", "ranked", "owned", "filtered", "visible")
    if (type(slot) is not dict or slot.keys() != {"slot", "status", "signature", *fields}
            or type(slot["slot"]) is not int or slot["slot"] != number
            or not all(type(slot[k]) is int and slot[k] >= 0 for k in fields)):
        return False
    if fault:
        return slot["status"] == "error" and not any(slot[k] for k in fields) and slot["signature"] == ""
    return (slot["status"] == "ok" and _signature(slot["signature"])
            and 0 < slot["owned"] <= slot["ranked"] <= slot["fused"] <= slot["candidates"] <= 16
            and slot["ranked"] <= 12 and slot["owned"] + slot["filtered"] == slot["ranked"]
            and 0 < slot["visible"] <= 9700 // 39)


def _meta_ok(meta):
    if type(meta) is not dict or meta.keys() != {"before", "after", "calls", "model", "startup_ms",
                                                "recovery_ms", "closed", "fault", "stop", "runtime"}:
        return False
    snapshot = meta["runtime"]
    if (type(snapshot) is not dict or snapshot.keys() != {"state", "generation", "failures", "rebuilds"}
            or any(type(snapshot[k]) is not int for k in ("generation", "failures", "rebuilds"))):
        return False
    return (snapshot["state"] == "ready" and snapshot["generation"] in (2, 3)
            and snapshot["generation"] - 1 == snapshot["failures"] == snapshot["rebuilds"]
            and meta["before"] == meta["after"] == SNAPSHOT
            and all(type(meta[k]["original"]) is int for k in ("before", "after"))
            and meta["model"] is None and type(meta["calls"]) is int and meta["calls"] == 0
            and meta["closed"] is True and meta["stop"] == "complete" and meta["fault"] == "owned_exit"
            and all(_positive(meta[k], 120000) for k in ("startup_ms", "recovery_ms")))


def _row_ok(row, n, case, generation):
    fault = n == INJECT
    return (type(row) is dict and row.keys() == {"position", "generation", "id", "state", "ms", "budget_ms", "slots"}
            and type(row["position"]) is int and row["position"] == n and row["id"] == case["id"]
            and type(row["generation"]) is int and row["generation"] == (1 if n <= INJECT else generation)
            and row["state"] == ("retrieval" if fault else "ok")
            and _positive(row["budget_ms"], 25000) and _positive(row["ms"], row["budget_ms"])
            and row["ms"] < row["budget_ms"] and type(row["slots"]) is list
            and len(row["slots"]) == len(case["items"])
            and all(_slot_ok(s, i, fault) for i, s in enumerate(row["slots"], 1)))


def evaluate(rows, meta):
    """只用原始分项复算。任何缺失、越界或错序都不能通过。"""
    _require(type(rows) is list and len(rows) <= TOTAL and type(meta) is dict)
    group = schedule()
    valid = _meta_ok(meta)
    runtime = meta.get("runtime")
    generation = runtime.get("generation") if type(runtime) is dict else None
    good, errors, times = [], [], []
    for n, row in enumerate(rows, 1):
        if not _row_ok(row, n, group[n-1], generation):
            errors.append(n)
        elif n != INJECT:
            good.append(n)
            times.append(row["ms"])
    stable = len(rows) >= INJECT - 1 and not errors and rows[0]["slots"] == rows[INJECT-2]["slots"]
    normal = sum(i < INJECT for i in good)
    dual = sum(i < INJECT and len(group[i-1]["items"]) == 2 for i in good)
    after = sum(i > INJECT for i in good)
    injected = int(len(rows) >= INJECT and INJECT not in errors)
    times.sort()

    def percentile(fraction):
        return times[math.ceil(len(times) * fraction) - 1] if times else None

    passed = (valid and stable and normal == INJECT - 1 and dual == 42 and injected == 1
              and after == TOTAL - INJECT and len(rows) == TOTAL)
    return dict(passed=passed, normal=normal, dual=dual, injected=injected, after=after, stable=stable,
                errors=errors, unexecuted=list(range(len(rows)+1, TOTAL+1)), p50_ms=percentile(.5),
                p95_ms=percentile(.95), max_ms=percentile(1),
                filtered=sum(slot["filtered"] for i in good for slot in rows[i-1]["slots"]))


def drive(runtime, check, terminate, emit, *, clock=perf_counter):
    """只按顺序消费新位置。故障位置在等待重建之前落盘。"""
    details = dict(stop="unavailable", fault=None, recovery_ms=None)
    for n, case in enumerate(schedule(), 1):
        state = runtime.snapshot()
        if state["state"] != "ready" or (n <= INJECT and state["generation"] != 1):
            return details
        if n == INJECT:
            start = clock()
            terminate()
            details["fault"] = "owned_exit"
        row = dict(position=n, generation=state["generation"], **check(case))
        emit(row)
        if not _row_ok(row, n, case, state["generation"]):
            return details
        if n == INJECT:
            ready = runtime.wait_ready(max(0., 120 - (clock() - start)))
            details["recovery_ms"] = round((clock() - start) * 1000, 3)
            if not ready or runtime.snapshot()["generation"] not in (2, 3) or details["recovery_ms"] > 120000:
                return details
    return {**details, "stop": "complete"}


def _local(path):
    _require(path.absolute() == path.resolve() and not path.is_symlink())
    if path.is_file():
        _require(path.stat().st_nlink == 1)
    return path


def _hash(data):
    return sha256(data).hexdigest()


def _json(obj):
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True, allow_nan=False,
                       separators=(",", ":")) + "\n").encode("utf8")


def _load(raw):
    obj = json.loads(raw)
    _require(_json(obj) == raw)
    return obj


def protocol():
    ids = [c["id"] for c in schedule()]
    files = {name: _hash(_local(BASE / name).read_bytes().replace(b"\r\n", b"\n")) for name in FILES}
    return dict(files=files, positions=ids, inject=INJECT, allowed_calls=0, max_rebuilds=2,
                max_recovery_ms=120000, snapshot=SNAPSHOT)


def freeze():
    _local(ROOT).mkdir(parents=True, exist_ok=True)
    path = _local(ROOT / "protocol.json")
    _require(not path.exists())
    with path.open("xb") as f:
        f.write(_json(protocol()))


def _check():
    raw = _local(ROOT / "protocol.json").read_bytes()
    _require(_json(protocol()) == raw)
    return _hash(raw)


@contextmanager
def reserve():
    _check()
    lock = _local(ROOT / ".active")
    try:
        lock.open("xb").close()
    except FileExistsError:
        raise ValueError("active_trial") from None
    try:
        runs = [_local(ROOT / f"run-{i}") for i in (1, 2)]
        _require(not runs[1].exists())
        folder = runs[int(runs[0].exists())]
        folder.mkdir()
        yield folder
    finally:
        lock.unlink()


def append(sink, row):
    sink.write(_json(row))
    sink.flush()


def finalize(folder, meta):
    _require(folder in (ROOT/"run-1", ROOT/"run-2"))
    raw = _local(folder / "rows.jsonl").read_bytes()
    with _local(folder / "manifest.json").open("xb") as f:
        f.write(_json(dict(meta=meta, rows=_hash(raw), protocol=_check())))


def seal(folder):
    _require(folder in (ROOT/"run-1", ROOT/"run-2"))
    files = sorted(_local(folder).iterdir())
    _require([p.name for p in files] == ["manifest.json", "rows.jsonl"])
    return _hash(_json({f.name: _hash(_local(f).read_bytes()) for f in files}))


def replay(folder, expected):
    _require(_signature(expected) and seal(folder) == expected)
    data = _load(_local(folder / "manifest.json").read_bytes())
    raw = _local(folder / "rows.jsonl").read_bytes()
    _require(type(data) is dict and data.keys() == {"meta", "rows", "protocol"}
             and data["protocol"] == _check() and data["rows"] == _hash(raw))
    return evaluate([_load(line) for line in raw.splitlines(keepends=True)], data["meta"])
