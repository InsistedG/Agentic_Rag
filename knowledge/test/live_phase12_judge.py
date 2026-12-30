"""Phase 12 裁判入口。只读固定批次，模型无重试、无重定向。"""
import argparse
from contextlib import contextmanager
from hashlib import sha256
import json
import logging
import os
from pathlib import Path

import httpx

from knowledge.evaluation import constraint_judge as scoring
from knowledge.evaluation.constraint_metrics import batch_hash, evaluate
from knowledge.test import live_phase12_probe as probe
from knowledge.evaluation.live_semantic import Judge
from knowledge.test import live_phase10_probe as old
from knowledge.test.live_phase11_judge import invoke
from knowledge.test.live_phase11_probe import now, save

FROZEN = "b266b863f518ee034f43c6562ac96f9b1cd0cc0e350500360143cf02b23df4ce"
CONTROL = "005638e288521a0af8b72258de75dfce95aeafed1321c80a0f6acea5512cb090"


# 只登记本次中止的 26 行供离线核对。完整性门槛仍为 120，所以不能派发裁判。
REPLICA = "e603b0106ea8a3a4ce2c8e847a1691e1c5e5b9396eafd9938eb8fbcae5ed732e"


def frozen(directory, *, replica=False):
    meta = json.loads((directory/"manifest.json").read_bytes())
    raw = (directory/"rows.jsonl").read_bytes().replace(b"\r\n",b"\n")
    b = probe.bench
    if (meta.get("complete") is not True or meta.get("sha256") != sha256(raw).hexdigest()
            or meta.get("sha256") != (REPLICA if replica else FROZEN) or meta.get("model") != "deepseek-flash"
            or meta.get("stage") != ("replica" if replica else "holdout") or meta.get("positions") != 120
            or meta.get("cases") != b.FINGERPRINT or meta.get("corpus") != b.CORPUS
            or meta.get("ownership") != b.OWNERS):
        raise ValueError("invalid_manifest")
    rows = [json.loads(line) for line in raw.splitlines()]
    expected = [(case["id"],m,n) for case,m,n in probe.schedule(False)]
    if (batch_hash(rows) != meta["sha256"] or [(r["id"],r["method"],r["repeat"]) for r in rows] != expected
            or any(type(r["repeat"]) is not int for r in rows)):
        raise ValueError("pair_mismatch")
    if replica:
        previous = sum(r["calls"] for r in frozen(scoring.ROOT/"holdout"))
        if (meta["sha256"] == FROZEN or meta.get("expected") != 120 or meta.get("stop") is not None
                or meta.get("limit") != 1440-previous or meta.get("previous_calls") != previous
                or any(type(r.get("calls")) is not int or not 0 <= r["calls"] <= 12
                       or type(r.get("source_errors")) is not int or r["source_errors"] for r in rows)
                or sum(r["calls"] for r in rows) > 1440-previous):
            raise ValueError("invalid_replica")
    return rows


def controls():
    raw = (scoring.ROOT/"calibration/controls.json").read_bytes().replace(b"\r\n",b"\n")
    if sha256(raw).hexdigest() != CONTROL:
        raise ValueError("invalid_controls")
    return json.loads(raw)


class GuardedJudge(Judge):
    def ask(self, text):
        if len(self.receipts) >= 2 and all(
                scoring.base.billing([item])["usd"] is None for item in self.receipts[-2:]):
            raise ValueError("missing_receipts")
        return super().ask(text)


@contextmanager
def client(limit):
    with httpx.Client(trust_env=False, follow_redirects=False, timeout=22) as http:
        yield GuardedJudge(lambda text: invoke(http, text), limit=limit)


def run_controls(config, output):
    probe.destination(output,"calibration")
    rows = old.frozen_rows(scoring.ROOT.parent/"phase10/holdout")
    cases = scoring.base.load_cases()
    docs = old.corpus(config, cases)
    output.mkdir(parents=True, exist_ok=False)
    start = now()
    with client(18) as judge:
        result = scoring.calibrate(judge, rows, docs)
    save(output/"controls.json", dict(result, start=start, end=now(), model="deepseek-flash",
                                     corpus=scoring.base.CORPUS, ownership=scoring.base.OWNERS))
    if docs != old.corpus(config, cases):
        raise ValueError("control_corpus_changed")
    print("control_complete", result["controls"]["correct"], result["billing"]["calls"])


def run_judge(config, output, *, replica=False):
    probe.destination(output,"replica_judge" if replica else "judge")
    rows = frozen(scoring.ROOT/("replica" if replica else "holdout"),replica=replica)
    verified = controls()
    docs = probe.read(config,False)
    output.mkdir(parents=True, exist_ok=False)
    start = now()
    with client(48) as judge:
        result = scoring.assess(judge, rows, docs, scoring.load_cases())
    result.update(batch=REPLICA if replica else FROZEN, start=start, end=now(), model="deepseek-flash")
    save(output/"semantic.json",result)
    if docs != probe.read(config,False):
        raise ValueError("corpus_changed")
    summary = evaluate(rows,verified,result)
    save(output/"summary.json",summary)
    print("judge_complete",result["billing"]["calls"],summary["blockers"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--run-paid-live", action="store_true", required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--controls", action="store_true")
    mode.add_argument("--holdout", action="store_true")
    mode.add_argument("--replica", action="store_true")
    args = parser.parse_args()
    logging.disable(logging.CRITICAL)
    os.environ.update(PYTHON_DOTENV_DISABLED="1", HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
                      RAGAS_DO_NOT_TRACK="true", DO_NOT_TRACK="1", LANGCHAIN_TRACING="false",
                      LANGCHAIN_TRACING_V2="false", LANGSMITH_TRACING="false")
    for key in list(os.environ):
        if key.lower().endswith("_proxy"):
            os.environ.pop(key)
    try:
        if args.controls:
            run_controls(args.config,args.output)
        else:
            run_judge(args.config,args.output,replica=args.replica)
    except Exception as exc:
        raise SystemExit(type(exc).__name__) from None
