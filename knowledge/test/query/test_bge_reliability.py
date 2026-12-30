"""TEST-567 / SC-567 · 先锁输入和分母，模拟模型退出、恢复、故障与账本异常。"""
from copy import deepcopy
from hashlib import sha256
import json
import math

import pytest

from knowledge.evaluation import bge_reliability as bench, inference_cases as catalog
from knowledge.tools.bge_process import Unavailable
from knowledge.tools.bge_runtime import Runtime
from knowledge.test.query.test_bge_recovery import Worker


def samples():
    data = json.loads(catalog.SOURCE.with_name("live_manual_v6.json").read_bytes())
    return [{k: c[k] for k in ("id", "items", "question")} for c in data[:18]]


def result(case, fail=False):
    slots = [dict(slot=i, status="error" if fail else "ok", candidates=0 if fail else 4,
                  fused=0 if fail else 4, ranked=0 if fail else 3, owned=0 if fail else 3,
                  filtered=0, visible=0 if fail else 8, signature="" if fail else sha256(name.encode()).hexdigest())
             for i, name in enumerate(case["items"], 1)]
    return dict(id=case["id"], state="retrieval" if fail else "ok", ms=12.5, budget_ms=24999.8,
                slots=slots)


@pytest.fixture
def ledger():
    inputs = samples()
    rows = [dict(position=i, generation=1 if i <= 128 else 2,
                 **result(inputs[(i-1) % 18], i == 128)) for i in range(1,135)]
    snapshot = dict(corpus=catalog.CORPUS, ownership=catalog.OWNERS, original=616)
    meta = dict(before=snapshot, after=snapshot.copy(), calls=0, model=None, startup_ms=1200.,
                recovery_ms=8000., closed=True, fault="owned_exit", stop="complete",
                runtime=dict(state="ready", generation=2, rebuilds=1, failures=1))
    return rows, meta


def passes(ledger):
    try:
        return bench.evaluate(*ledger)["passed"]
    except ValueError:
        return False


def test_fixed_inputs_without_answers():
    group = bench.schedule()
    assert group == [samples()[i % 18] for i in range(134)]
    assert group[0] == group[126] and group[127]["id"] == "U02"
    assert sum(len(c["items"]) == 2 for c in group[:127]) == 42
    assert sum(len(c["items"]) == 2 for c in group[128:]) == 3
    assert not any("gold" in c or "expected" in c for c in group)


def test_one_expected_failure_does_not_enter_success_denominator(ledger):
    clone = deepcopy(ledger)
    result = bench.evaluate(*ledger)
    assert result["passed"] and result["normal"] == 127 and result["dual"] == 42
    assert result["after"] == 6 and result["injected"] == 1 and result["unexecuted"] == []
    assert result["p50_ms"] == result["p95_ms"] == 12.5
    assert clone == ledger


@pytest.mark.parametrize("count", [0, 1, 18, 119, 120, 126, 127, 128, 129, 133])
def test_omissions_always_reported(ledger, count):
    rows, meta = ledger
    meta["stop"] = "unavailable"
    result = bench.evaluate(rows[:count], meta)
    assert not result["passed"]
    assert result["unexecuted"] == list(range(count+1,135))


@pytest.mark.parametrize("change", [
    "zero_ms", "bool_ms", "nan_ms", "late", "extended", "early_failure", "wrong_id", "order", "extra",
    "duplicate", "generation", "stale", "hidden_client", "paid", "bool_calls", "closed", "before", "after",
    "count", "stop", "fault", "no_fault", "empty_fault", "extra_fault", "fault_after_ok", "lost_recovery",
    "slow", "no_time", "stopped", "no_failure", "many", "runtime", "unknown", "payload", "stable", "twice",
    "no_signature", "signature_shape", "malformed", "candidate_count", "empty", "missing", "unowned", "extra_slot",
    "wrong_slot", "fused", "rank", "bool_count", "duplicate_slot", "partial", "skipped_post", "bad_status",
])
def test_invalid_ledger_never_passes(ledger, change):
    rows, m = ledger
    r, fault = rows[3], rows[127]
    s = r["slots"][1]
    if change == "zero_ms": r["ms"] = 0
    if change == "bool_ms": r["ms"] = True
    if change == "nan_ms": r["ms"] = math.nan
    if change == "late": r["ms"] = r["budget_ms"]
    if change == "extended": r["budget_ms"] = 26000
    if change == "early_failure": r["state"] = "retrieval"
    if change == "wrong_id": r["id"] = "U05"
    if change == "order": rows.reverse()
    if change == "extra": rows.append(rows[-1])
    if change == "duplicate": rows[10] = r
    if change == "generation": r["generation"] = True
    if change == "stale": rows[-1]["generation"] = 1
    if change == "hidden_client": m["model"] = "offline"
    if change == "paid": m["calls"] = 1
    if change == "bool_calls": m["calls"] = False
    if change == "closed": m["closed"] = 1
    if change == "before": m["before"]["corpus"] = "0"*64
    if change == "after": m["after"]["ownership"] = "0"*64
    if change == "count": m["before"]["original"] = m["after"]["original"] = 615
    if change == "stop": m["stop"] = "unavailable"
    if change == "fault": m["fault"] = "reboot"
    if change == "no_fault": fault.update(result(samples()[1]))
    if change == "empty_fault": fault["slots"][0]["status"] = "empty"
    if change == "extra_fault": fault["slots"][0]["candidates"] = 1
    if change == "fault_after_ok": fault["state"] = "ok"
    if change == "lost_recovery": m["recovery_ms"] = 0
    if change == "slow": m["recovery_ms"] = 120000.01
    if change == "no_time": m["startup_ms"] = None
    if change == "stopped": m["runtime"]["state"] = "stopped"
    if change == "no_failure": m["runtime"]["failures"] = 0
    if change == "many": m["runtime"].update(generation=4, rebuilds=3, failures=3)
    if change == "runtime": m["runtime"]["rebuilds"] = True
    if change == "unknown": m["other"] = True
    if change == "payload": r["input"] = "unsafe"
    if change == "stable": rows[126]["slots"][0]["signature"] = "1"*64
    if change == "twice": rows[130].update(result(samples()[4], True))
    if change == "no_signature": s["signature"] = ""
    if change == "signature_shape": s["signature"] = "x"*64
    if change == "malformed": r["position"] = 4.0
    if change == "candidate_count": s["candidates"] = 17
    if change == "empty": s["visible"] = 0
    if change == "missing": r["slots"].pop()
    if change == "unowned": s["owned"] = 2
    if change == "extra_slot": r["slots"].append(s)
    if change == "wrong_slot": r["slots"].reverse()
    if change == "fused": s["fused"] = 2
    if change == "rank": s["ranked"] = 5
    if change == "bool_count": s["visible"] = True
    if change == "duplicate_slot": s["slot"] = 1
    if change == "partial": s["status"] = "error"
    if change == "skipped_post": rows[128]["slots"] = []
    if change == "bad_status": r["state"] = "unknown"
    assert not passes(ledger)


def test_two_rebuilds_at_time_limit_allowed(ledger):
    rows, meta = ledger
    meta.update(recovery_ms=120000., runtime=dict(state="ready", generation=3, rebuilds=2, failures=2))
    for r in rows[128:]:
        r["generation"] = 3
    assert passes(ledger)


@pytest.mark.parametrize("stop", [1, 127, 128, 129, 134, None])
def test_execution_does_not_retry_or_consume_extra_positions(stop):
    first, second = Worker(), Worker()
    runtime = Runtime(iter([first, second]).__next__)
    runtime.start()
    seen, rows, injected = [], [], []
    def terminate():
        assert len(rows) == 127
        injected.append(True)
        first.operation = "fail"
    def check(case):
        seen.append(case["id"])
        try:
            runtime.call("embed", ["x"])
        except Unavailable:
            return result(case, stop != 128)
        return result(case, len(seen) == stop)
    details = bench.drive(runtime, check, terminate, rows.append)
    assert details["stop"] == ("complete" if stop is None else "unavailable")
    assert seen == [c["id"] for c in bench.schedule()[:stop]]
    assert len(rows) == len(seen) == len(first.calls)+len(second.calls)
    assert len(injected) == int(len(seen)>=128)
    runtime.close()


def test_directory_rejects_overlap_and_accidental_third_round(tmp_path, monkeypatch):
    monkeypatch.setattr(bench, "ROOT", tmp_path / "trial")
    bench.freeze()
    with pytest.raises(ValueError):
        bench.freeze()
    with bench.reserve() as first:
        assert first.name == "run-1"
        with pytest.raises(ValueError):
            with bench.reserve():
                pytest.fail("overlap")
    with bench.reserve() as second:
        assert second.name == "run-2" and first.is_dir()
    with pytest.raises(ValueError):
        with bench.reserve():
            pytest.fail("third")


@pytest.mark.parametrize("alter", ["wrong", "fields", "duplicate"])
def test_frozen_protocol_required_before_dispatch(tmp_path, monkeypatch, alter):
    monkeypatch.setattr(bench, "ROOT", tmp_path / "trial")
    bench.freeze()
    path = bench.ROOT / "protocol.json"
    raw = path.read_bytes()
    if alter == "wrong":
        raw = b"{}"
    if alter == "fields":
        raw = raw.replace(b"{", b'{"other":0,', 1)
    if alter == "duplicate":
        raw = raw.replace(b"{", b'{"files":null,', 1)
    path.write_bytes(raw)
    with pytest.raises(ValueError):
        with bench.reserve():
            pytest.fail("protocol mismatch")


@pytest.mark.parametrize("alter", ["row", "meta", "duplicate", "truncated", "protocol", "extra", "row_digest"])
def test_sealed_replay_rejects_edits(tmp_path, monkeypatch, ledger, alter):
    monkeypatch.setattr(bench, "ROOT", tmp_path / "trial")
    bench.freeze()
    rows, meta = ledger
    with bench.reserve() as folder:
        with (folder/"rows.jsonl").open("xb") as sink:
            for r in rows:
                bench.append(sink, r)
        bench.finalize(folder, meta)
    seal = bench.seal(folder)
    assert bench.replay(folder, seal)["passed"]
    path = folder/"rows.jsonl"
    if alter == "row":
        path.write_bytes(path.read_bytes().replace(b"12.5", b"10.5", 1))
    if alter == "meta":
        (folder/"manifest.json").write_bytes(b"{}")
    if alter == "duplicate":
        path.write_bytes(path.read_bytes().replace(b"{", b'{"position":1,', 1))
    if alter == "truncated":
        path.write_bytes(path.read_bytes()[:-1])
    if alter == "protocol":
        (bench.ROOT/"protocol.json").write_bytes(b"{}")
    if alter == "extra":
        (folder/"extra").write_bytes(b"")
    if alter == "row_digest":
        path.write_bytes(path.read_bytes().replace(b"12.5", b"10.5", 1))
        seal = bench.seal(folder)
    with pytest.raises(ValueError):
        bench.replay(folder, seal)


@pytest.mark.parametrize("policy", ["disabled", "paid", "before", "after", "cold", "normal", "rebuild", "interrupt"])
def test_read_only_runner_and_cleanup(monkeypatch, tmp_path, policy, isolated):
    """TEST-567 / SC-567 · 运行模拟全批并复算失败与关闭。"""
    from types import SimpleNamespace
    from knowledge.api import live_manual, isolated_manual
    from knowledge.test import live_phase18_probe as probe

    monkeypatch.setattr(bench, "ROOT", tmp_path / "trial")
    bench.freeze()
    snapshots, run_log, checks = [], [], []
    workers = [Worker(startup="fail" if policy == "cold" else "ok"),
               Worker(startup="fail" if policy == "rebuild" else "ok"), Worker(startup="fail")]
    created = []
    def build(_):
        obj = workers[len(created)]
        created.append(obj)
        return obj
    def snapshot(_):
        snapshots.append(True)
        if policy == "before" or (policy == "after" and len(snapshots) > 1):
            raise ValueError("unsafe diagnostic")
        return ({("x", "1"): "body"}, {("x", "1"): "body"})
    def connect(path, *, retrieval_only=False):
        assert retrieval_only is True
        run_log.append("vm")
        return SimpleNamespace(catalog=catalog.catalog(), hyde_client=None, kg_client=None,
                               client=object() if policy == "paid" else None)
    def terminate(worker):
        assert worker is workers[0] and len(checks) == 127
        workers[0].operation = "fail"
        run_log.append("owned")
    def measure(service, case, docs, *, originals):
        from knowledge.tools.bge_runtime import current
        assert originals == docs
        checks.append(case["id"])
        if policy == "interrupt":
            raise RuntimeError("unsafe diagnostic")
        try:
            current().call("embed", ["sample"])
        except Unavailable:
            return result(case, True)
        return result(case)
    import dotenv
    monkeypatch.setattr(dotenv, "dotenv_values", lambda *a, **kw:dict(
        BGE_M3_PATH=str(tmp_path), BGE_RERANKER_LARGE=str(tmp_path)))
    monkeypatch.setattr(probe, "_snapshot", snapshot)
    monkeypatch.setattr(probe, "LocalProcess", build)
    monkeypatch.setattr(probe, "_terminate", terminate)
    monkeypatch.setattr(probe, "measure", measure)
    monkeypatch.setattr(live_manual, "connect", connect)
    monkeypatch.setattr(live_manual, "deepseek", lambda: pytest.fail("unexpected language model"))
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    if policy == "disabled":
        for a,b in [(False,True),(True,False),(True,1),(None,True)]:
            with pytest.raises(ValueError):
                probe.run("config", read_only_vm=a, inject_owned_exit=b)
        assert not created and not snapshots
        return
    evidence = probe.run("config", read_only_vm=True, inject_owned_exit=True)
    assert evidence["passed"] == (policy == "normal")
    assert all(w.closed.is_set() for w in created)
    assert len(checks) == {"normal":134, "after":134, "rebuild":128, "interrupt":1}.get(policy,0)
    assert run_log.count("owned") == int(len(checks) >= 128)
    if policy in ("cold", "before"):
        assert not run_log
    folder = bench.ROOT / "run-1"
    assert evidence == bench.replay(folder, bench.seal(folder))
    assert "unsafe" not in (folder / "manifest.json").read_text("utf8")
