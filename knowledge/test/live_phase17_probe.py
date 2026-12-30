"""Phase 17 · 手册问答首批独立对照。导入模块不发起连接。"""
import argparse
from contextlib import contextmanager
from functools import partial
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
from time import sleep
from types import SimpleNamespace

from knowledge.evaluation import field_replay, inference_run as guard
from knowledge.evaluation import trial_cases as cases, trial_review as reviews, trial_pins as pins
from knowledge.processor.query_process.agent.context import Budget
from knowledge.processor.query_process.agent.model import StructuredModel, bounded_chat
from knowledge.services.field_review import query
from knowledge.test.live_phase11_probe import now, save
from knowledge.test.live_phase12_probe import Coverage
from knowledge.test.live_phase14_probe import prior
from knowledge.test import live_phase15_probe as past


BASE = past.BASE
ROOT = guard.ROOT.with_name("phase17")
LIMITS = {"pairs":96,"facts":1440}
HEALTH = 8
FILES = {
    "services/field_facts.py","services/field_review.py","services/field_action.py",
    "evaluation/field_replay.py","evaluation/field_pins.py","evaluation/data/live_manual_v6.json",
    "evaluation/data/trial_pairs_v1.json","evaluation/trial_cases.py","evaluation/trial_review.py",
    "evaluation/trial_metrics.py","test/live_phase17_probe.py",
}


class Trace(Coverage):
    """同槽多句按实际顺序绑定末轮选证与批准。只落摘要，不落原文。"""
    def __init__(self,case,docs):
        super().__init__(case)
        self.items,self.docs = case["items"],docs
        self.links = {}
        self.errors = 0

    def __call__(self,stage,slot,values):
        super().__call__(stage,slot,values)
        if stage=="selected":
            self.links[slot] = []
            for i,(cid,text) in enumerate(values,1):
                offset = self.docs.get((self.items[slot-1],cid),"").find(text)
                self.errors += offset<0
                self.links[slot].append(dict(id=slot*10+i,cid=cid,start=offset,end=offset+len(text),
                                             digest=sha256(text.encode()).hexdigest(),accepted=False))
        elif stage in ("approved","published"):
            for cid,text in values:
                digest = sha256(text.encode()).hexdigest()
                matches = [s for s in self.links.get(slot,[]) if s["cid"]==cid and s["digest"]==digest]
                if len(matches)!=1 or matches[0]["accepted"]!=(stage=="published"):
                    self.errors += 1
                elif stage=="approved":
                    matches[0]["accepted"] = True


def measure(service,book,case,method,repeat,docs):
    if method not in cases.METHODS or type(repeat) is not int or repeat not in (1,2):
        raise ValueError("invalid_strategy")
    trace,audit = Trace(case,docs),[]
    if method=="field":
        def call(items,q,*,progress,compact):
            return query(service,items,q,progress=progress,observer=trace,audit=audit)
    else:
        call = partial(service.agent_query,observer=trace,scoped=method=="scoped")

    def score(c,corpus,answer,arm):
        base = cases.previous.legacy.score(c,corpus,answer,arm)
        absent = [c["items"].index(name) for name in answer["missing"]]
        if c["gold"] and not base["source_errors"]:
            matched = {p["slot"] for p in base["proof"] if p["target"]}
            opposite = {p["slot"] for p in base["proof"] if p["polarity"]!=c["directions"][p["slot"]]}
            base.update(gold_hits=len(matched-opposite),ok=base["ok"] and not opposite)
        return dict(base,absent=absent)

    stamp = now()
    book.begin(12)
    row = prior.legacy.measure(SimpleNamespace(agent_query=call),case,method,docs,book,scorer=score)
    links = [s for slot in sorted(trace.links) for s in trace.links[slot]]
    return prior._end(dict(row,repeat=repeat,trace=trace.rows,audit=audit,
                           links=links,link_errors=trace.errors),book,stamp)


def identity():
    path = past._local(ROOT/"protocol.json")
    if not pins.PROTOCOL or not path.is_file() or prior.fingerprint(path)!=pins.PROTOCOL:
        raise ValueError("invalid_protocol")
    files = guard._decode(path.read_bytes())
    if type(files) is not dict or files.keys()!=FILES:
        raise ValueError("invalid_protocol")
    for name in FILES:
        source = past._local(BASE/name)
        if not source.is_file() or prior.fingerprint(source)!=files[name]:
            raise ValueError("protocol_changed")
    parent = past.identity()
    locked = field_replay.identity()
    past.previous.registered()
    past.registered()
    if prior.fingerprint(field_replay.RESULT)!=field_replay.pins.OUTPUT or not field_replay.load()["advance"]:
        raise ValueError("prerequisite")
    return dict(protocol=pins.PROTOCOL,previous=parent["protocol"],field=locked["replay"],
                cases=cases.SAMPLES,pairs=cases.CONTROL,history=cases.HISTORY,
                corpus=cases.previous.CORPUS,owners=cases.previous.OWNERS)


def destination(stage):
    if type(stage) is not str or stage not in LIMITS:
        raise ValueError("invalid_stage")
    path = past._local(ROOT/stage)
    if path.exists():
        raise ValueError("occupied")
    return path


@contextmanager
def lock():
    file = past._local(ROOT/".active")
    with file.open("x"):
        pass
    try:
        yield
    finally:
        file.unlink()


def registered():
    found = {}
    for folder in ("health",*LIMITS):
        path = past._local(ROOT/folder)
        if not path.exists():
            continue
        if not path.is_dir():
            raise ValueError("invalid_records")
        files = sorted(path.iterdir())
        names = ([f"{n:03}.json" for n in range(1,len(files)+1)] if folder=="health"
                 else ["manifest.json","rows.jsonl"])
        if not files or len(files)>HEALTH or [f.name for f in files]!=names:
            raise ValueError("invalid_records")
        for file in files:
            if not past._local(file).is_file():
                raise ValueError("invalid_records")
            found[folder+"/"+file.name] = prior.fingerprint(file)
    if found!=pins.PINNED:
        raise ValueError("unsealed")


def preflight(model,*,recovery=False):
    folder = past._local(ROOT/"health")
    files = sorted(folder.iterdir()) if folder.exists() else []
    if (len(files)>=HEALTH or any(f.name!=f"{i:03}.json" or not past._local(f).is_file()
                                 for i,f in enumerate(files,1))):
        raise ValueError("health_budget")
    if not recovery:
        registered()
        # 通过的预检只能用于一次正式启动或一次明确的冷却恢复。
        used = set()
        for stage in LIMITS:
            meta = ROOT/stage/"manifest.json"
            if meta.is_file():
                used.update(r["name"] for r in guard._decode(meta.read_bytes())["preflight"])
        if any(f.name not in used and guard._decode(f.read_bytes())["ready"] is not False for f in files):
            raise ValueError("already_ready")
    if guard.available() is not True:
        raise ValueError("account_unavailable")
    folder.mkdir(exist_ok=True)
    name = f"{len(files)+1:03}.json"
    with (folder/name).open("x",encoding="utf8",newline="\n") as out:
        group = guard.health(model)
        json.dump(group,out,indent=2,allow_nan=False)
        out.write("\n")
    print("preflight",name,"ready" if guard.valid(group) else "closed",flush=True)
    return name,group


class TrialBook(guard.Book):
    """缺失有效计量的成功响应立即切断本位置后续调用。"""
    def _record(self,event):
        with self._lock:
            super()._record(event)
            if event["outcome"] in ("no_usage","invalid_usage"):
                self.halt = self.halt or "accounting"


def decision(model,book,job):
    stamp = now()
    book.begin(1)
    budget = Budget(limit=1)
    try:
        client = bounded_chat(model,14,lambda:None,output_tokens=1024,budget=budget)
        row = reviews.assess(job,StructuredModel(client,budget=budget,reply=1024))
    except (TimeoutError,RuntimeError,ValueError):
        row = reviews.invalid(job)
    record = prior._end(row,book,stamp)
    if len(record["events"])!=1 or past.technical(record):
        record.update(reviews.invalid(job))
    return record


def plan(stage):
    if stage=="pairs":
        return list(cases.counterfactuals())
    if stage=="facts":
        return list(cases.schedule(cases.load_cases()))
    raise ValueError("invalid_stage")


def accounting(row,stage):
    return (any(e["outcome"] in ("invalid_usage","no_usage") for e in row["events"])
            or row["calls"]!=sum(e["sent"] for e in row["events"])
            or (stage=="pairs" and (row["calls"]!=1 or len(row["events"])!=1))
            or (stage=="facts" and not row["failed"] and row["limit_ok"] is not True))


def batch(model,stage,jobs,execute,metadata,postcheck):
    output = destination(stage)
    limit = LIMITS[stage]
    if (len(jobs)*(12 if stage=="facts" else 1)!=limit
            or not field_replay.source._equal(jobs,plan(stage))):
        raise ValueError("invalid_plan")
    name,group = preflight(model)
    if not guard.valid(group):
        raise ValueError("preflight_failed")
    output.mkdir()
    file = output/"rows.jsonl"
    book = TrialBook(model,limit)
    checks = [dict(name=name,before=0)]
    start,stop = now(),None
    completed = faults = 0
    with file.open("x",encoding="utf8",newline="\n") as out:
        for job in jobs:
            if book.pause:
                if book.recoveries>=2:
                    stop = "recovery_limit"
                    break
                print("cooldown",completed,flush=True)
                sleep(60)
                try:
                    name,group = preflight(model,recovery=True)
                    checks.append(dict(name=name,before=completed))
                    book.resume(group)
                except (ValueError,OSError):
                    stop = "recovery_failed"
                    break
                faults = 0
            with book:
                row = execute(book,job)
            out.write(json.dumps(row,allow_nan=False)+"\n")
            out.flush()
            completed += 1
            print(stage,completed,len(jobs),"sent",book.sent,flush=True)
            stop = book.halt
            if row.get("source_errors") or row.get("link_errors"):
                stop = stop or "invalid_proof"
            if accounting(row,stage):
                stop = stop or "accounting"
            if stop:
                break
            faults = faults+1 if past.technical(row) or row.get("tool_error") else 0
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
                sent=book.sent,sha256=prior.fingerprint(file))
    save(output/"manifest.json",meta)
    return meta


def read(config,group):
    rows,owned = prior.legacy.read_corpus(config,cases.previous.catalog())
    return cases.snapshot(rows,owned,group)


def run(args):
    if args.run_paid_live is not True:
        raise ValueError("authorization_required")
    stage = args.stage
    destination(stage)
    with lock():
        destination(stage)
        registered()
        business = stage=="facts"
        if business and not {"pairs/manifest.json","pairs/rows.jsonl"}<=pins.PINNED.keys():
            raise ValueError("missing_control")
        metadata = identity()
        if business:
            from knowledge.evaluation import trial_metrics
            if not trial_metrics.load()["control_ready"]:
                raise ValueError("unverified_control")
        group = cases.load_cases()
        jobs = plan(stage)
        if not business:
            for job in jobs:
                reviews.replay(job,["unclear"]*len(job["lines"]))
        if guard.available() is not True:
            raise ValueError("account_unavailable")
        from knowledge.api.live_manual import connect,deepseek
        docs = read(args.config,group) if business else None
        service = connect(args.config) if business else None
        model = service.client if business else deepseek()
        try:
            if business and list(service.catalog)!=cases.previous.catalog():
                raise ValueError("catalog_changed")

            def execute(book,job):
                return measure(service,book,*job,docs) if business else decision(model,book,job)

            def postcheck():
                return identity()==metadata and (not business or read(args.config,group)==docs)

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
                          "unsealed","protected_stop","invalid_protocol","health_budget","unverified_control",
                          "prerequisite","missing_control","catalog_changed","invalid_plan","already_ready"):
            reason = type(error).__name__
        raise SystemExit(reason) from None
