"""只读实机对照。输出目录单次创建，未给授权标记不会调用付费接口。"""
import argparse
import asyncio
from datetime import datetime, timezone
from hashlib import sha256
import json
import logging
import os
from pathlib import Path

from knowledge.evaluation import decision_benchmark as bench
from knowledge.evaluation import live_benchmark as old
from knowledge.test import live_phase10_probe as previous


class Coverage:
    """只记录各阶段的计数和必要依据存在性。未发生的阶段不补零。"""
    def __init__(self, case):
        self.rows = []
        self.size = len(case["items"])
        self.gold = case["gold"]
        self.phrase = case["phrase"]

    def __call__(self, stage, slot, values):
        if stage == "ranked":
            self.rows.append(dict(slot=slot, iteration=len(self.rows)//self.size))
        row = next(r for r in reversed(self.rows) if r["slot"] == slot)
        matches = bool(self.gold) and any(cid == self.gold[slot-1]
                                          and (text is None or self.phrase in "".join(text.split()))
                                          for cid, text in values)
        row[stage] = [len(values), matches]


def schedule(development):
    cases = ([c for c in old.load_cases() if c["id"] in bench.DEVELOPMENT]
             if development else bench.load_cases())
    if development:
        manual = next(c for c in cases if c["id"] == "H07")
        for i in (1, 2, 3):
            yield manual, "manual", i
    for repeat in ((1,) if development else (1, 2)):
        for i, c in enumerate(cases):
            for method in (bench.METHODS if (i + repeat) % 2 else bench.METHODS[::-1]):
                yield c, method, repeat


def measure(service, case, method, repeat, docs, meter):
    from types import SimpleNamespace
    from functools import partial
    diag = Coverage(case)
    if method != "manual":
        invoke = partial(service.agent_query, optimized=method == "candidate", observer=diag)
        service = SimpleNamespace(agent_query=invoke)
    start = now()
    row = previous.measure(service, case, method, docs, meter)
    return dict(row, repeat=repeat, trace=diag.rows, start=start, end=now())


def now():
    return datetime.now(timezone.utc).isoformat()


def read_new(config):
    cases = bench.load_cases()
    names = {n for c in cases for n in c["items"]}
    rows, owned = previous.read_corpus(config, names)
    return bench.snapshot(rows, owned, cases)


def save(path, payload):
    with path.open("x", encoding="utf8", newline="\n") as target:
        json.dump(payload, target, allow_nan=False, indent=2)
        target.write("\n")


def run(args):
    from knowledge.api.live_manual import connect
    dev = args.development
    dataset = old if dev else bench
    stage = "diagnostic" if dev else "holdout"
    def read():
        return previous.corpus(args.config, old.load_cases()) if dev else read_new(args.config)
    docs = read()
    plan = list(schedule(dev))
    args.output.mkdir(parents=True, exist_ok=False)
    service = connect(args.config)
    if old.digest(list(service.catalog)) != "4f1ffa92d19d984192b3ebba0b4b2c86c88663e6d472fda98e6a151d909268d1":
        raise ValueError("catalog_changed")
    meter = previous.Meter()
    meter.attach(service)
    meta = dict(stage=stage, model="deepseek-flash", start=now(), cases=dataset.FINGERPRINT,
                corpus=dataset.CORPUS, ownership=dataset.OWNERS)
    path = args.output/"rows.jsonl"
    with path.open("x",encoding="utf8", newline="\n") as target:
        for c, method, repeat in plan:
            row = measure(service, c, method, repeat, docs, meter)
            target.write(json.dumps(row, allow_nan=False)+"\n")
            target.flush()
            print(repeat, c["id"], method, row["action"] if dev else "recorded", row["calls"], flush=True)
            if row["source_errors"] or len(meter.records) > (126 if dev else 960):
                raise ValueError("invalid_evidence_or_budget")
    if docs != read():
        raise ValueError("changed")
    meta.update(end=now(), complete=True, positions=len(plan), sha256=sha256(path.read_bytes()).hexdigest())
    save(args.output/"manifest.json",meta)


def options():
    p = argparse.ArgumentParser(allow_abbrev=False)
    p.add_argument("--config", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--run-paid-live", action="store_true", required=True)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--development", action="store_true")
    mode.add_argument("--holdout", action="store_true")
    return p.parse_args()


if __name__ == "__main__":
    args = options()
    logging.disable(logging.CRITICAL)
    os.environ.update(PYTHON_DOTENV_DISABLED="1", HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
                      RAGAS_DO_NOT_TRACK="true", DO_NOT_TRACK="1", LANGCHAIN_TRACING="false",
                      LANGCHAIN_TRACING_V2="false", LANGSMITH_TRACING="false")
    for k in list(os.environ):
        if k.lower().endswith("_proxy"):
            os.environ.pop(k)
    try:
        run(args)
    except Exception as exc:
        raise SystemExit(type(exc).__name__) from None
