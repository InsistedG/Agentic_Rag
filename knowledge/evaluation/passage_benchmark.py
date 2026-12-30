"""Phase 21 · 逐位置回查原始排名和同表提序，单独判定工程完整性与候选效果。"""
from contextlib import contextmanager
from math import ceil

from . import individual_benchmark as old, passage_tokens


ROOT=old.ROOT.with_name("phase21")
ORIGINAL="95c86e5a718d96eafb8e8c8548e330d48a433da770fdc19a4ca38287f13e9a6c"
STAMP="465a1c31b842afa24686223ea1a0ad0a122670c6137c9534f5ce5420c12574e0"
FILES=old.FILES+(
    "services/independent_manual.py","services/passage_rank.py","services/passage_agent.py",
    "evaluation/passage_tokens.py","evaluation/passage_benchmark.py","test/live_phase21_probe.py",
)
FAILURES=(*old.FAILURES,"protection","encoding","comparison")
canonical=old.canonical
_require=old._require
_local=old._local
_bytes=old._bytes
_digest=old._digest
_positive=old.previous._positive


def reference():
    _require(old.check()==ORIGINAL)
    rows,meta=old.read(old.ROOT/"run-1",STAMP)
    _require(old.evaluate(rows,meta)["passed"])
    return rows


def protocol():
    reference()
    group=old.cases()
    return dict(version=1,original=ORIGINAL,stamp=STAMP,profile=passage_tokens.PROFILE,
                inputs={key:_digest(canonical(c)) for key,c in group.items()},positions=old._schedule(group),
                files={name:_digest(_bytes(old.BASE/name)) for name in FILES},
                snapshot=old.previous.SNAPSHOT,products=30,originals=660,calls=0,
                gates=dict(technical=0,stable=True,original=12,transformed=24,lost=0,minimum_visible=3,
                           critical="U09/1",added_p95_ms=800,rank="no_loss_and_one_improvement",
                           per_slot=16,max_batches=1,max_promotions=1))


def freeze():
    raw=canonical(protocol())
    _local(ROOT).mkdir(parents=True,exist_ok=True)
    with _local(ROOT/"protocol.json").open("xb") as out:
        out.write(raw)


def check():
    raw=_bytes(ROOT/"protocol.json")
    _require(raw==canonical(protocol()))
    return _digest(raw)


def seal(folder):
    _require(folder in (ROOT/"run-1",ROOT/"run-2") and _local(folder).is_dir())
    paths=sorted(folder.iterdir())
    _require([p.name for p in paths]==["manifest.json","rows.jsonl"])
    return _digest(canonical({p.name:_digest(_bytes(p)) for p in paths}))


def finalize(folder,meta):
    _require(folder in (ROOT/"run-1",ROOT/"run-2"))
    data=dict(meta=meta,protocol=check(),rows=_digest(_bytes(folder/"rows.jsonl")))
    with _local(folder/"manifest.json").open("xb") as sink:
        sink.write(canonical(data))


def read(folder,expected):
    _require(old.previous._signature(expected) and seal(folder)==expected)
    manifest=old.previous._load(_bytes(folder/"manifest.json"))
    raw=_bytes(folder/"rows.jsonl")
    _require(type(manifest) is dict and manifest.keys()=={"rows","protocol","meta"}
             and manifest["protocol"]==check() and manifest["rows"]==_digest(raw) and seal(folder)==expected)
    return [old.previous._load(line) for line in raw.splitlines(keepends=True)],manifest["meta"]


def replay(folder,expected):
    return evaluate(*read(folder,expected))


@contextmanager
def reserve(*,previous=None):
    binding=check()
    lock=_local(ROOT/".active")
    try:
        lock.open("xb").close()
    except FileExistsError:
        raise ValueError("active_trial") from None
    try:
        first,second=(_local(ROOT/name) for name in ("run-1","run-2"))
        _require(not second.exists())
        dest=first
        if first.exists():
            _require(_technical_stop(*read(first,previous)) and binding==check())
            dest=second
        else:
            _require(previous is None)
        dest.mkdir()
        yield dest
    finally:
        lock.unlink()


def _tokens(info,primary):
    if (type(info) is not dict or info.keys()!=({"tokens","retained","phrase","line"} |
                                              ({"extra"} if primary else set()))):
        return False
    n,k=info["tokens"],info["retained"]
    return (type(n) is type(k) is int and 0<n<=1048576 and min(124,n)<=k<=min(507,n)
            and type(info["phrase"]) is type(info["line"]) is bool and (not info["line"] or info["phrase"])
            and (not primary or k<n or info["line"]))


def _indices(values,limit):
    return (type(values) is list and len(values)<=limit and all(type(i) is int and 1<=i<=limit for i in values)
            and len(set(values))==len(values))


def _ranked(slot,order,owned):
    target=slot["positions"][1]
    confirmed=[i for i in order if i in owned]
    ranks=[s.index(target)+1 if target in s else None for s in (order,confirmed)]
    return slot["counts"][2:4]==[len(order),len(confirmed)] and slot["positions"][2:4]==ranks


def _transition(action,before,after,owned,pairs,common):
    if common:
        return action=="common" and not pairs and before==after
    if not pairs:
        return action in ("short","empty") and before==after
    if action=="tie":
        return len(pairs)>=2 and before==after
    if action=="full":
        return len(before)==12 and set(before)<=owned and bool(set(pairs)-set(before)) and before==after
    winner=after[0]
    if winner not in pairs:
        return False
    if winner in before:
        expected="kept" if winner==before[0] else "promoted"
        return action==expected and after==[winner]+[i for i in before if i!=winner]
    if action!="restored":
        return False
    rest=before.copy()
    if len(rest)==12:
        remove=next((i for i in reversed(rest) if i not in owned),None)
        if remove is None:
            return False
        rest.remove(remove)
    return after==[winner,*rest]


def _change_ok(change,base,new,common):
    """按融合位置重建集合和有序列表。只看数量不能排除同数替换。"""
    if (type(change) is not dict or change.keys()!={"action","before","after","owned","pairs","input"}
            or base["positions"][:2]!=new["positions"][:2] or base["counts"][:2]!=new["counts"][:2]
            or (common and base!=new)):
        return False
    n=base["counts"][1]
    if not all(_indices(change[k],n) for k in ("before","after","owned","pairs")):
        return False
    before,after,pairs=change["before"],change["after"],change["pairs"]
    owned=set(change["owned"])
    target=base["positions"][1]
    if (change["owned"]!=sorted(owned) or pairs!=sorted(pairs) or not set(pairs)<=owned
            or not (set(before)&owned)<=set(after) or not _ranked(base,before,owned)
            or not _ranked(new,after,owned) or (before!=after and base["signature"]==new["signature"])
            or not _transition(change["action"],before,after,owned,pairs,common)):
        return False
    info=change["input"]
    if target is None:
        return info is None
    return (target in owned and _tokens(info,True)
            and (_tokens(info["extra"],False) if target in pairs else info["extra"] is None))


def _identity(row,ref):
    return (type(row) is dict and row.keys()=={"id","arm","position","repeat","state","ms","budget_ms",
                                              "extra_ms","base","protected","changes"}
            and all(type(row[k]) is type(ref[k]) and row[k]==ref[k] for k in ("id","arm","position","repeat")))


def row_ok(row,ref,case):
    if not _identity(row,ref):
        return False
    common=row["arm"]=="common"
    budget,time,extra=row["budget_ms"],row["ms"],row["extra_ms"]
    if (row["state"]!="ok" or not _positive(budget,25000) or not _positive(time,budget) or time>=budget
            or not (type(extra) is int and extra==0 if common else _positive(extra,time) and extra<time)
            or not all(type(row[k]) is list and len(row[k])==len(case["items"])
                       for k in ("base","protected","changes")) or row["base"]!=ref["slots"]):
        return False
    return all(old._slot_ok(base,i,case) and old._slot_ok(new,i,case) and _change_ok(change,base,new,common)
               for i,(base,new,change) in enumerate(zip(row["base"],row["protected"],row["changes"],strict=True),1))


def _view(rows,group,key):
    # 第 20 期的比较对象是两种文本，本期只复用它的逐槽统计，验收判据独立。
    result=old._round([dict(r,slots=r[key]) for r in rows],group)
    return {k:result[k] for k in ("common","original","transformed","positions")}


def _round(rows,group):
    base,new=(_view(rows,group,k) for k in ("base","protected"))
    paired=[r for r in rows if r["arm"]!="common"]
    costs=sorted(r["extra_ms"] for r in paired)
    _require(len(costs)==36)
    p95=costs[ceil(.95*len(costs))-1]
    arms=("whole","split")
    restored={k:[] for k in arms}
    lost={k:[] for k in arms}
    calls=pairs=lost_owned=0
    for row in paired:
        arm,key=row["arm"],row["id"]
        for i,(a,z,c) in enumerate(zip(row["base"],row["protected"],row["changes"],strict=True),1):
            label=f"{key}/{i}"
            info=c["input"]
            calls+=bool(c["pairs"])
            pairs+=len(c["pairs"])
            lost_owned+=len((set(c["before"]) & set(c["owned"]))-set(c["after"]))
            if any(a["positions"][s] and not z["positions"][s] for s in (4,5)):
                lost[arm].append(label)
            if len(key)==3 and info and not info["phrase"] and info["extra"] and info["extra"]["phrase"]:
                restored[arm].append(label)
    keys=[r["id"] for r in paired if len(r["id"])==3 and r["arm"]=="whole"]
    def mrr(view,arm):
        return old._mrr([p for key in keys for p in view["positions"][key][arm]])
    differences=[mrr(new,a)-mrr(base,a) for a in arms]
    rank=min(differences)>=0 and max(differences)>0
    tokens=all("U09/1" in restored[a] and len(restored[a])>=3 for a in arms)
    coverage=all(new["original"][a]["hits"][5]==12 and new["transformed"][a]["hits"][5]==24
                 and not lost[a] for a in arms)
    u09=all(p[5] for k in ("U09","U09-order","U09-swap") for a in arms for p in new["positions"][k][a])
    return dict(base=base,protected=new,p95_ms=p95,calls=calls,pairs=pairs,lost_owned=lost_owned,
                new_phrases={k:sorted(v) for k,v in restored.items()},lost={k:sorted(v) for k,v in lost.items()},
                rank=rank,tokens=tokens,u09=u09,speed=p95<=800,coverage=coverage,
                eligible=coverage and rank and tokens and u09 and p95<=800 and not lost_owned)


def evaluate(rows,meta):
    _require(type(rows) is list and len(rows)<=132 and type(meta) is dict)
    group=old.cases()
    ref=reference()
    errors=[n+1 for n,row in enumerate(rows) if not row_ok(row,ref[n],group[ref[n]["id"]])]
    complete=len(rows)==132 and not errors
    drift=[i+1 for i in range(66) if any(rows[i][k]!=rows[-1-i][k] for k in ("protected","changes"))] if complete else []
    stable=complete and not drift
    valid=old._meta_ok(meta)
    passed=stable and valid
    rounds=[_round(rows[:66],group),_round(rows[66:],group)] if complete else []
    return dict(passed=passed,eligible=passed and all(r["eligible"] for r in rounds),stable=stable,drift=drift,
                recorded=len(rows),errors=errors,unexecuted=list(range(len(rows)+1,133)),valid_meta=valid,
                unknown=sum(not c["gold"] for c in group.values()),rounds=rounds)


def _technical_stop(rows,meta):
    if type(meta) is not dict or type(rows) is not list or len(rows)>132:
        return False
    stop=meta.get("stop")
    if not rows and stop in ("before","startup","connection"):
        return old._technical_stop([],meta)
    if not old._meta_ok(dict(meta,stop="complete",after=old.previous.SNAPSHOT)):
        return False
    if stop=="after":
        return meta["after"] is None and len(rows)==132 and evaluate(rows,meta)["stable"]
    if stop not in FAILURES or not rows or meta["after"]!=old.previous.SNAPSHOT:
        return False
    row=rows[-1]
    return (_identity(row,reference()[len(rows)-1]) and row["state"]==stop
            and row["base"]==row["protected"]==row["changes"]==[] and type(row["extra_ms"]) is int
            and row["extra_ms"]==0 and _positive(row["ms"],120000) and _positive(row["budget_ms"],25000)
            and evaluate(rows,meta)["errors"]==[len(rows)])
