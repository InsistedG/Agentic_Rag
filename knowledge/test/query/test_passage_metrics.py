"""SC-588 / TEST-588 · 同表投影的准入、逐槽核算与原件独占。"""
from copy import deepcopy
from hashlib import sha256
import json

import pytest

from knowledge.evaluation import individual_benchmark as old, passage_benchmark as b


@pytest.fixture(scope="module")
def reference():
    return old.read(old.ROOT/"run-1","465a1c31b842afa24686223ea1a0ad0a122670c6137c9534f5ce5420c12574e0")


def build(row):
    """按照封存的位置构造合成排列，全部目标提至首位。只作为计分真值。"""
    base=row["slots"]
    after=deepcopy(base)
    changes=[]
    common=row["arm"]=="common"
    for prior,revised in zip(base,after,strict=True):
        _,n,k,m,*_=prior["counts"]
        _,target,position,owned_position,*_=prior["positions"]
        before=[j for j in range(1,n+1) if j!=target][:k-int(position is not None)]
        if position:
            before.insert(position-1,target)
        allowed=set(before)
        if position:
            missing=position-owned_position
            allowed.difference_update(before[:missing])
            allowed.difference_update(before[position:position+k-m-missing])
        else:
            allowed.difference_update(before[:k-m])
        if target:
            allowed.add(target)
        assert len(allowed.intersection(before))==m
        order=before.copy()
        pairs=[]
        action="common"
        visibility=None
        if target:
            visibility=dict(tokens=650,retained=412,phrase=False,line=False,extra=None)
        if not common:
            pairs=[target]
            visibility["extra"]=dict(tokens=24,retained=24,phrase=True,line=True)
            action="kept"
            if position!=1:
                if position:
                    action="promoted"
                    order.remove(target)
                else:
                    action="restored"
                    assert k<12
                    revised["counts"][2]+=1
                    revised["counts"][3]+=1
                order.insert(0,target)
                revised["positions"][2:]=[1,1,1,1]
                revised["signature"]=sha256(("new"+prior["signature"]).encode()).hexdigest()
        changes.append(dict(before=before,after=order,owned=sorted(allowed),pairs=pairs,action=action,input=visibility))
    return dict({k:v for k,v in row.items() if k!="slots"},ms=1200,extra_ms=0 if common else 80,
                base=deepcopy(base),protected=after,changes=changes)


@pytest.fixture(scope="module")
def good(reference):
    rows,meta=reference
    return [build(row) for row in rows],meta


@pytest.fixture(scope="module")
def group():
    return old.cases()


@pytest.fixture
def batch(good,reference,group,monkeypatch):
    monkeypatch.setattr(old,"cases",lambda:group)
    monkeypatch.setattr(b,"reference",lambda:reference[0],raising=False)
    return deepcopy(good)


def pick(rows,key="U09",arm="split"):
    return [row for row in rows if row["id"]==key and row["arm"]==arm]


def revert(row,slot):
    c=row["changes"][slot]
    c.update(action="empty",pairs=[],after=c["before"].copy())
    c["input"]["extra"]=None
    row["protected"][slot]=deepcopy(row["base"][slot])


def test_independent_gates(batch):
    """TEST-588 / SC-588 · 封存对照逐槽可追，工程完整性与两轮效果独立核算。"""
    rows,meta=batch
    old_copy=deepcopy(batch)
    result=b.evaluate(rows,meta)
    assert result["passed"] and result["eligible"] and result["stable"] and not result["drift"]
    assert result["recorded"]==132 and result["unknown"]==8 and result["errors"]==result["unexecuted"]==[]
    assert batch==old_copy and json.loads(json.dumps(result,allow_nan=False))==result
    for r in result["rounds"]:
        assert r["eligible"] and r["coverage"] and r["rank"] and r["u09"] and r["tokens"] and r["speed"]
        assert r["p95_ms"]==80 and r["pairs"]==72 and r["calls"]==72 and r["lost_owned"]==0
        assert r["base"]["original"]["split"]["hits"]==[12,12,11,11,11,11]
        assert r["protected"]["positions"]["U09"]["split"][0]==[12,12,1,1,1,1]
        assert r["protected"]["common"]==r["base"]["common"]
        for arm in ("whole","split"):
            assert len(r["new_phrases"][arm])==12 and "U09/1" in r["new_phrases"][arm]
            assert r["protected"]["original"][arm]["rank_mrr"]==1
            assert r["protected"]["transformed"][arm]["hits"]==[24]*6
            assert not r["lost"][arm]


@pytest.mark.parametrize("key",["U09","U09-swap","U09-order","R01","U04-order"])
@pytest.mark.parametrize("arm",["whole","split"])
@pytest.mark.parametrize("stage",[4,5])
def test_existing_visible_targets_cannot_disappear(batch,key,arm,stage):
    rows,meta=batch
    index=0 if key.endswith("-swap") else 1
    for row in pick(rows,key,arm):
        assert row["base"][index]["positions"][stage] is not None
        row["protected"][index]["positions"][stage]=None
        row["protected"][index]["signature"]="a"*64
    r=b.evaluate(rows,meta)
    assert r["passed"] and not r["eligible"]
    for trial in r["rounds"]:
        assert not trial["coverage"] and f"{key}/{index+1}" in trial["lost"][arm]


@pytest.mark.parametrize("arm",["whole","split"])
@pytest.mark.parametrize("restored",[0,1,2,3,4,11])
@pytest.mark.parametrize("skip_critical",[False,True])
def test_count_only_new_original_phrases_in_each_mode(batch,arm,restored,skip_critical):
    rows,meta=batch
    for repeat in (1,2):
        ordered=sorted(((row["id"],j,change) for row in rows if row["repeat"]==repeat and row["arm"]==arm
                        and len(row["id"])==3 for j,change in enumerate(row["changes"])),
                       key=lambda t:(t[:2]!=("U09",0),t[0],t[1]))
        for i,(_,_,c) in enumerate(ordered):
            if i>=restored or skip_critical and not i:
                c["input"].update(phrase=True,line=False)
    r=b.evaluate(rows,meta)
    assert r["passed"] and r["eligible"]==(restored>=3 and not skip_critical)
    assert all(t["tokens"]==r["eligible"] for t in r["rounds"])


@pytest.mark.parametrize("ms",[799,800,800.001,850])
@pytest.mark.parametrize("repeat",[1,2])
@pytest.mark.parametrize("outliers",[1,2,3])
def test_cost_is_nearest_rank_per_round_and_36_positions(batch,ms,repeat,outliers):
    rows,meta=batch
    for row in [r for r in rows if r["arm"]!="common" and r["repeat"]==repeat][:outliers]:
        row["extra_ms"]=ms
    result=b.evaluate(rows,meta)
    assert result["passed"] and result["eligible"]==(outliers==1 or ms<=800)
    assert result["rounds"][repeat-1]["p95_ms"]==(80 if outliers==1 else ms)
    assert result["rounds"][2-repeat]["p95_ms"]==80


@pytest.mark.parametrize("arm",["whole","split"])
def test_recall_or_rank_in_one_mode_cannot_mask_regression_in_other(batch,arm):
    rows,meta=batch
    for row in rows:
        if row["arm"]==arm and len(row["id"])==3:
            for j,c in enumerate(row["changes"]):
                if row["base"][j]["positions"][2]==1:
                    winner=next(v for v in c["before"][1:] if v in c["owned"])
                    c["pairs"]=sorted([*c["pairs"],winner])
                    c["after"]=[winner]+[x for x in c["before"] if x!=winner]
                    c["action"]="promoted"
                    row["protected"][j]["positions"][2:4]=[2,2]
                    row["protected"][j]["signature"]="f"*64
    result=b.evaluate(rows,meta)
    assert result["passed"] and not result["eligible"]
    assert all(t["coverage"] and not t["rank"] for t in result["rounds"])


@pytest.mark.parametrize("n",[0,16,50,65,66,78,131])
def test_stop_keeps_denominators(batch,n):
    rows,meta=batch
    meta["stop"]="ranking"
    rows[n].update(state="ranking",base=[],protected=[],changes=[],extra_ms=0)
    r=b.evaluate(rows[:n+1],meta)
    assert r["errors"]==[n+1] and r["unexecuted"]==list(range(n+2,133))
    assert not r["passed"] and not r["eligible"] and not r["rounds"]


@pytest.mark.parametrize("field",["ms","extra_ms","budget_ms"])
@pytest.mark.parametrize("value",[True,None,0,-1,"3",float("nan"),float("inf"),25000,25001])
def test_timing_integrity(batch,field,value):
    rows,meta=batch
    rows[0][field]=value
    if field=="budget_ms" and value==25000:
        rows[0]["ms"]=25000
    assert b.evaluate(rows,meta)["errors"]==[1]


@pytest.mark.parametrize("fault",["old","new","label","repeat","slot","arm","base_first","new_first","raw",
                                  "identity","loss","permutation","double","foreign","missing","index","no_score",
                                  "score","reused","mismatch","extra","common","common_ms","action","duplicate",
                                  "unowned","clipped","too_many","offset","partial","boolean","proof","truncated",
                                  "not_counted","nonexistent","no_source","missing_extra","invalid_extra","extra_line"])
def test_refuse_bad_rows_and_preserve_history(batch,fault):
    rows,meta=batch
    row=rows[0]
    oldslot=row["base"][0]
    new=row["protected"][0]
    proof=row["changes"][0]
    inp=proof["input"]
    if fault=="old":oldslot["signature"]="0"*64
    if fault=="new":new["signature"]="bad"
    if fault=="label":row["id"]="R02"
    if fault=="repeat":row["repeat"]=True
    if fault=="slot":new["slot"]=True
    if fault=="arm":row["arm"]="split"
    if fault=="base_first":oldslot["positions"][0]+=1
    if fault=="new_first":new["positions"][1]+=1
    if fault=="raw":new["counts"][0]=17
    if fault=="identity":row["position"]=False
    if fault=="loss":proof["after"].pop()
    if fault=="permutation":proof["after"][-2:]=proof["after"][-2:][::-1]
    if fault=="double":proof["before"]+=[1]
    if fault=="foreign":proof["after"][0]=17
    if fault=="missing":row["changes"].pop()
    if fault=="index":proof["owned"][0]=True
    if fault=="no_score":proof["pairs"]=[]
    if fault=="score":proof["pairs"]=[0]
    if fault=="reused":proof["pairs"]*=2
    if fault=="mismatch":new["positions"][2]=3
    if fault=="extra":proof["secret"]="invalid"
    if fault in ("common","common_ms"):
        row=pick(rows,"U06","common")[0]
        if fault=="common":row["protected"][0]["signature"]="a"*64
        else:row["extra_ms"]=1
    if fault=="action":proof["action"]="restored"
    if fault=="duplicate":proof["owned"]*=2
    if fault=="unowned":proof["owned"].pop(0)
    if fault=="clipped":inp["retained"]=510
    if fault=="too_many":inp["retained"]=inp["tokens"]+1
    if fault=="offset":inp["retained"]=112
    if fault=="partial":inp["line"]=True
    if fault=="boolean":inp["phrase"]=0
    if fault=="proof":inp["text"]="invalid"
    if fault=="truncated":inp["retained"]=True
    if fault=="not_counted":inp["tokens"]=inp["retained"]
    if fault=="nonexistent":row=pick(rows,"R16","common")[0];row["changes"][0]["input"]=inp
    if fault=="no_source":proof["input"]=None
    if fault=="missing_extra":inp["extra"]=None
    if fault=="invalid_extra":inp["extra"]["retained"]=0
    if fault=="extra_line":inp["extra"]["phrase"]=False
    result=b.evaluate(rows,meta)
    assert result["errors"]==[row["position"] if row["position"] else 1]
    assert not result["passed"] and not result["eligible"]


@pytest.mark.parametrize("field",["input","signature","pairs"])
def test_stability_stricter_than_counts(batch,field):
    rows,meta=batch
    row=rows[0]
    if field=="input":row["changes"][0]["input"]["tokens"]+=1
    if field=="signature":row["protected"][0]["signature"]="9"*64
    if field=="pairs":
        c=row["changes"][0]
        c["pairs"].append(next(x for x in c["owned"] if x not in c["pairs"]))
    r=b.evaluate(rows,meta)
    assert not r["passed"] and r["drift"]==[1] and not r["errors"]


@pytest.mark.parametrize("key",["before","after","calls","model","startup_ms","closed","stop","runtime","extra"])
def test_runtime_integrity(batch,key):
    rows,meta=batch
    meta[key]=False
    r=b.evaluate(rows,meta)
    assert not r["passed"] and not r["valid_meta"] and not r["eligible"]


def test_real_anchor(reference,monkeypatch):
    assert b.reference()==reference[0]
    assert set(old.FILES)<=set(b.FILES)
    assert {"test/live_phase21_probe.py","services/independent_manual.py","services/passage_agent.py",
            "services/passage_rank.py","evaluation/passage_benchmark.py","evaluation/passage_tokens.py"}<=set(b.FILES)
    for key in ("ORIGINAL","STAMP"):
        with monkeypatch.context() as m:
            m.setattr(b,key,"0"*64)
            with pytest.raises(ValueError):b.reference()


@pytest.fixture
def folder(monkeypatch,tmp_path,batch):
    root=tmp_path.resolve()/"report"
    monkeypatch.setattr(b,"ROOT",root)
    monkeypatch.setattr(b,"FILES",("evaluation/passage_tokens.py","services/passage_rank.py"))
    b.freeze()
    return root


def save(dest,rows,meta):
    with (dest/"rows.jsonl").open("xb") as sink:
        for row in rows:old.previous.append(sink,row)
    b.finalize(dest,meta)
    return b.seal(dest)


def test_freeze_and_reserve_once(folder,batch,monkeypatch):
    protocol=json.loads((folder/"protocol.json").read_bytes())
    assert protocol["profile"]==b.passage_tokens.PROFILE and len(protocol["positions"])==132
    assert protocol["original"]==b.ORIGINAL and protocol["stamp"]==b.STAMP
    assert protocol["gates"]["added_p95_ms"]==800 and protocol["gates"]["minimum_visible"]==3
    with pytest.raises(FileExistsError):b.freeze()
    with b.reserve() as dest:
        with pytest.raises(ValueError):
            with b.reserve():pytest.fail("concurrent trial")
        stamp=save(dest,*batch)
    assert b.replay(dest,stamp)["eligible"]
    for previous in (None,stamp,"0"*64):
        with pytest.raises(ValueError):
            with b.reserve(previous=previous):pytest.fail("replaced evidence")
    assert not (folder/".active").exists()
    monkeypatch.setattr(b,"FILES",b.FILES[:1])
    with pytest.raises(ValueError):b.read(dest,stamp)


@pytest.mark.parametrize("fault",["blank","digest","manifest","duplicate","protocol","unbound","foreign",
                                  "rows","record","content","raw","folder","crlf","meta"])
def test_replay_refuses_unsealed_material(folder,batch,fault):
    with b.reserve() as dest:
        stamp=save(dest,*batch)
    records,manifest=dest/"rows.jsonl",dest/"manifest.json"
    entry=json.loads(manifest.read_bytes())
    if fault=="blank":records.write_bytes(records.read_bytes()+b"\n")
    if fault=="digest":stamp="0"*64
    if fault=="manifest":manifest.write_bytes(b"null\n")
    if fault=="protocol":(folder/"protocol.json").write_bytes(b"{}\n")
    if fault=="foreign":(dest/"raw").write_text("unapproved")
    if fault=="rows":records.unlink()
    if fault=="content":records.write_bytes(records.read_bytes().replace(b'"ms":1200',b'"ms":1100'))
    if fault=="folder":dest=dest.parent
    if fault=="crlf":
        records.write_bytes(records.read_bytes().replace(b"\n",b"\r\n"))
        assert b.replay(dest,stamp)["passed"]
        return
    if fault in ("unbound","duplicate","record","raw","meta"):
        if fault=="unbound":entry["protocol"]="1"*64
        if fault=="record":entry["raw"]="unsafe"
        if fault=="meta":entry["meta"]["calls"]=1
        if fault=="raw":entry["rows"]="2"*64
        if fault=="duplicate":
            data=records.read_bytes().replace(b'{"arm":',b'{"arm":"other","arm":',1)
            records.write_bytes(data)
            entry["rows"]=sha256(data).hexdigest()
        manifest.write_bytes(b.canonical(entry))
        stamp=b.seal(dest)
    if fault=="meta":
        assert not b.replay(dest,stamp)["passed"]
        return
    with pytest.raises((ValueError,FileNotFoundError)):b.replay(dest,stamp)


@pytest.mark.parametrize("fault",["cause","unknown","no_error","early","before","startup","connection","extra",
                                  "bad","empty","closure","dual","after","cost","incomplete","loss","rejected"])
def test_exactly_one_independently_reviewed_retry(folder,batch,fault):
    rows,meta=batch
    meta["stop"]="encoding"
    rows[2].update(state="encoding",base=[],protected=[],changes=[],extra_ms=0)
    first=rows[:3]
    if fault=="unknown":meta["stop"]="looks_wrong"
    if fault=="no_error":first=rows[:2]
    if fault=="empty":first=[]
    if fault=="early":meta["stop"]="ranking"
    if fault in ("before","startup","connection"):
        first=[]
        meta["stop"]=fault
        if fault!="connection":meta.update(runtime=None,closed=False,startup_ms=None)
        if fault=="before":meta.update(before=None,after=None)
    if fault=="extra":meta["notes"]="unsafe"
    if fault=="bad":rows[0]["position"]=3
    if fault=="closure":meta["closed"]=False
    if fault=="dual":first=rows[:4]
    if fault=="cost":meta["calls"]=True
    if fault=="incomplete":meta["after"]=None
    if fault=="loss":rows[2]["base"]=rows[0]["base"]
    if fault in ("after","rejected"):
        rows[2]=dict(deepcopy(rows[-3]),position=3,repeat=1)
        first=rows
        if fault=="after":meta.update(stop="after",after=None)
        else:
            meta.update(stop="complete")
            for row in pick(rows):
                revert(row,0)
    with b.reserve() as dest:
        stamp=save(dest,first,meta)
    if fault in ("cause","before","startup","connection","after"):
        with b.reserve(previous=stamp) as second:
            assert second==folder/"run-2"
        assert b.seal(dest)==stamp
    with pytest.raises(ValueError):
        with b.reserve(previous=stamp):pytest.fail("unexpected retry")
    assert not (folder/".active").exists()


@pytest.mark.parametrize("name,index",[("U09",0),("U09-swap",1),("U09-order",0)])
def test_unrecovered_baseline_gap_is_not_new_loss(batch,name,index):
    rows,meta=batch
    for row in pick(rows,name):
        revert(row,index)
    result=b.evaluate(rows,meta)
    assert result["passed"] and not result["eligible"]
    for r in result["rounds"]:
        assert not r["lost"]["split"] and not r["u09"] and not r["coverage"]


@pytest.mark.parametrize("count",[1,6,11,12])
@pytest.mark.parametrize("bad",["missing","wrong_slot","full","valid","multiple","owner"])
def test_restore_only_last_unowned_position(count,bad):
    before=list(range(1,count+1))
    owned=set(before)-{1,count}
    owned.add(16)
    after=[16]+before[:min(11,count)]
    if bad=="missing":after.pop()
    if bad=="wrong_slot":after[0]=15
    if bad=="full":owned.update(before)
    if bad=="multiple":after.insert(1,15)
    if bad=="owner":owned.discard(16)
    prior=dict(positions=[16,16,None,None,None,None],counts=[16,16,count,len(owned.intersection(before)),5,5],
               signature="a"*64)
    new=dict(positions=[16,16,1,1,1,1],counts=[16,16,len(after),len(owned.intersection(after)),5,5],
             signature="b"*64)
    change=dict(before=before,after=after,owned=sorted(owned),pairs=[16],action="restored",
                input=dict(tokens=600,retained=456,phrase=False,line=False,
                           extra=dict(tokens=30,retained=30,phrase=True,line=True)))
    assert b._change_ok(change,prior,new,False)==(bad=="valid" or bad=="full" and count<12)
