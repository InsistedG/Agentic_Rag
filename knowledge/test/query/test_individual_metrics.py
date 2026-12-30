"""SC-580 / TEST-580 · 复算完整性、位置、时延和候选晋级条件。"""
from copy import deepcopy
from hashlib import sha256
import json

import pytest

from knowledge.evaluation import individual_benchmark as bench


@pytest.fixture(scope="module")
def group():
    return bench.cases()


@pytest.fixture
def batch(group,monkeypatch):
    monkeypatch.setattr(bench,"cases",lambda:group)
    meta = dict(before=bench.previous.SNAPSHOT.copy(),after=bench.previous.SNAPSHOT.copy(),calls=0,
                model=None,startup_ms=321,closed=True,stop="complete",
                runtime=dict(state="ready",generation=1,failures=0,rebuilds=0))
    rows=[]
    for n,(key,arm) in enumerate(bench.schedule(),1):
        slots=[]
        for i in range(len(group[key]["items"])):
            pos=[4,3,1 if arm=="split" else 2,1,6,4] if group[key]["gold"] else [None]*6
            sig=sha256(f"{key}.{arm}.{i}".encode()).hexdigest()
            slots.append(dict(slot=i+1,counts=[10,9,7,6,8,7],positions=pos,signature=sig))
        rows.append(dict(position=n,id=key,arm=arm,repeat=1+(n>66),state="ok",ms=100,
                         budget_ms=25000,slots=slots))
    return rows,meta


def selected(rows,key="U09",arm="whole"):
    return [row for row in rows if row["id"]==key and row["arm"]==arm]


def test_engineering(batch):
    """TEST-580 / SC-580 · 相同命中且重排改善，在两轮均满足门槛。"""
    rows,meta=batch
    original=deepcopy(batch)
    result=bench.evaluate(rows,meta)
    assert result["passed"] and result["eligible"] and result["stable"]
    assert not result["errors"] and not result["unexecuted"]
    assert result["recorded"]==132 and result["unknown"]==8
    assert len(result["rounds"])==2
    for r in result["rounds"]:
        assert r["eligible"] and r["speed"] and r["u09"]
        assert r["p95_ms"]=={"whole":100,"split":100}
        assert r["common"]["targets"]==24 and r["common"]["questions"]==22
        assert r["common"]["complete"]==[22]*6
        for kind,total in (("original",12),("transformed",24)):
            comparison=r[kind]
            assert comparison["lost"]==[] and comparison["gained"]==[]
            for arm,mrr in (("whole",.5),("split",1)):
                metrics=comparison[arm]
                assert metrics["targets"]==total and metrics["questions"]==total//2
                assert metrics["hits"]==[total]*6 and metrics["complete"]==[total//2]*6
                assert metrics["rank_mrr"]==mrr
        assert r["positions"]["U06"]["common"]==[[4,3,2,1,6,4]]
        assert r["positions"]["U09"]["split"]==[[4,3,1,1,6,4]]*2
    assert original==batch and json.loads(json.dumps(result,allow_nan=False))==result


@pytest.mark.parametrize("stage",range(6))
@pytest.mark.parametrize("key", ["R01","U09","U09-order","R07-swap"])
def test_dropout_is_counted_at_its_real_stage(batch,stage,key):
    rows,meta=batch
    for row in selected(rows,key):
        p=row["slots"][0]["positions"]
        if stage==4:
            p[4]=None
        else:
            p[stage:]=[None]*(6-stage)
    result=bench.evaluate(rows,meta)
    assert result["passed"] and result["eligible"]
    for r in result["rounds"]:
        comp=r["original" if len(key)==3 else "transformed"]
        assert comp["gained"]==([] if stage==4 else [key+"/1"])
        assert not comp["lost"]
        for j in range(6):
            missing=j==stage or (j>stage and stage!=4)
            assert comp["whole"]["hits"][j]==comp["whole"]["targets"]-int(missing)
            assert comp["whole"]["complete"][j]==comp["whole"]["questions"]-int(missing)
        assert comp["whole"]["rank_mrr"]==pytest.approx(.5-(.5/comp["whole"]["targets"] if stage<=2 else 0))


@pytest.mark.parametrize("key", ["R01","U09","U09-order","R07-swap"])
@pytest.mark.parametrize("arm",["split","both"])
def test_no_promotion_if_missing_even_one_required_slot(batch,key,arm):
    rows,meta=batch
    for name in (("whole","split") if arm=="both" else ("split",)):
        for row in selected(rows,key,name):
            row["slots"][-1]["positions"][5]=None
    result=bench.evaluate(rows,meta)
    assert result["passed"] and not result["eligible"]
    for r in result["rounds"]:
        assert not r["eligible"] and r["u09"]==(key!="U09")
        assert r["original" if len(key)==3 else "transformed"]["lost"]==([key+"/2"] if arm=="split" else [])


@pytest.mark.parametrize("factor",["tie","focus","base","common","transform","time"])
def test_only_paired_focus_or_original_rank_can_justify_advancement(batch,factor):
    rows,meta=batch
    for row in rows:
        if row["arm"]=="split" and (factor!="transform" or len(row["id"])==3):
            row["slots"][0]["positions"][2]=row["slots"][1]["positions"][2]=2
        if row["arm"]=="whole" and factor in ("base","focus") and row["id"]=="U09":
            row["slots"][0]["positions"][4 if factor=="base" else 5]=None
        if factor=="time" and row["arm"]=="split": row["ms"]=20
        if factor=="common" and row["id"]=="U06": row["slots"][0]["positions"][5]=None
    result=bench.evaluate(rows,meta)
    assert result["passed"] and result["eligible"]==(factor=="focus")


@pytest.mark.parametrize("repeat", [1,2])
@pytest.mark.parametrize("ms", [324.999,325,325.001,500])
def test_p95_nearest_rank_only_on_18_pairs(batch,repeat,ms):
    rows,meta=batch
    selected(rows,"U08-order","split")[repeat-1]["ms"]=ms
    selected(rows,"U06","common")[0]["ms"]=20000
    result=bench.evaluate(rows,meta)
    assert result["passed"] and result["eligible"]==(ms<=325)
    assert result["rounds"][repeat-1]["p95_ms"]["split"]==ms
    assert result["rounds"][2-repeat]["speed"]


@pytest.mark.parametrize("n",[0,1,65,66,67,130,131])
def test_stop_does_not_become_a_wrong_answer(batch,n):
    rows,meta=batch
    meta["stop"]="retrieval"
    rows[n].update(state="retrieval",slots=[])
    result=bench.evaluate(rows[:n+1],meta)
    assert not result["passed"] and not result["eligible"] and not result["rounds"]
    assert result["errors"]==[n+1] and result["unexecuted"]==list(range(n+2,133))
    assert result["recorded"]==n+1


@pytest.mark.parametrize("mode",["extra","missing","empty","duplicate","reversed","unknown","label","repeat",
                                  "arm","unsigned","budget","nonfinite","changed","drift","contents","target"])
def test_integrity(batch,mode):
    rows,meta=batch
    if mode=="extra":
        with pytest.raises(ValueError): bench.evaluate(rows+rows[:1],meta)
        return
    if mode=="missing": rows.pop()
    if mode=="empty": rows.clear()
    if mode=="duplicate": rows[2]=rows[1]
    if mode=="reversed": rows.reverse()
    if mode=="unknown": selected(rows,"R15","common")[0]["slots"][0]["positions"][0]=1
    if mode=="label": rows[0]["id"]="R1"
    if mode=="repeat": rows[1]["repeat"]=True
    if mode=="arm": rows[0]["arm"]="split"
    if mode=="unsigned": rows[0]["position"]=True
    if mode=="budget": rows[3]["ms"]=rows[3]["budget_ms"]
    if mode=="nonfinite": rows[1]["ms"]=float("nan")
    if mode=="changed": rows[0]["slots"][0]["signature"]="f"*64
    if mode=="drift": rows[0]["slots"][0]["positions"][5]=None
    if mode=="contents": rows[4]["question"]="extra"
    if mode=="target": rows[3]["slots"]=[]
    result=bench.evaluate(rows,meta)
    assert not result["passed"] and not result["eligible"]
    if mode in ("drift","changed"): assert not result["stable"] and not result["errors"]
    if mode=="empty": assert result["unexecuted"]==list(range(1,133))


@pytest.mark.parametrize(("field","value"),[
    ("slot",True),("slot",2),("signature",""),("signature","g"*64),("signature",123),
    ("counts",[10,9,7,1,2,0]),("counts",[10,10,13,9,7,6]),("counts",[10,9,7,8,6,7]),
    ("counts",[17,9,7,7,6,6]),("counts",[10,11,7,6,5,6]),("counts",[10,9,7,6,5,800]),
    ("counts",[10,9,7,6,8,True]),("counts",[10,9,7,6,8,7,0]),("counts",None),
    ("positions",[]),("positions",[1,2,3,4,5,True]),("positions",[4,3,2,8,None,1]),
    ("positions",[4,3,2,None,None,1]),("positions",[None,3,2,1,1,2]),
    ("positions",[4,None,2,1,1,2]),("positions",[4,2,None,1,None,None]),
    ("positions",[4,3,2,1,None,0]),("positions",[4,3,2,1,0,None]),("raw","extra")
])
def test_malformed_slot_cannot_pass_even_when_repeated(batch,field,value):
    rows,meta=batch
    for row in selected(rows):
        row["slots"][0][field]=value
    result=bench.evaluate(rows,meta)
    assert not result["passed"] and not result["eligible"]
    assert result["errors"]==[row["position"] for row in selected(rows)]


@pytest.mark.parametrize(("field","value"), [
    ("calls",1),("calls",False),("model","none"),("closed",1),("stop","early"),("startup_ms",0),
    ("startup_ms",True),("startup_ms",float("inf")),("runtime",None),("before",None),("after",{}),
    ("runtime.generation",True),("runtime.generation",2),("runtime.failures",1),("runtime.rebuilds",1),
    ("runtime.state","closed"),("before.original",616.),("after.corpus","0"*64),("extra","private")
])
def test_bad_metadata(batch,field,value):
    rows,meta=batch
    if "." in field:
        parent,k=field.split(".")
        meta[parent][k]=value
    else: meta[field]=value
    result=bench.evaluate(rows,meta)
    assert not result["passed"] and not result["eligible"]


@pytest.fixture
def local(batch,tmp_path,monkeypatch):
    root=tmp_path/"frozen"
    monkeypatch.setattr(bench,"ROOT",root)
    monkeypatch.setattr(bench,"FILES",("evaluation/individual_benchmark.py",))
    bench.freeze()
    return root


def save(folder,rows,meta):
    with (folder/"rows.jsonl").open("xb") as sink:
        for row in rows:
            bench.previous.append(sink,row)
    bench.finalize(folder,meta)
    return bench.seal(folder)


def test_canonical_replay_and_no_repeated_success(local,batch):
    rows,meta=batch
    with bench.reserve() as folder:
        stamp=save(folder,rows,meta)
    assert bench.replay(folder,stamp)==bench.evaluate(rows,meta)
    assert bench.read(folder,stamp)==(rows,meta)
    with pytest.raises((FileExistsError,ValueError)): bench.finalize(folder,meta)
    assert bench.seal(folder)==stamp
    with pytest.raises(ValueError):
        with bench.reserve(previous=stamp): pytest.fail("success repeated")


@pytest.mark.parametrize("fault",["file","missing","manifest","protocol","row","blank","extra_key","stamp","crlf",
                                  "duplicated","wrong_hash","changed_digest"])
def test_sealed_drift(local,batch,fault):
    with bench.reserve() as folder:
        stamp=save(folder,*batch)
    rows,manifest=folder/"rows.jsonl",folder/"manifest.json"
    if fault=="stamp": stamp="0"*64
    if fault=="missing": rows.unlink()
    if fault=="file": (folder/"orphan").write_text("new")
    if fault=="protocol": (local/"protocol.json").write_text("{}")
    if fault=="manifest": manifest.write_text("null")
    if fault=="row": rows.write_bytes(rows.read_bytes().replace(b"25000",b"24000"))
    if fault=="blank": rows.write_bytes(rows.read_bytes()+b"\n")
    if fault=="crlf":
        rows.write_bytes(rows.read_bytes().replace(b"\n",b"\r\n"))
        assert bench.replay(folder,stamp)["passed"]
        return
    if fault in ("extra_key","wrong_hash","changed_digest","duplicated"):
        record=json.loads(manifest.read_bytes())
        if fault=="extra_key": record["unknown"]="payload"
        if fault=="wrong_hash": record["rows"]="0"*64
        if fault=="changed_digest": record["protocol"]="f"*64
        if fault=="duplicated":
            raw=rows.read_bytes().replace(b'{"arm":',b'{"arm":"fake","arm":',1)
            rows.write_bytes(raw)
            record["rows"]=sha256(raw).hexdigest()
        manifest.write_bytes(bench.canonical(record))
        stamp=bench.seal(folder)
    with pytest.raises((ValueError,FileNotFoundError)):
        bench.replay(folder,stamp)


@pytest.mark.parametrize("fault",["empty","unknown","complete","partial","before","error","closed","stale",
                                  "tampered","hidden","extra","other","after","calls"])
def test_retry_requires_technical_proof(local,batch,fault):
    rows,meta=batch
    meta["stop"]="retrieval"
    rows[1].update(state="retrieval",slots=[])
    first=rows[:2]
    if fault=="empty": first=[]
    if fault=="unknown": meta["stop"]="disliked"
    if fault=="complete": meta["stop"]="complete"
    if fault=="partial": first=rows[:1]
    if fault=="before":
        first=[]
        meta.update(stop="before",closed=False,runtime=None,before=None,after=None,startup_ms=None)
    if fault=="closed": meta["closed"]=False
    if fault=="stale": meta["after"]=None
    if fault=="tampered": rows[0]["position"]=5
    if fault=="hidden": first=rows[:3]
    if fault=="extra": meta["memo"]="arbitrary"
    if fault=="other": meta["stop"]="ranking"
    if fault=="after":
        first=rows
        first[1].update(state="ok",slots=deepcopy(rows[-2]["slots"]))
        meta.update(stop="after",after=None)
    if fault=="calls": meta["calls"]=1
    with bench.reserve() as folder:
        (folder/"rows.jsonl").write_bytes(b"".join(bench.canonical(r) for r in first))
        data=dict(meta=meta,rows=sha256((folder/"rows.jsonl").read_bytes()).hexdigest(),protocol=bench.check())
        (folder/"manifest.json").write_bytes(bench.canonical(data))
        stamp=bench.seal(folder)
    if fault in ("error","before","after"):
        with bench.reserve(previous=stamp) as second:
            assert second==local/"run-2"
        assert bench.seal(folder)==stamp
        with pytest.raises(ValueError):
            with bench.reserve(previous=stamp): pytest.fail("third")
    else:
        with pytest.raises(ValueError):
            with bench.reserve(previous=stamp): pytest.fail("not a verified technical stop")
    assert not (local/".active").exists()
