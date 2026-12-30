"""Phase 15 · 固定原句，单批对照。所有模型派发经已验证的传输账本。"""
import argparse
from contextlib import contextmanager
import json
import logging
import os

from knowledge.evaluation import clause_benchmark as cases
from knowledge.evaluation import clause_pins as pins
from knowledge.evaluation import inference_run as guard
from knowledge.processor.query_process.agent.context import Budget
from knowledge.processor.query_process.agent.model import StructuredModel, bounded_chat
from knowledge.test import live_phase14_probe as previous
from knowledge.test.live_phase11_probe import now, save
from knowledge.test.live_phase14_probe import BASE, prior

ROOT = guard.ROOT.with_name("phase15")
LIMIT = 144
HEALTH = 4
FILES = {
    "services/clause_policy.py","services/clause_limits.py","services/clause_review.py",
    "evaluation/clause_benchmark.py","evaluation/clause_metrics.py","test/live_phase15_probe.py",
    "evaluation/data/clause_pairs_v1.json",
}


def _local(path):
    if path.resolve()!=path.absolute() or path.is_symlink():
        raise ValueError("invalid_destination")
    return path


def identity():
    older = previous.identity()
    path = _local(ROOT/"protocol.json")
    if not path.is_file() or prior.fingerprint(path)!=pins.PROTOCOL:
        raise ValueError("invalid_protocol")
    files = guard._decode(path.read_bytes())
    if type(files) is not dict or files.keys()!=FILES:
        raise ValueError("invalid_protocol")
    for name in FILES:
        source = _local(BASE/name)
        if not source.is_file() or prior.fingerprint(source)!=files[name]:
            raise ValueError("protocol_changed")
    return dict(protocol=pins.PROTOCOL,previous=older["protocol"],original=older["previous"],cases=cases.DIGEST)


def destination(stage="pairs"):
    if type(stage) is not str or stage!="pairs":
        raise ValueError("invalid_stage")
    folder = _local(ROOT/stage)
    if folder.exists():
        raise ValueError("occupied")
    return folder


@contextmanager
def lock():
    path = _local(ROOT/".active")
    with path.open("x"):
        pass
    try:
        yield
    finally:
        path.unlink()


def registered():
    found = {}
    for name in ("health","pairs"):
        folder = _local(ROOT/name)
        if not folder.exists():
            continue
        if not folder.is_dir():
            raise ValueError("invalid_records")
        files = sorted(folder.iterdir())
        names = ([f"{i:03}.json" for i in range(1,len(files)+1)]
                 if name=="health" else ["manifest.json","rows.jsonl"])
        if not files or len(files)>HEALTH or [f.name for f in files]!=names:
            raise ValueError("invalid_records")
        for f in files:
            if not _local(f).is_file():
                raise ValueError("invalid_records")
            found[name+"/"+f.name] = prior.fingerprint(f)
    if found!=pins.PINNED:
        raise ValueError("unsealed")


def preflight(model):
    destination()
    registered()
    folder = ROOT/"health"
    old = sorted(folder.iterdir()) if folder.exists() else []
    if len(old)>=HEALTH:
        raise ValueError("health_budget")
    if any(guard._decode(path.read_bytes())["ready"] is not False for path in old):
        raise ValueError("already_ready")
    if guard.available() is not True:
        raise ValueError("account_unavailable")
    folder.mkdir(exist_ok=True)
    name = f"{len(old)+1:03}.json"
    with (folder/name).open("x",encoding="utf8",newline="\n") as output:
        group = guard.health(model)
        json.dump(group,output,indent=2,allow_nan=False)
        output.write("\n")
    print("preflight",name,*(r["events"][0]["outcome"] if r["events"] else "local"
                              for r in group["checks"]),"ready" if guard.valid(group) else "closed",flush=True)
    return name,group


def decision(model,book,job):
    stamp = now()
    book.begin(1)
    budget = Budget(limit=1)
    try:
        client = bounded_chat(model,14,lambda:None,output_tokens=1024,budget=budget)
        row = cases.assess(job,StructuredModel(client,budget=budget,reply=1024))
    except (TimeoutError,RuntimeError,ValueError):
        row = cases.invalid(job)
    record = prior._end(row,book,stamp)
    # SDK 可能返回可解析的正文，即使没有合格回执或已超时。保留账本，清除结论。
    if len(record["events"])!=1 or technical(record):
        record.update(cases.invalid(job))
    return record


def stop_after(row,streak):
    events = row["events"]
    if len(events)!=1:
        return "accounting"
    event = events[0]
    code = event["outcome"]
    if code in guard.FATAL or code in ("rate_limit","circuit_open"):
        return code
    if code in ("no_usage","invalid_usage") or not event["sent"] or row["calls"]!=1:
        return "accounting"
    if streak>=2:
        return "consecutive_failures"
    return None


def technical(row):
    return row["failed"] or any(e["outcome"]!="ok" or e["ms"]>14000 for e in row["events"])


def batch(model,metadata,postcheck):
    folder = destination()
    jobs = list(cases.counterfactuals())
    if len(jobs)!=LIMIT:
        raise ValueError("invalid_plan")
    name,group = preflight(model)
    if not guard.valid(group):
        raise ValueError("preflight_failed")
    folder.mkdir()
    path = folder/"rows.jsonl"
    book = guard.Book(model,LIMIT)
    start,stop,streak = now(),None,0
    with path.open("x",encoding="utf8",newline="\n") as out:
        for i,job in enumerate(jobs,1):
            with book:
                row = decision(model,book,job)
            out.write(json.dumps(row,allow_nan=False)+"\n")
            out.flush()
            print("pairs",i,LIMIT,"sent",book.sent,flush=True)
            streak = streak+1 if technical(row) else 0
            stop = stop_after(row,streak) or book.halt
            if stop or book.pause:
                stop = stop or "circuit_open"
                break
    try:
        verified = postcheck() is True
    except Exception:
        verified = False
    tail = "verified" if verified else "protocol_changed"
    if not verified:
        stop = stop or tail
    meta = dict(stage="pairs",model="deepseek-flash",start=start,end=now(),identity=metadata,
                positions=i,expected=LIMIT,stop=stop,postcheck=tail,complete=i==LIMIT and not stop,
                preflight=name,limit=LIMIT,sent=book.sent,sha256=prior.fingerprint(path))
    save(folder/"manifest.json",meta)
    return meta


def run(args):
    if args.run_paid_live is not True:
        raise ValueError("authorization_required")
    from knowledge.api.live_manual import deepseek

    destination()
    with lock():
        destination()
        metadata = identity()
        registered()
        model = deepseek()
        try:
            meta = batch(model,metadata,lambda:metadata==identity())
            print("complete" if meta["complete"] else "stopped",meta["positions"],meta["sha256"],flush=True)
            if not meta["complete"]:
                raise ValueError("protected_stop")
        finally:
            model.root_client.close()


if __name__=="__main__":
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--run-paid-live",action="store_true",required=True)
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
        if reason not in ("account_unavailable","preflight_failed","occupied","protocol_changed","already_ready",
                          "unsealed","protected_stop","invalid_protocol","health_budget"):
            reason = type(error).__name__
        raise SystemExit(reason) from None
