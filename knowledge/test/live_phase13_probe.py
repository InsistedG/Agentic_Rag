"""显式真实评测。固定路径、单实例、只读资料，禁止自动重试。"""
import argparse
from functools import partial
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
from time import sleep
from types import SimpleNamespace

from knowledge.evaluation import inference_cases as cases
from knowledge.evaluation import inference_judge as scoring
from knowledge.evaluation import inference_run as guard
from knowledge.evaluation.inference_pins import PROTOCOL
from knowledge.evaluation.inference_run import LIMITS
from knowledge.evaluation.live_benchmark import billing
from knowledge.evaluation.live_semantic import Judge
from knowledge.test import live_phase10_probe as legacy
from knowledge.test.live_phase11_judge import invoke
from knowledge.test.live_phase11_probe import now, save
from knowledge.test.live_phase12_probe import Coverage


def _end(row, book, stamp):
    events = book.finish()
    cost = billing([e["usage"] for e in events if e["sent"]])
    if "calls" in row and row["calls"] != cost["calls"]:
        row["limit_ok"] = False
    return dict(row,events=events,start=stamp,end=now(),**cost)


def measure(service,book,case,method,repeat,docs):
    if method not in cases.METHODS:
        raise ValueError("invalid_strategy")
    trace = Coverage(case)
    call = partial(service.agent_query,observer=trace,semantic=method=="semantic",scoped=method=="scoped")
    stamp = now()
    book.begin(12)
    row = legacy.measure(SimpleNamespace(agent_query=call),case,method,docs,book,scorer=cases.score)
    return _end(dict(row,repeat=repeat,trace=trace.rows),book,stamp)


def decision(model,book,stage,job,docs):
    stamp = now()
    book.begin(1)
    if stage == "pairs":
        row = scoring.measure_review(model,job)
    else:
        judge = Judge(lambda text:invoke(model.root_client._client,text), limit=1)
        if stage == "controls":
            result = next(scoring.previous._ask(judge,[(job["context"],job["claim"])]))
            row = dict(id=job["id"], ok=result["verdict"] == job["expected"], **result)
        else:
            case,original = job
            row = {k:original[k] for k in ("id","method","repeat")}
            row.update(scoring.evaluate_claim(judge,case,docs,original))
        row.update(failed=row["verdict"] is None)
    return _end(row,book,stamp)


def _new(stage):
    if stage not in LIMITS or guard.ROOT.resolve() != guard.ROOT.absolute():
        raise ValueError("invalid_stage")
    output = guard.ROOT/stage
    if output.exists() or output.is_symlink():
        raise ValueError("occupied")
    return output


def batch(model, stage, jobs, execute, identity, *, postcheck=None):
    output = _new(stage)
    limit = LIMITS[stage]
    reserve = 12 if stage in ("dev","facts") else 1
    if not jobs or len(jobs)*reserve > limit:
        raise ValueError("excess_reserve")
    name, group = guard.preflight(model)
    if not guard.valid(group):
        raise ValueError("preflight_failed")
    output.mkdir(parents=True,exist_ok=False)
    path = output/"rows.jsonl"
    book = guard.Book(model,limit)
    checks = [dict(name=name,before=0)]
    stop = None
    start = now()
    completed = faults = 0
    with path.open("x",encoding="utf8",newline="\n") as log:
        for job in jobs:
            if book.sent + reserve > limit:
                stop = "insufficient_reserve"
                break
            if book.pause:
                if book.recoveries >= 2:
                    stop = "recovery_limit"
                    break
                # 只在当前批内恢复尚未尝试的位置，已失败的行不可重打。
                print("cooldown",completed,flush=True)
                sleep(60)
                try:
                    name, group = guard.preflight(model)
                    checks.append(dict(name=name,before=completed))
                    book.resume(group)
                except (OSError,ValueError):
                    stop = "recovery_failed"
                    break
                faults = 0
            with book:
                row = execute(book,job)
            completed += 1
            log.write(json.dumps(row,allow_nan=False)+"\n")
            log.flush()
            print(stage, completed, len(jobs), "sent",book.sent,flush=True)
            if row.get("source_errors") or row.get("issue")=="invalid_proof" or book.halt:
                stop = book.halt or "invalid_proof"
                break
            technical = row.get("failed") or row.get("tool_error") or any(
                e["outcome"] != "ok" for e in row["events"])
            faults = faults+1 if technical else 0
            if faults >= 2 and not book.pause:
                book.suspend()
    # 先复读手册，最后一次性封存清单。即使复读失败也保留首批原始行和停派原因。
    if postcheck is not None and stop is None:
        try:
            if postcheck() is not True:
                stop = "corpus_changed"
        except Exception:
            stop = "corpus_unverified"
    meta = dict(stage=stage,model="deepseek-flash",start=start,end=now(),identity=identity,
                positions=completed,expected=len(jobs),stop=stop,complete=completed==len(jobs) and not stop,
                preflight=checks,limit=limit,sent=book.sent,sha256=sha256(path.read_bytes()).hexdigest())
    save(output/"manifest.json",meta)
    return meta


def fingerprint(path):
    return sha256(path.read_bytes().replace(b"\r\n",b"\n")).hexdigest()


def identity():
    """逐文件核对本阶段已冻结的实现和样本。清单不提供路径选择权。"""
    root = Path(__file__).resolve().parents[1]
    seal = guard.ROOT/"protocol.json"
    if seal.resolve()!=seal.absolute() or not seal.is_file() or fingerprint(seal)!=PROTOCOL:
        raise ValueError("invalid_protocol")
    files = json.loads(seal.read_bytes())
    if not isinstance(files,dict) or not {
            "api/live_manual.py","services/live_scope.py","services/live_transport.py",
            "evaluation/inference_run.py","evaluation/inference_metrics.py","evaluation/inference_cases.py",
            "evaluation/inference_judge.py","test/live_phase13_probe.py",
            "evaluation/data/live_manual_v4.json","evaluation/data/live_controls_v1.json"} <= files.keys():
        raise ValueError("invalid_protocol")
    for item,digest in files.items():
        path = root/item
        if (not path.resolve().is_relative_to(root) or path.resolve()!=path.absolute()
                or path.suffix not in (".py",".json") or fingerprint(path)!=digest):
            raise ValueError("protocol_changed")
    return dict(protocol=fingerprint(seal),cases=cases.FINGERPRINT,controls=scoring.CONTROL,
                corpus=cases.CORPUS,owners=cases.OWNERS,exposed=cases.EXPOSURE)


def frozen(stage,digest,identity):
    """只有调用者另存的首次行摘要可授权后续评分。"""
    if stage != "facts" or not digest:
        raise ValueError("missing_pin")
    path = guard.ROOT/stage/"rows.jsonl"
    if path.resolve()!=path.absolute() or not path.is_file() or fingerprint(path)!=digest:
        raise ValueError("invalid_pin")
    checks = guard._health(guard.ROOT)
    rows,verified = guard._batch(guard.ROOT,stage,checks,identity,None)
    if verified!=digest:
        raise ValueError("invalid_manifest")
    return rows


def read(config,group):
    return cases.snapshot(*legacy.read_corpus(config,cases.catalog()),group)


def run(args):
    from knowledge.api.live_manual import connect, deepseek
    from importlib.metadata import version

    if args.run_paid_live is not True:
        raise ValueError("authorization_required")
    stage = args.stage
    if (stage=="judge")!=bool(args.facts_sha256):
        raise ValueError("invalid_pin_option")
    if stage!="health":
        _new(stage)
    metadata = identity()
    group = cases.development() if stage=="dev" else cases.load_cases()
    if stage in ("controls","judge") and version("ragas")!="0.4.3":
        raise ValueError("ragas_version")
    if stage=="judge":
        rows = frozen("facts",args.facts_sha256,metadata)
        metadata["facts"] = args.facts_sha256
        by_id = {c["id"]:c for c in group}
        jobs = [(by_id[r["id"]],r) for r in rows if r["id"] in scoring.TARGETS]
    elif stage in ("dev","facts"):
        jobs = list(cases.schedule(group,1 if stage=="dev" else 2))
    elif stage=="pairs":
        jobs = list(scoring.counterfactuals())
    elif stage=="controls":
        jobs = list(scoring.calibration())
    elif stage!="health":
        raise ValueError("invalid_stage")
    if guard.available() is not True:
        raise ValueError("account_unavailable")

    business = stage in ("dev","facts")
    docs = read(args.config,group) if business or stage=="judge" else {}
    if stage=="judge":
        if len(jobs)!=48 or any(scoring.context(c,docs,r)[1]=="invalid_proof" for c,r in jobs):
            raise ValueError("invalid_proof")
    service = connect(args.config) if business else None
    model = service.client if service else deepseek()
    try:
        if stage=="health":
            _, report = guard.preflight(model)
            if not guard.valid(report):
                raise ValueError("preflight_failed")
            return
        if business and list(service.catalog)!=cases.catalog():
            raise ValueError("catalog_changed")
        def execute(book,job):
            if business:
                return measure(service,book,*job,docs)
            return decision(model,book,stage,job,docs)
        check = (lambda: read(args.config,group)==docs) if business or stage=="judge" else None
        meta = batch(model,stage,jobs,execute,metadata,postcheck=check)
        if meta["stop"] in ("corpus_changed","corpus_unverified"):
            raise ValueError(meta["stop"])
        print("complete" if meta["complete"] else "stopped", stage,meta["positions"],meta["sha256"],flush=True)
    finally:
        model.root_client.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--run-paid-live",action="store_true",required=True)
    parser.add_argument("--stage",choices=(*LIMITS,"health"),required=True)
    parser.add_argument("--config",type=Path,required=True)
    parser.add_argument("--facts-sha256")
    args = parser.parse_args()
    logging.disable(logging.CRITICAL)
    os.environ.update(PYTHON_DOTENV_DISABLED="1",HF_HUB_OFFLINE="1",HF_HUB_DISABLE_TELEMETRY="1",
                      RAGAS_DO_NOT_TRACK="true",DO_NOT_TRACK="1",LANGCHAIN_TRACING="false",
                      LANGCHAIN_TRACING_V2="false",LANGSMITH_TRACING="false")
    for key in list(os.environ):
        if key.lower().endswith("_proxy"):
            os.environ.pop(key)
    try:
        run(args)
    except Exception as error:
        reason = str(error) if type(error) is ValueError else None
        if reason not in ("account_unavailable","preflight_failed","occupied","protocol_changed","invalid_pin"):
            reason = type(error).__name__
        raise SystemExit(reason) from None
