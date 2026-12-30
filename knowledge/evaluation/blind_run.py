"""串行三版实测，先登记再调用。预检、业务请求、失败和未执行位置分开记录。"""
from contextlib import ExitStack
from datetime import datetime,timezone
import os
from time import perf_counter,sleep

from knowledge.test.live_phase17_probe import TrialBook
from . import blind_agent as agent,blind_cases as cases,blind_score as score
from . import inference_metrics as meter,inference_run as guard
from .bge_reliability import _json,_local


BUDGET=3_000_000_000  # 项目原有时间窗计价的纳美元估算停派线，并非服务商扣款承诺。
RESERVE=8_000_000
FILES=("rows.jsonl","started.jsonl","health.jsonl")


def now():
    return datetime.now(timezone.utc).isoformat()


def append(sink,record):
    sink.write(_json(record))
    sink.flush()
    os.fsync(sink.fileno())


def _failed(raw):
    return dict(state="integrity",technical=True,strict=False,reason="integrity",outcome="failed",path="none",
                ms=raw.get("ms",.001),memory=None,memory_ms=0,planned=False,steps=[],rounds=0,traces=[],ranks=[],
                proof=[],hits=0,false_allow=False,false_block=False)


def position(job,case,service,docs,memory,book,started):
    start=now()
    append(started,dict(**job,start=start))
    fault=None
    raw={}
    begin=perf_counter()
    book.begin(12)
    try:
        raw=agent.execute(service,job["arm"],cases.blind(case),memory=memory,
                          mode=case["mode"] if case["kind"]=="memory" else "")
    except agent.MemoryFault:
        fault="memory"
    except Exception:
        fault="execution"
    finally:
        events=book.finish()
    stop=now()
    cost=meter.expenses(events)
    charged=cost["calls"]
    halt=book.halt or fault
    reserved=reported=None
    try:
        result=score.assess(raw,case,docs)
        if raw["output"] is not None:
            usage=raw["output"]["usage"]
            reserved,reported=usage["reserved"],usage["reported"]
            if not (type(reserved) is type(reported) is int and 0<=reported<=reserved<=12
                    and charged<=reserved and (result["technical"] or charged==reserved==reported)):
                halt=halt or "accounting"
            if not result["technical"] and result["path"] in ("agentic","fast") and not charged:
                halt=halt or "accounting"
        if result["state"]=="invalid" and (events or result["planned"]):
            halt=halt or "isolation"
        if result["path"] in ("clarify","direct") and events:
            halt=halt or "isolation"
    except Exception:
        halt=halt or "evidence"
        result=_failed(dict(ms=max(.001,round((perf_counter()-begin)*1000,3))))
    if charged>12 or any(e["outcome"] in ("invalid_usage","no_usage") for e in events):
        halt=halt or "accounting"
    if halt or any(e["outcome"]!="ok" for e in events):
        result.update(technical=True,strict=False)
    return dict(**job,**result,start=start,end=stop,events=events,reserved=reserved,reported=reported),halt


def _charge(events):
    cost=meter.expenses(events)
    return cost["calls"],cost["timed_nano"]+RESERVE*cost["unknown"]


def drive(folder,service,docs,memory,*,check):
    jobs=cases.schedule()
    group=cases.load()
    with ExitStack() as stack:
        records,started,health=[stack.enter_context(_local(folder/name).open("xb")) for name in FILES]
        total=spent=completed=checks=streak=0
        stamp=now()
        def finish(stop):
            return dict(start=stamp,end=now(),stop=stop,positions=completed,checks=checks,calls=total,
                        upper_nano=spent)
        def preflight(job,recovery):
            nonlocal checks,total,spent
            if checks>=30 or spent+RESERVE*3>BUDGET:
                return None
            if guard.available() is not True:
                return None
            data=guard.health(service.client)
            checks+=1
            append(health,dict(index=checks,before=completed,batch=job["batch"],recovery=recovery,report=data))
            calls,cost=_charge(e for c in data["checks"] for e in c["events"])
            total+=calls
            spent+=cost
            return data if guard.valid(data) else None

        book=None
        for job in jobs:
            if not check():
                return finish("environment")
            if spent+RESERVE*15>BUDGET:
                return finish("budget")
            if book is not None and book.pause:
                if book.recoveries>=2:
                    return finish("recovery_limit")
                sleep(60)
                data=preflight(job,True)
                if data is None:
                    return finish("recovery_failed")
                book.resume(data)
                streak=0
                if completed%60==0:
                    book=TrialBook(service.client,720)
            elif completed%60==0:
                if preflight(job,False) is None:
                    return finish("preflight")
                book=TrialBook(service.client,720)
            if not check():
                return finish("environment")
            with book:
                row,halt=position(job,group[job["id"]],service,docs,memory,book,started)
            append(records,row)
            calls,cost=_charge(row["events"])
            total+=calls
            spent+=cost
            completed+=1
            if completed%10==0 or halt or row["technical"]:
                print("POSITION",completed,"CALLS",total,"FAULT",bool(row["technical"]),flush=True)
            if halt:
                return finish(halt)
            if not check():
                return finish("environment")
            streak=streak+1 if row["technical"] else 0
            if streak>=2 and not book.pause:
                book.suspend()
        return finish("complete")
