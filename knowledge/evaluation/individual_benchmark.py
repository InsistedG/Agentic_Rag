"""Phase 20 · 固定问题、等价变换和两轮只读检索。原文及金标不进入工具调用。"""
from contextlib import contextmanager
from fractions import Fraction
from hashlib import sha256
import json
from math import ceil
from pathlib import Path

from knowledge.services.individual_query import split_questions
from . import bge_reliability as previous, inference_cases, trial_cases


ROOT = previous.ROOT.with_name("phase20")
BASE = previous.BASE
FILES = previous.FILES + (
    "evaluation/data/live_manual_v4.json","evaluation/individual_benchmark.py","test/live_phase20_probe.py",
    "services/individual_query.py","services/precision_review.py","services/precision_time.py",
    "services/precision_scope.py","services/clause_policy.py","services/constraint_rules.py",
    "services/constraint_values.py","services/live_decisions.py","services/live_scope.py",
    "processor/query_process/agent/routing.py","processor/query_process/agent/context.py",
    "processor/query_process/agent/controller.py","processor/query_process/agent/model.py",
    "processor/query_process/agent/answer.py","processor/query_process/agent/telemetry.py",
    "processor/query_process/retrieval/merge.py","processor/query_process/state.py",
    "evaluation/split_audit.py","evaluation/agent_benchmark.py","evaluation/live_benchmark.py",
    "evaluation/decision_benchmark.py","evaluation/constraint_benchmark.py","evaluation/bound_cases.py",
    "evaluation/clause_benchmark.py","services/live_health.py","services/clause_limits.py",
    "services/clause_review.py","services/constraint_review.py","tools/model_response.py",
)
canonical = previous._json
_local = previous._local
_require = previous._require


def blind(case):
    return dict(items=case["items"].copy(), question=case["question"])


def cases():
    group = {}
    originals = [case for source in (inference_cases,trial_cases) for case in source.load_cases()[:18]]
    for case in originals:
        group[case["id"]] = case
    for c in originals:
        parts = split_questions(c["question"])
        if not parts or len(c["items"]) != 2:
            continue
        _require(len(c["gold"]) == 2)
        for kind in ("order","swap"):
            key = c["id"]+"-"+kind
            variant = dict(id=key,expected=c["expected"])
            if kind=="order":
                variant["question"] = "第二款"+parts[1]+"第一款"+parts[0]
            else:
                variant["question"] = "第一款"+parts[1]+"第二款"+parts[0]
            for name in ("items","gold","phrases","directions"):
                variant[name] = c[name][::-1] if kind=="swap" else c[name].copy()
            group[key] = variant
    _require(len(originals)==36 and len(group)==48 and sum(len(c["gold"]) for c in originals)==36)
    return group


def _schedule(group):
    first = []
    paired = 0
    for key,c in group.items():
        if len(c["items"])==2 and split_questions(c["question"]):
            arms = ("whole","split") if paired%2==0 else ("split","whole")
            paired += 1
        else:
            arms = ("common",)
        first.extend((key,arm) for arm in arms)
    _require(len(first)==66 and paired==18)
    return first+first[::-1]


def schedule():
    return _schedule(cases())


def _digest(raw):
    return sha256(raw).hexdigest()


def _bytes(path):
    return _local(path).read_bytes().replace(b"\r\n",b"\n")


def protocol():
    group = cases()
    return dict(version=1, files={name:_digest(_bytes(BASE/name)) for name in FILES},
                sources=[inference_cases.FINGERPRINT,trial_cases.SAMPLES],
                inputs={key:_digest(canonical(c)) for key,c in group.items()}, positions=_schedule(group),
                snapshot=previous.SNAPSHOT, calls=0, targets=36, paired=18, originals=660, products=30,
                gates=dict(original=12,transformed=24,lost=0,stable=True,p95_ratio=1.25,p95_margin_ms=200,
                           improvement="focused_count_or_original_rank_mrr", technical=0))


def freeze():
    raw = canonical(protocol())
    _local(ROOT).mkdir(parents=True,exist_ok=True)
    with _local(ROOT/"protocol.json").open("xb") as sink:
        sink.write(raw)


def check():
    raw = _bytes(ROOT/"protocol.json")
    _require(raw == canonical(protocol()))
    return _digest(raw)


def seal(folder):
    _require(folder in (ROOT/"run-1", ROOT/"run-2") and folder.is_dir())
    files = sorted(_local(folder).iterdir())
    _require([p.name for p in files] == ["manifest.json","rows.jsonl"])
    return _digest(canonical({p.name:_digest(_bytes(p)) for p in files}))


@contextmanager
def reserve(*, previous=None):
    binding = check()
    lock = _local(ROOT/".active")
    try:
        lock.open("xb").close()
    except FileExistsError:
        raise ValueError("active_trial") from None
    try:
        first,second = (_local(ROOT/name) for name in ("run-1","run-2"))
        _require(not second.exists())
        target = first
        if first.exists():
            rows, meta = read(first,previous)
            _require(_technical_stop(rows,meta) and binding==check())
            target = second
        else:
            _require(previous is None)
        target.mkdir()
        yield target
    finally:
        lock.unlink()


def _slot_ok(slot, number, case):
    if (type(slot) is not dict or slot.keys()!={"slot","signature","counts","positions"}
            or type(slot["slot"]) is not int or slot["slot"]!=number
            or not previous._signature(slot["signature"])):
        return False
    counts, positions = slot["counts"],slot["positions"]
    if (type(counts) is not list or type(positions) is not list or len(counts)!=6 or len(positions)!=6
            or not all(type(v) is int and v>0 for v in counts)
            or not all(v is None or type(v) is int and 1<=v<=counts[i] for i,v in enumerate(positions))):
        return False
    raw,fused,ranked,owned,base,focused = counts
    if not (owned<=ranked<=fused<=raw<=16 and ranked<=12 and max(base,focused)<=9700//len(case["items"])//39):
        return False
    if not case["gold"]:
        return not any(positions)
    # 两份窗口是并列投影，普通窗口未命中不代表聚焦窗口未命中。
    return all(positions[i] is None or positions[j] is not None
               for i,j in ((1,0),(2,1),(3,2),(4,3),(5,3)))


def _identity(row,n,case,arm):
    return (type(row) is dict and row.keys()=={
                "position","id","repeat","arm","state","ms","budget_ms","slots"}
            and type(row["position"]) is int and row["position"]==n
            and type(row["repeat"]) is int and row["repeat"]==1+(n>66)
            and row["arm"]==arm and row["id"]==case["id"])


def _row_ok(row,n,case,arm):
    return (_identity(row,n,case,arm) and row["state"]=="ok"
            and previous._positive(row["budget_ms"],25000)
            and previous._positive(row["ms"],row["budget_ms"]) and row["ms"]<row["budget_ms"]
            and type(row["slots"]) is list and len(row["slots"])==len(case["items"])
            and all(_slot_ok(slot,i,case) for i,slot in enumerate(row["slots"],1)))


def ready(runtime):
    return (runtime==dict(state="ready",generation=1,failures=0,rebuilds=0)
            and all(type(runtime[k]) is int for k in ("generation","failures","rebuilds")))


def _meta_ok(meta):
    return (meta.keys()=={"before","after","calls","model","startup_ms","closed","stop","runtime"}
            and meta["before"]==meta["after"]==previous.SNAPSHOT
            and all(type(meta[key]["original"]) is int for key in ("before","after"))
            and meta["model"] is None and type(meta["calls"]) is int and meta["calls"]==0
            and meta["stop"]=="complete" and meta["closed"] is True and ready(meta["runtime"])
            and previous._positive(meta["startup_ms"],120000))


def _mrr(slots):
    return sum((Fraction(1,p[2]) for p in slots if p[2]),Fraction(0))/len(slots)


def _stats(questions):
    slots = [p for question in questions for p in question]
    hits = [sum(p[i] is not None for p in slots) for i in range(6)]
    complete = [sum(all(p[i] is not None for p in q) for q in questions) for i in range(6)]
    return dict(questions=len(questions),targets=len(slots),hits=hits,complete=complete,rank_mrr=float(_mrr(slots)))


def _compare(positions,keys):
    result,visible = {},{}
    for arm in ("whole","split"):
        result[arm] = _stats([positions[key][arm] for key in keys])
        visible[arm] = {f"{key}/{i}" for key in keys for i,p in enumerate(positions[key][arm],1) if p[5]}
    return dict(**result,lost=sorted(visible["whole"]-visible["split"]),
                gained=sorted(visible["split"]-visible["whole"]))


def _round(rows,group):
    positions,latency = {},{"whole":[],"split":[]}
    for row in rows:
        key,arm = row["id"],row["arm"]
        if arm!="common":
            latency[arm].append(row["ms"])
        if group[key]["gold"]:
            positions.setdefault(key,{})[arm] = [s["positions"].copy() for s in row["slots"]]
    common = _stats([arms["common"] for arms in positions.values() if "common" in arms])
    originals = sorted(k for k,v in positions.items() if "split" in v and len(k)==3)
    variants = sorted(k for k in positions if len(k)>3)
    original,transformed = _compare(positions,originals),_compare(positions,variants)
    _require(len(originals)==6 and len(variants)==12 and common["targets"]==24
             and all(len(v)==18 for v in latency.values()))
    p95 = {k:sorted(times)[ceil(.95*len(times))-1] for k,times in latency.items()}
    speed = p95["split"]<=p95["whole"]*1.25+200
    u09 = all(p[5] is not None for p in positions["U09"]["split"])
    whole,split = (_mrr([p for key in originals for p in positions[key][arm]]) for arm in ("whole","split"))
    improved = bool(original["gained"] or transformed["gained"] or split>whole)
    coverage = (original["split"]["hits"][5]==12 and transformed["split"]["hits"][5]==24
                and not original["lost"] and not transformed["lost"])
    return dict(original=original,transformed=transformed,common=common,positions=positions,
                p95_ms=p95,speed=speed,u09=u09,improved=improved,coverage=coverage,
                eligible=coverage and u09 and improved and speed)


def evaluate(rows,meta):
    """两轮分别判定。缺位、取证异常、输入漂移与证据未命中分开。"""
    _require(type(rows) is list and len(rows)<=132 and type(meta) is dict)
    group = cases()
    jobs = _schedule(group)
    errors = [n for n,row in enumerate(rows,1)
              if not _row_ok(row,n,group[jobs[n-1][0]],jobs[n-1][1])]
    complete = len(rows)==len(jobs) and not errors
    drift = [i+1 for i in range(66) if rows[i]["slots"]!=rows[-1-i]["slots"]] if complete else []
    stable = complete and not drift
    passed = stable and _meta_ok(meta)
    rounds = [_round(rows[:66],group),_round(rows[66:],group)] if complete else []
    return dict(passed=passed,eligible=passed and all(r["eligible"] for r in rounds),
                recorded=len(rows),errors=errors,unexecuted=list(range(len(rows)+1,len(jobs)+1)),
                stable=stable,drift=drift,valid_meta=_meta_ok(meta),
                unknown=sum(not c["gold"] for c in group.values()),rounds=rounds)


def finalize(folder,meta):
    _require(folder in (ROOT/"run-1",ROOT/"run-2"))
    record = dict(meta=meta,rows=_digest(_bytes(folder/"rows.jsonl")),protocol=check())
    with _local(folder/"manifest.json").open("xb") as sink:
        sink.write(canonical(record))


def read(folder,expected):
    """以验收登记的摘要复核文件清单、执行依赖和规范编码，拒绝重复键。"""
    _require(previous._signature(expected) and seal(folder)==expected)
    data = previous._load(_bytes(folder/"manifest.json"))
    raw = _bytes(folder/"rows.jsonl")
    _require(type(data) is dict and data.keys()=={"meta","rows","protocol"}
             and data["protocol"]==check() and data["rows"]==_digest(raw) and seal(folder)==expected)
    return [previous._load(line) for line in raw.splitlines(keepends=True)],data["meta"]


def replay(folder,expected):
    return evaluate(*read(folder,expected))


FAILURES = ("blocked","retrieval","ranking","ownership","window","timeout","scoring")


def _technical_stop(rows,meta):
    """只有首批确实停在已知技术边界才允许独立复验，一律不覆盖首批。"""
    if (type(meta) is not dict or meta.keys()!={"before","after","calls","model","startup_ms","closed",
                                               "stop","runtime"}
            or type(meta["calls"]) is not int or meta["calls"]!=0 or meta["model"] is not None):
        return False
    stop = meta["stop"]
    if stop in ("before","startup"):
        return (not rows and meta["runtime"] is None and meta["closed"] is False
                and meta["startup_ms"] is None and meta["before"]==meta["after"]
                and (meta["before"] is None if stop=="before" else meta["before"]==previous.SNAPSHOT))
    if not _meta_ok(dict(meta,stop="complete",after=previous.SNAPSHOT)):
        return False
    if stop=="after":
        return meta["after"] is None and len(rows)==132 and not evaluate(rows,meta)["errors"]
    if meta["after"]!=previous.SNAPSHOT:
        return False
    if stop=="connection":
        return not rows
    if stop not in FAILURES or not 1<=len(rows)<=132:
        return False
    n = len(rows)
    group = cases()
    key,arm = _schedule(group)[n-1]
    row = rows[-1]
    return (_identity(row,n,group[key],arm) and row["state"]==stop and row["slots"]==[]
            and previous._positive(row["ms"],120000) and previous._positive(row["budget_ms"],25000)
            and evaluate(rows,meta)["errors"]==[n])
