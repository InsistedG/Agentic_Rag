"""Phase 12 真实三组消融，沿用上一阶段的计费与独立手册入口。"""
import argparse
from functools import partial
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
from types import SimpleNamespace

from knowledge.evaluation import constraint_benchmark as bench
from knowledge.test import live_phase10_probe as legacy
from knowledge.test import live_phase11_probe as previous
from knowledge.test.live_phase11_probe import now, save


def schedule(development):
    if development:
        yield from bench.schedule(bench.development(), 1)
    else:
        yield from bench.schedule(bench.load_cases(), 2)


class Coverage(previous.Coverage):
    """相同的轨迹格式，每个商品用自己的关键片语。"""
    def __init__(self, case):
        super().__init__(dict(case, phrase=""))
        self.phrases = case["phrases"]

    def __call__(self, stage, slot, values):
        self.phrase = self.phrases[slot-1] if self.phrases else ""
        super().__call__(stage, slot, values)


def measure(service, case, method, repeat, docs, meter):
    if method not in bench.METHODS:
        raise ValueError("invalid_method")
    trace = Coverage(case)
    call = partial(service.agent_query, observer=trace, optimized=method=="candidate",
                   semantic=method=="semantic")
    start = now()
    row = legacy.measure(SimpleNamespace(agent_query=call), case, method, docs, meter, scorer=bench.score)
    return dict(row, repeat=repeat, trace=trace.rows, start=start, end=now())


def read(config, dev):
    if dev:
        return {**legacy.corpus(config, bench.base.load_cases()), **previous.read_new(config)}
    cases = bench.load_cases()
    names = {n for c in cases for n in c["items"]}
    rows, owned = legacy.read_corpus(config, names)
    return bench.snapshot(rows, owned, cases)


def replica_limit(output):
    from knowledge.evaluation import constraint_judge as scoring
    from knowledge.test import live_phase12_health as health
    from knowledge.test.live_phase12_judge import frozen
    root = scoring.ROOT
    try:
        if (output.exists() or output.is_symlink() or output.resolve() != root.resolve()/"replica"
                or not health.valid(json.loads(health.groups(root)[-1].read_bytes()))):
            raise ValueError("closed")
        rows = frozen(root/"holdout")
        if any(r["calls"] and (r["usd"] is not None or not r["failed"]) for r in rows):
            raise ValueError("ineligible")
        return 1440 - sum(r["calls"] for r in rows)
    except (OSError, IndexError, KeyError, ValueError, TypeError, OverflowError, AttributeError):
        raise ValueError("replica_closed") from None


def destination(output, name):
    from knowledge.evaluation.constraint_judge import ROOT
    if output.exists() or output.is_symlink() or output.resolve() != ROOT.resolve()/name:
        raise ValueError("invalid_destination")


def run(args):
    replica = getattr(args,"replica",False)
    if replica and args.development:
        raise ValueError("invalid_replica")
    limit = replica_limit(args.output) if replica else None
    if not replica:
        destination(args.output, "dev" if args.development else "holdout")
    from knowledge.api.live_manual import connect
    dev = args.development
    plan = list(schedule(dev))
    cases = bench.development() if dev else bench.load_cases()
    docs = read(args.config, dev)
    args.output.mkdir(parents=True, exist_ok=False)
    service = connect(args.config)
    if bench.base.digest(list(service.catalog)) != "4f1ffa92d19d984192b3ebba0b4b2c86c88663e6d472fda98e6a151d909268d1":
        raise ValueError("catalog_changed")
    meter = legacy.Meter()
    meter.attach(service)
    meta = dict(stage="diagnostic" if dev else "replica" if replica else "holdout", model="deepseek-flash", start=now(),
                cases=bench.base.digest(cases) if dev else bench.FINGERPRINT,
                corpus=[bench.base.CORPUS, bench.previous.CORPUS] if dev else bench.CORPUS,
                ownership=[bench.base.OWNERS, bench.previous.OWNERS] if dev else bench.OWNERS)
    path = args.output/"rows.jsonl"
    if replica:
        meta.update(limit=limit, previous_calls=1440-limit)
    failures = completed = 0
    stop = None
    with path.open("x",encoding="utf8",newline="\n") as target:
        for case, method, repeat in plan:
            if replica and len(meter.records)+12 > limit:
                stop = "insufficient_reserve"
                break
            row = measure(service, case, method, repeat, docs, meter)
            target.write(json.dumps(row, allow_nan=False)+"\n")
            target.flush()
            completed += 1
            print(repeat, case["id"], method, row["action"] if dev else "recorded", row["calls"], flush=True)
            if row["source_errors"] or row["calls"]>12 or len(meter.records)>12*len(plan):
                raise ValueError("invalid_evidence_or_budget")
            if row["calls"]:
                failures = failures+1 if row["usd"] is None else 0
                if failures >= 2:
                    stop = "missing_receipts"
                    break
    if read(args.config,dev) != docs:
        raise ValueError("corpus_changed")
    meta.update(end=now(), complete=stop is None, positions=completed, expected=len(plan), stop=stop,
                sha256=sha256(path.read_bytes()).hexdigest())
    save(args.output/"manifest.json", meta)
    print("batch_complete" if not stop else "batch_stopped",completed,len(meter.records))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--run-paid-live", action="store_true", required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--development", action="store_true")
    modes.add_argument("--holdout", action="store_true")
    modes.add_argument("--replica", action="store_true")
    args = parser.parse_args()
    logging.disable(logging.CRITICAL)
    os.environ.update(PYTHON_DOTENV_DISABLED="1", HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
                      RAGAS_DO_NOT_TRACK="true", DO_NOT_TRACK="1", LANGCHAIN_TRACING="false",
                      LANGCHAIN_TRACING_V2="false", LANGSMITH_TRACING="false")
    for key in list(os.environ):
        if key.lower().endswith("_proxy"):
            os.environ.pop(key)
    try:
        run(args)
    except Exception as exc:
        raise SystemExit(type(exc).__name__) from None
