"""只读取证检查。复用 Agent 图的工具、重排、原片核验与窗口，不构造问答客户端。"""
from hashlib import sha256
import json
import os
import re
from time import perf_counter

if __name__ == "__main__":
    import logging
    logging.disable(logging.CRITICAL)
    for key in list(os.environ):
        if key.lower().endswith("_proxy") or key in ("OPENAI_API_KEY", "DEEPSEEK_API_KEY"):
            os.environ.pop(key)
    os.environ.update(PYTHON_DOTENV_DISABLED="1", HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
                      DO_NOT_TRACK="1", RAGAS_DO_NOT_TRACK="true", LANGCHAIN_TRACING="false",
                      LANGCHAIN_TRACING_V2="false", LANGSMITH_TRACING="false")

from knowledge.processor.query_process.agent.graph import AgentGraph, _load
from knowledge.processor.query_process.agent.planning import Plan, Step
from knowledge.processor.query_process.retrieval.contracts import EvidencePool
from knowledge.services.live_agent import LiveRun, prepare
from knowledge.test.live_phase13_retrieval import _Inspect
from knowledge.tools.bge_process import LocalProcess


def read_only(service):
    return all(getattr(service, key, False) is None for key in ("client", "kg_client", "hyde_client"))


def _slot(number):
    return dict(slot=number, status="none", candidates=0, fused=0, ranked=0, owned=0, filtered=0,
                visible=0, signature="")


def _inspect(service, case, docs, originals, out):
    if (not read_only(service) or type(case) is not dict or case.keys() != {"id", "items", "question"}
            or type(case["id"]) is not str or not re.fullmatch("U[0-9]{2}", case["id"])):
        return
    out.update(id=case["id"], state="selection")
    intent = prepare(service, case["items"], case["question"], lambda _: None)
    if isinstance(intent, dict):
        return
    run = LiveRun(service, None)
    out.update(state="retrieval", budget_ms=round((run.request.deadline - run.authority.clock()) * 1000, 3))
    slots = out["slots"] = [_slot(i) for i in range(1, len(intent.goals) + 1)]
    run.check()
    graph = AgentGraph(run)
    graph.question = case["question"]
    goals = {g.key: g for g in intent.goals}
    steps = {k: Step(key=k, goal=k, tool="embedding") for k in goals}
    plan = Plan(version=1, steps=tuple(steps.values()))
    rows = []
    for slot, goal in zip(slots, intent.goals, strict=True):
        row = run.perform(steps[goal.key], goal)
        rows.append(row)
        slot.update(status=row.attempt.status, candidates=len(row.candidates))
        if row.attempt.status != "ok" or not row.candidates:
            return
    out["state"] = "ranking"
    ranked = graph.rank(rows, steps, goals)
    pool = _load(EvidencePool, ranked["pool"])
    for slot, key in zip(slots, goals, strict=True):
        table = ranked["rankings"][key]
        slot["fused"] = len(table["fused"])
        if table["reason"] or not table["selected"]:
            return
        slot["ranked"] = len(table["selected"])
        if len(set(table["selected"])) != slot["ranked"] or not (
                0 < slot["ranked"] <= slot["fused"] <= slot["candidates"]):
            return
    out["state"] = "ownership"
    inspection = _Inspect(graph, service.confirm)
    inspection(intent, plan, pool, ranked["rankings"], run.request, attempts=[r.attempt for r in rows])
    sources = []
    for slot, row, goal in zip(slots, rows, intent.goals, strict=True):
        if any(c.item_name != goal.item or originals.get((goal.item, c.chunk_id)) != c.content
               for c in row.candidates):
            return
        selected = [pool.evidence[k] for k in ranked["rankings"][goal.key]["selected"]]
        owned = []
        for doc in selected:
            key = (goal.item, doc.chunk_id)
            if (key in docs) != (key in inspection.docs):
                return
            if key in docs:
                if docs[key] != doc.content:
                    return
                owned.append(doc)
        slot["owned"] = len(owned)
        slot["filtered"] = len(selected) - len(owned)
        if not owned:
            return
        sources.append([d.chunk_id for d in owned])
    out["state"] = "visible"
    signatures = []
    for slot, goal, keys in zip(slots, intent.goals, sources, strict=True):
        window = []
        for record, origin in inspection.base:
            if record["slot"] == slot["slot"]:
                cid = origin["chunk_id"]
                if (origin["item"] != goal.item or cid not in keys or not record["text"]
                        or record["text"] != origin["text"] or record["text"] not in docs[goal.item, cid]):
                    return
                window.append((cid, record["text"]))
        slot["visible"] = len(window)
        if not window:
            return
        raw = json.dumps([keys, window], ensure_ascii=False, separators=(",", ":"))
        signatures.append(sha256(raw.encode()).hexdigest())
    run.check()
    for slot, digest in zip(slots, signatures, strict=True):
        slot["signature"] = digest
    out["state"] = "ok"


def measure(service, case, docs, *, originals=None):
    start = perf_counter()
    out = dict(id="", state="blocked", slots=[], budget_ms=0)
    try:
        _inspect(service, case, docs, docs if originals is None else originals, out)
    except TimeoutError:
        out["state"] = "timeout"
    except Exception:
        pass  # 只保留失败环节，不记录异常、片号、商品、问题和手册正文。
    out["ms"] = round((perf_counter() - start) * 1000, 3)
    if out["state"] == "ok" and out["ms"] >= out["budget_ms"]:
        out["state"] = "timeout"
    return out


def _snapshot(config):
    from knowledge.evaluation import inference_cases as catalog
    from knowledge.test.live_phase10_probe import read_corpus

    rows, owned = read_corpus(config, catalog.catalog())
    docs = catalog.snapshot(rows, owned, [])
    originals = {(r["item_name"], str(r["chunk_id"])): r["content"] for r in rows}
    if len(docs) != 616 or len(originals) != 660:
        raise ValueError("unexpected_snapshot")
    return docs, originals


def _terminate(worker):
    # 没有 PID 参数。只能对本轮工厂创建并预热的首个工作进程注入一次退出。
    with worker._state:
        child = worker._proc
        if not worker._ready or worker._closed or child is None or child.poll() is not None:
            raise RuntimeError("no_owned_process")
        child.kill()
        child.wait(timeout=3)


def run(config, *, read_only_vm, inject_owned_exit):
    from knowledge.api import live_manual, isolated_manual
    from knowledge.evaluation import bge_reliability as bench, inference_cases as catalog

    if (read_only_vm is not True or inject_owned_exit is not True or os.environ.get("DEEPSEEK_API_KEY")
            or os.environ.get("OPENAI_API_KEY") or os.environ.get("PYTHON_DOTENV_DISABLED") != "1"):
        raise ValueError("unsafe_probe")

    with bench.reserve() as folder:
        meta = dict(before=None, after=None, calls=0, model=None, startup_ms=None, recovery_ms=None,
                    closed=False, fault=None, stop="before", runtime=None)
        workers = []

        def create(settings):
            worker = LocalProcess(settings)
            workers.append(worker)
            return worker

        with (folder / "rows.jsonl").open("xb") as sink:
            def emit(row):
                bench.append(sink, row)
                print(row["position"], row["id"], row["state"], row["ms"], flush=True)

            try:
                docs, originals = _snapshot(config)
                meta.update(before=bench.SNAPSHOT, stop="startup")
                start = perf_counter()
                with isolated_manual.session(config, factory=create) as runtime:
                    meta.update(startup_ms=round((perf_counter()-start)*1000, 3), stop="connection")
                    service = live_manual.connect(config, retrieval_only=True)
                    if not read_only(service) or list(service.catalog) != catalog.catalog():
                        raise ValueError("unexpected_service")
                    meta["stop"] = "unavailable"
                    meta.update(bench.drive(
                        runtime, lambda case: measure(service, case, docs, originals=originals),
                        lambda: _terminate(workers[0]), emit,
                    ))
                    meta["runtime"] = runtime.snapshot()
                meta["closed"] = runtime.snapshot()["state"] == "closed"
            except Exception:
                if meta["stop"] == "complete":
                    meta["stop"] = "cleanup"
            finally:
                if meta["before"] is not None:
                    try:
                        if _snapshot(config) == (docs, originals):
                            meta["after"] = bench.SNAPSHOT
                    except Exception:
                        pass  # after 为空时复算不能通过。
        bench.finalize(folder, meta)
        stamp = bench.seal(folder)
        print("TRIAL_SEAL", stamp, flush=True)
        return bench.replay(folder, stamp)


def main():
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--read-only-vm", required=True, action="store_true")
    parser.add_argument("--inject-owned-exit", required=True, action="store_true")
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = run(**vars(args))
    except Exception as exc:
        raise SystemExit(type(exc).__name__) from None
    print("RECOVERY_CHECK", json.dumps(result, allow_nan=False), flush=True)
    if not result["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
