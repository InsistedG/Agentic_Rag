"""经单独批准的剩余问题续测。旧批只读，不能重新占用任何已派发位置。"""
from contextlib import ExitStack,contextmanager
from datetime import timedelta
from functools import partial
import os
from pathlib import Path

from knowledge.evaluation import blind_run as run
from knowledge.evaluation.bge_reliability import _json,_load,_local,_require,_signature
from knowledge.test import live_phase23_probe as first


ROOT=first.ROOT/"continuation"
BINDING="568bd257151458730f08ca0d23dfc2cc294a50b8355cefe1089ddcbdbc94dd4f"
ORIGINAL="a560164243d317d70ec7a12053b3e0a123778d46d462a4344a103b22bf50f69d"
OFFSET=8
_read=first._read
_hash=first._digest


def prefix():
    _require(BINDING==first.check() and ORIGINAL==first.seal())
    items=first.load(ORIGINAL)
    rows,starts,checks,meta,iso=items
    folder=first.ROOT/"run-1"
    for k,v in zip(run.FILES,items[:3],strict=True):
        _require(b"".join(map(_json,v))==_read(folder/k))
    original=_load(_read(folder/"manifest.json"))
    _require(_json(meta)==_json(original["summary"]) and _json(iso)==_json(original["isolation"]))
    audit=first.audit(*items)
    _require(len(rows)==len(starts)==OFFSET and len(checks)==2 and meta["calls"]==23
             and audit["stop"]=="recovery_failed" and iso["removed"] is True
             and [r["position"] for r in rows if r["technical"]]==[4,7,8])
    return items


def remaining():
    return run.cases.schedule()[OFFSET:]


def service_fault(row):
    """规划或复核有完整 HTTP 回执时仍计原技术失败，不视为服务连通性故障。"""
    return bool(row["technical"] and not (
        row["state"] in ("plan","review") and row["events"] and
        all(e["sent"] and e["outcome"]=="ok" and e["status"]==200 and e["usage"] for e in row["events"])
        and not any(s["status"] in ("timeout","error") for s in row["steps"])))


def protocol():
    prefix()
    return dict(version=1,original=ORIGINAL,binding=BINDING,offset=OFFSET,jobs=remaining(),
                live_code=_hash(_read(Path(__file__).resolve())),budget=run.BUDGET,checks=30,
                cooldown=60,recoveries=2,service_only=True,production=False)


def freeze():
    data=_json(protocol())
    _local(ROOT).mkdir(parents=True,exist_ok=True)
    with _local(ROOT/"protocol.json").open("xb") as output:output.write(data)


def check():
    raw=_read(ROOT/"protocol.json")
    _require(raw==_json(protocol()))
    return _hash(raw)


@contextmanager
def reserve():
    check()
    lock=_local(ROOT/".active")
    try:lock.open("xb").close()
    except FileExistsError:raise ValueError("active_continuation") from None
    try:
        dest=_local(ROOT/"tail")
        _require(not dest.exists())
        dest.mkdir()
        yield dest
    finally:lock.unlink()


def drive(folder,service,docs,memory,*,check):
    _,_,old_checks,previous,_=prefix()
    group=run.cases.load()
    planned=remaining()
    with ExitStack() as stack:
        out,started,health=[stack.enter_context(_local(folder/name).open("xb")) for name in run.FILES]
        completed=spent=calls=checks=streak=0
        stamp=run.now()
        def finish(stop):
            return dict(start=stamp,end=run.now(),positions=completed,stop=stop,
                        checks=checks,calls=calls,upper_nano=spent)
        def budget(n):
            return spent+previous["upper_nano"]+run.RESERVE*n<=run.BUDGET

        def ready(job,recovery):
            nonlocal checks,calls,spent
            for attempt in range(3):
                # 即使某次预检失败，原计划中后续块的必要预检名额也不能提前花掉。
                if checks+len(old_checks)>=30-(10-job["batch"]) or not budget(15):
                    return None
                if attempt:run.sleep(60)
                if run.guard.available() is not True or not check():
                    return None
                report=run.guard.health(service.client)
                checks+=1
                record=dict(index=checks+len(old_checks),before=completed+OFFSET,batch=job["batch"],
                            recovery=recovery,attempt=attempt+1,report=report)
                run.append(health,record)
                events=[e for c in report["checks"] for e in c["events"]]
                n,charged=run._charge(events)
                spent+=charged
                calls+=n
                if run.guard.valid(report):return report
                if (not events or any(e["outcome"] in run.guard.FATAL|{"no_usage","invalid_usage"} for e in events)):
                    return None
            return None

        book=None
        for job in planned:
            if not check():return finish("environment")
            if not budget(15):return finish("budget")
            start_block=not completed or (job["position"]-1)%60==0
            if book is not None and book.pause:
                if book.recoveries>=2:return finish("recovery_limit")
                run.sleep(60)
                group_check=ready(job,True)
                if group_check is None:return finish("recovery_failed")
                book.resume(group_check)
                streak=0
                if start_block:book=run.TrialBook(service.client,720)
            elif start_block:
                if not ready(job,False):return finish("preflight")
                book=run.TrialBook(service.client,720)
            if not check() or not budget(12):return finish("environment")
            with book:
                record,halt=run.position(job,group[job["id"]],service,docs,memory,book,started)
            run.append(out,record)
            n,charged=run._charge(record["events"])
            calls+=n
            spent+=charged
            completed+=1
            if completed%10==0 or halt or service_fault(record):
                print("POSITION",completed+OFFSET,"CALLS",calls+previous["calls"],"FAULT",service_fault(record),flush=True)
            if halt:return finish(halt)
            if not check():return finish("environment")
            streak=streak+1 if service_fault(record) else 0
            if streak>=2 and not book.pause:book.suspend()
        return finish("complete")


def seal():
    folder=_local(ROOT/"tail")
    paths=sorted(folder.iterdir())
    _require([p.name for p in paths]==sorted([*run.FILES,"manifest.json"]))
    return _hash(_json({p.name:_hash(_read(p)) for p in paths}))


def close(folder,summary,iso):
    _require(folder==ROOT/"tail")
    manifest=dict(protocol=check(),summary=summary,isolation=iso,previous=ORIGINAL,
                  files={name:_hash(_read(folder/name)) for name in run.FILES})
    with _local(folder/"manifest.json").open("xb") as f:f.write(_json(manifest))


def read(stamp):
    _require(_signature(stamp) and seal()==stamp)
    folder=ROOT/"tail"
    m=_load(_read(folder/"manifest.json"))
    _require(m.keys()=={"protocol","summary","isolation","previous","files"} and m["previous"]==ORIGINAL
             and m["protocol"]==check() and set(m["files"])==set(run.FILES))
    values=[]
    for k in run.FILES:
        data=_read(folder/k)
        _require(_hash(data)==m["files"][k])
        values.append([_load(v) for v in data.splitlines(keepends=True)])
    _require(seal()==stamp)
    return *values,m["summary"],m["isolation"]


def _audit_checks(rows,checks,start,end):
    previous=OFFSET-1
    last=end
    last_ok=False
    approved=set()
    warm=[]
    attempt=0
    recoveries={}
    for j,c in enumerate(checks,3):
        n=c["before"]
        _require(c.keys()=={"before","index","batch","report","attempt","recovery"} and
                 type(n) is type(c["index"]) is type(c["attempt"]) is type(c["batch"]) is int
                 and c["index"]==j and j<=30 and type(c["recovery"]) is bool
                 and previous<=n<=len(rows) and OFFSET<=n<600 and c["batch"]==n//60+1)
        prior=start if n==OFFSET else run.guard._utc(rows[n-1]["end"])
        limit=run.guard._utc(rows[n]["start"]) if n<len(rows) else end
        if n==previous:
            _require(not last_ok)
            prior=last+timedelta(seconds=60)
            attempt+=1
        else:
            attempt=1
            if c["recovery"]:
                _require(n>OFFSET and service_fault(rows[n-1]))
                recoveries[c["batch"]]=recoveries.get(c["batch"],0)+1
                _require(recoveries[c["batch"]]<=2)
                prior+=timedelta(seconds=60)
            else:_require(n==OFFSET or n%60==0)
        _require(c["attempt"]==attempt<=3)
        r=c["report"]
        _require(set(r)=={"model","ready","checks"} and r["model"]=="deepseek-flash"
                 and 1<=len(r["checks"])<=3 and type(r["ready"]) is bool)
        for k,component in enumerate(r["checks"]):
            _require(component.keys()=={"name","correct","events"} and component["name"]==run.guard.CHECKS[k][0]
                     and type(component["correct"]) is bool and len(component["events"])<=1)
            for e in component["events"]:
                _require(prior<=run.meter._check(e)<=limit)
                prior=run.guard._utc(e["start"])
                warm.append(e)
        last_ok=run.guard.valid(r,now=limit)
        _require(last_ok==r["ready"])
        if last_ok:approved.add(n)
        previous,last=n,prior
    _require(({OFFSET} if len(rows)>OFFSET else set())|set(range(60,len(rows),60))<=approved)
    _require(not checks or last_ok or previous==len(rows))
    return warm


def audit(suffix,starts,checks,meta,iso,*,docs=None):
    head,_,earlier,base,initial=prefix()
    rows=head+suffix
    _require(meta.keys()=={"start","end","positions","stop","upper_nano","checks","calls"}
             and all(type(meta[k]) is int and meta[k]>=0 for k in ("positions","upper_nano","checks","calls"))
             and len(suffix)==len(starts)==meta["positions"]<=592 and len(checks)==meta["checks"]<=28
             and (meta["stop"]!="complete" or len(rows)==600))
    start,end=run.guard._utc(meta["start"]),run.guard._utc(meta["end"])
    _require(run.guard._utc(base["end"])<=start<=end)
    prev=start
    for r,w,j in zip(suffix,starts,remaining()):
        _require(_json(w)==_json(dict(**j,start=r["start"])) and prev<=run.guard._utc(r["start"])<=
                 run.guard._utc(r["end"])<=end)
        prev=run.guard._utc(r["end"])
    warm=_audit_checks(rows,checks,start,end)
    supplement=run.meter.expenses(warm+[e for r in suffix for e in r["events"]])
    _require(supplement["calls"]==meta["calls"] and supplement["timed_nano"]+
             run.RESERVE*supplement["unknown"]==meta["upper_nano"])
    warm=[e for h in earlier for c in h["report"]["checks"] for e in c["events"]]+warm
    fee=run.meter.expenses(warm+[e for r in rows for e in r["events"]])
    _require(fee["calls"]==meta["calls"]+base["calls"]<=7290 and len(warm)<=90)
    verified=(meta["stop"]=="complete" and _json(initial)==_json(iso) and fee["unknown"]==0
              and fee["timed_nano"]<=run.BUDGET and not any(r["state"]=="integrity" for r in rows))
    return dict(**first.metrics.evaluate(rows,verified=verified,docs=docs),stop=meta["stop"],
                all=fee,health=run.meter.expenses(warm),original_stop=base["stop"],original_positions=OFFSET)


def replay(stamp,*,docs=None):
    return audit(*read(stamp),docs=docs)


def live(config,root,*,paid=False,temporary_vm=False):
    _require(paid is True and temporary_vm is True and os.environ.get("DEEPSEEK_API_KEY","").strip()
             and os.environ.get("PYTHON_DOTENV_DISABLED")=="1" and os.environ.get("HF_HUB_OFFLINE")=="1")
    check()
    _require(not (ROOT/"tail").exists())
    rows=first.corpus.build(root)
    _require(run.cases.validate(rows))
    docs=first.maps(rows)
    state=first.flags()
    result=None
    with first.resources(config,root,rows,state,use_model=True) as (service,memory,runtime):
        with reserve() as dest:
            result=drive(dest,service,docs,memory,check=partial(first.environment,next(iter(docs)),service,runtime))
            print("END_CONTINUATION",result["positions"],result["stop"],flush=True)
    close(dest,result,state)
    stamp=seal()
    print("SEALED_CONTINUATION",stamp,flush=True)
    return replay(stamp,docs=docs)
