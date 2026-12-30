"""Phase 14 · 手册约束，显式授权并保留首批原件。"""
import argparse
from contextlib import contextmanager
from functools import partial
import json
import logging
import os
from pathlib import Path
from time import sleep
from types import SimpleNamespace

from knowledge.evaluation import bound_cases as cases
from knowledge.evaluation import bound_pins as pins
from knowledge.evaluation import inference_run as guard
from knowledge.processor.query_process.agent.context import Budget
from knowledge.processor.query_process.agent.model import StructuredModel, bounded_chat
from knowledge.services.constraint_review import query
from knowledge.test import live_phase13_probe as prior
from knowledge.test.live_phase11_probe import now, save
from knowledge.test.live_phase12_probe import Coverage

BASE = Path(__file__).resolve().parents[1]
ROOT = guard.ROOT.with_name("phase14")
LIMITS = {"pairs":64,"facts":1440}


def destination(stage):
    if type(stage) is not str or stage not in LIMITS or ROOT.resolve()!=ROOT.absolute():
        raise ValueError("invalid_stage")
    output = ROOT/stage
    if output.exists() or output.is_symlink():
        raise ValueError("occupied")
    return output


@contextmanager
def lock():
    if ROOT.resolve()!=ROOT.absolute():
        raise ValueError("invalid_destination")
    path = ROOT/".active"
    with path.open("x"):
        pass
    try:
        yield
    finally:
        path.unlink()


def preflight(model):
    path = ROOT/"health"
    if path.resolve()!=path.absolute():
        raise ValueError("invalid_destination")
    path.mkdir(exist_ok=True)
    files = sorted(path.iterdir())
    if len(files)>=12 or any(f.name!=f"{n:03}.json" or not f.is_file() or f.is_symlink()
                             for n,f in enumerate(files,1)):
        raise ValueError("health_budget")
    if guard.available() is not True:
        raise ValueError("account_unavailable")
    name = f"{len(files)+1:03}.json"
    with (path/name).open("x",encoding="utf8",newline="\n") as target:
        report = guard.health(model)
        json.dump(report,target,allow_nan=False,indent=2)
        target.write("\n")
    print("preflight",name,*(r["events"][0]["outcome"] if r["events"] else "local"
                              for r in report["checks"]),"ready" if guard.valid(report) else "closed",flush=True)
    return name,report


def batch(model,stage,jobs,execute,metadata,postcheck):
    output = destination(stage)
    limit = LIMITS[stage]
    reserve = 12 if stage=="facts" else 1
    if len(jobs)*reserve!=limit:
        raise ValueError("invalid_plan")
    name,group = preflight(model)
    if not guard.valid(group):
        raise ValueError("preflight_failed")
    output.mkdir(exist_ok=False)
    path = output/"rows.jsonl"
    book = guard.Book(model,limit)
    checks = [dict(name=name,before=0)]
    start,stop = now(),None
    completed = faults = 0
    with path.open("x",encoding="utf8",newline="\n") as log:
        for job in jobs:
            if book.pause:
                if book.recoveries>=2:
                    stop = "recovery_limit"
                    break
                print("cooldown",completed,flush=True)
                sleep(60)
                try:
                    name,group = preflight(model)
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
            print(stage,completed,len(jobs),"sent",book.sent,flush=True)
            if row.get("source_errors") or book.halt:
                stop = book.halt or "invalid_proof"
                break
            if row.get("limit_ok") is False and not row.get("failed"):
                stop = "accounting"
                break
            technical = row.get("failed") or row.get("tool_error") or any(
                e["outcome"]!="ok" for e in row["events"])
            faults = faults+1 if technical else 0
            if faults>=2 and not book.pause:
                book.suspend()
    try:
        tail = "verified" if postcheck() is True else "corpus_changed"
    except Exception:
        tail = "corpus_unverified"
    if tail!="verified":
        stop = stop or tail
    meta = dict(stage=stage,model="deepseek-flash",start=start,end=now(),identity=metadata,
                positions=completed,expected=len(jobs),stop=stop,postcheck=tail,
                complete=completed==len(jobs) and not stop,preflight=checks,limit=limit,
                sent=book.sent,sha256=prior.fingerprint(path))
    save(output/"manifest.json",meta)
    return meta


def decision(model,book,job):
    stamp = now()
    book.begin(1)
    budget = Budget(limit=1)
    client = bounded_chat(model,14,lambda:None,output_tokens=1024,budget=budget)
    try:
        row = cases.assess(job,StructuredModel(client,budget=budget,reply=1024))
    except (TimeoutError,RuntimeError,ValueError):
        row = dict(id=job["id"],method=job["method"],observed="invalid",ok=False,failed=True,audit=[])
    return prior._end(row,book,stamp)


def measure(service,book,case,method,repeat,docs):
    if method not in cases.METHODS:
        raise ValueError("invalid_strategy")
    trace,audit = Coverage(case),[]
    if method=="bound":
        def call(items,q,*,progress,compact):
            return query(service,items,q,observer=trace,progress=progress,audit=audit)
    else:
        call = partial(service.agent_query,observer=trace,scoped=method=="scoped")

    def score(case,docs,answer,method):
        absent = [case["items"].index(name) for name in answer["missing"]]
        return dict(cases.score(case,docs,answer,method),absent=absent)

    stamp = now()
    book.begin(12)
    row = prior.legacy.measure(SimpleNamespace(agent_query=call),case,method,docs,book,scorer=score)
    return prior._end(dict(row,repeat=repeat,trace=trace.rows,audit=audit),book,stamp)


FILES = {
    "services/constraint_values.py","services/constraint_rules.py","services/constraint_review.py",
    "evaluation/bound_cases.py","evaluation/bound_metrics.py","test/live_phase14_probe.py",
    "evaluation/data/live_manual_v5.json","evaluation/data/bound_pairs_v1.json",
}


def identity():
    previous = prior.identity()
    path = ROOT/"protocol.json"
    if path.resolve()!=path.absolute() or not path.is_file() or prior.fingerprint(path)!=pins.PROTOCOL:
        raise ValueError("invalid_protocol")
    files = guard._decode(path.read_bytes())
    if type(files) is not dict or files.keys()!=FILES:
        raise ValueError("invalid_protocol")
    for name in FILES:
        f = BASE/name
        if f.resolve()!=f.absolute() or not f.is_file() or prior.fingerprint(f)!=files[name]:
            raise ValueError("protocol_changed")
    return dict(protocol=pins.PROTOCOL,previous=previous["protocol"],cases=cases.SAMPLES,pairs=cases.CONTROL,
                exposed=cases.HISTORY,corpus=previous["corpus"],owners=previous["owners"])


def registered():
    """每次启动检查先前原件。不接受空目录、断链和清单外的派发。"""
    names = {}
    for folder in ("health",*LIMITS):
        path = ROOT/folder
        if not path.exists() and not path.is_symlink():
            continue
        if path.resolve()!=path.absolute() or not path.is_dir():
            raise ValueError("invalid_destination")
        files = sorted(path.iterdir())
        expected = ([f"{i:03}.json" for i in range(1,len(files)+1)] if folder=="health"
                    else ["manifest.json","rows.jsonl"])
        if (not files or len(files)>12 or [f.name for f in files]!=expected
                or any(f.resolve()!=f.absolute() or not f.is_file() for f in files)):
            raise ValueError("invalid_records")
        names.update({folder+"/"+f.name:prior.fingerprint(f) for f in files})
    if names!=pins.PINNED:
        raise ValueError("unsealed")


def read(config,group):
    return cases.snapshot(*prior.legacy.read_corpus(config,cases.previous.catalog()),group)


def run(args):
    if args.run_paid_live is not True:
        raise ValueError("authorization_required")
    from knowledge.api.live_manual import connect, deepseek

    stage = args.stage
    destination(stage)
    with lock():
        destination(stage)
        metadata = identity()
        registered()
        group = cases.load_cases()
        business = stage=="facts"
        jobs = list(cases.schedule(group) if business else cases.counterfactuals())
        if guard.available() is not True:
            raise ValueError("account_unavailable")
        docs = read(args.config,group)
        service = connect(args.config) if business else None
        model = service.client if business else deepseek()
        try:
            if business and list(service.catalog)!=cases.previous.catalog():
                raise ValueError("catalog_changed")

            def execute(book,job):
                return measure(service,book,*job,docs) if business else decision(model,book,job)

            def postcheck():
                return read(args.config,group)==docs and metadata==identity()

            meta = batch(model,stage,jobs,execute,metadata,postcheck)
            print("complete" if meta["complete"] else "stopped",stage,meta["positions"],meta["sha256"],flush=True)
            if not meta["complete"]:
                raise ValueError("protected_stop")
        finally:
            model.root_client.close()


if __name__=="__main__":
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--run-paid-live",action="store_true",required=True)
    parser.add_argument("--stage",choices=tuple(LIMITS),required=True)
    parser.add_argument("--config",type=Path,required=True)
    logging.disable(logging.CRITICAL)
    os.environ.update(PYTHON_DOTENV_DISABLED="1",HF_HUB_OFFLINE="1",HF_HUB_DISABLE_TELEMETRY="1",
                      DO_NOT_TRACK="1",LANGCHAIN_TRACING="false",LANGCHAIN_TRACING_V2="false",
                      LANGSMITH_TRACING="false")
    for key in list(os.environ):
        if key.lower().endswith("_proxy"):
            os.environ.pop(key)
    try:
        run(parser.parse_args())
    except Exception as error:
        reason = str(error) if type(error) is ValueError else None
        if reason not in ("account_unavailable","preflight_failed","occupied","protocol_changed",
                          "unsealed","protected_stop","invalid_protocol","health_budget"):
            reason = type(error).__name__
        raise SystemExit(reason) from None
