"""SC-596 / TEST-596 · 真实历史原件只读，四种初选极性是反事实而非模型票。"""
from copy import deepcopy
from hashlib import sha256
from itertools import product
import json

import pytest

from knowledge.evaluation import qualified_evidence as e,trial_metrics
from knowledge.test.query.test_qualified_source import ITEM,HEADING,Q,T,SECOND


def synthetic():
    body=HEADING+"\n"+T+"\n"+SECOND
    doc=dict(item_name=ITEM,chunk_id="256",title="说明书",content=body)
    records=[]
    for i,method in enumerate(("field","agent","scoped","scoped","agent","field")):
        links=[dict(id=j,cid="256",start=body.index(t),end=body.index(t)+len(t),
                    digest=sha256(t.encode()).hexdigest(),accepted=method=="agent")
               for j,t in enumerate((T,SECOND),11)]
        audit=[dict(id=k,slot=1,model="fact",before="unknown",final="unknown") for k in (11,12)] if method=="field" else []
        records.append(dict(id="U06",method=method,repeat=1+i//3,links=links,audit=audit,ok=False,
                            source_errors=0,link_errors=0,failed=False,tool_error=False,limit_ok=True))
    return dict(id="U06",items=[ITEM],question=Q),records,doc


def test_hypotheses_never_masquerade_as_recovered_votes():
    """TEST-596 / SC-596 · 同片两行，缺票保留未知，初选正反四种组合逐项穷举。"""
    values=synthetic()
    backup=deepcopy(values)
    result=e.inspect(*values)
    assert backup==values
    assert e.passes(result)
    assert len(result)==6
    steps=list(product(("supports","refutes"),repeat=2))
    for row in result:
        assert row["actual"] is False and row["initial"] is None and row["matched"]==2
        if row["method"]!="field":
            assert row["votes"] is None and row["scenarios"]==[]
        else:
            assert row["votes"]==["fact","fact"] and row["same_prompt"] is False
            for idx,(record,signs) in enumerate(zip(row["scenarios"],steps,strict=True)):
                assert record["assume"]==list(signs)
                assert record["before"]=="rejected"
                assert record["after"]==("refutes" if not idx else "rejected")
                assert record["approved"]==([11] if not idx else [])
    plain=json.dumps(result,ensure_ascii=False)
    assert not any(k in plain for k in [Q,T,SECOND,ITEM,HEADING,"256","question","content","digest","source_key","cid"])


@pytest.mark.parametrize("fault",["item","id","title","body","identity","scope","wrong","method","missing","repeat",
                                  "swapped","digest","votes","initial","fake","bad","stale","technical",
                                  "more","alias","source","limit","empty","same","err","invalid","duplicate","partial"])
def test_source_corruption_or_missing_history(fault):
    case,records,doc=synthetic()
    if fault=="item":doc["item_name"]="其他"
    if fault=="id":doc["chunk_id"]="123"
    if fault=="title":doc["title"]="已作废"
    if fault=="body":doc["content"]=doc["content"].replace("不能","可以")
    if fault=="identity":case["id"]="U08"
    if fault=="scope":case["items"].append("另一台")
    if fault=="wrong":records[-1]["id"]="U01"
    if fault=="method":records[1]["method"]="field"
    if fault=="missing":records.pop()
    if fault=="repeat":records[2]["repeat"]=True
    if fault=="swapped":records[0]["links"].reverse()
    if fault=="digest":records[1]["links"][0]["digest"]="a"*64
    if fault=="votes":records[0]["audit"]=[]
    if fault=="initial":records[-1]["audit"][0]["before"]="supports"
    if fault=="fake":records[1]["audit"]=records[0]["audit"]
    if fault=="bad":records[3]["links"][0]["id"]=12
    if fault=="stale":records[0]["audit"][0]["model"]="allow"
    if fault=="technical":records[0]["tool_error"]=True
    if fault=="more":records.append(records[0])
    if fault=="alias":records[1]["links"][1]["cid"]="257"
    if fault=="source":records[2]["source_errors"]=True
    if fault=="limit":records[1]["limit_ok"]=False
    if fault=="empty":records[0]["links"]=[]
    if fault=="same":records[4]["links"][1]=records[4]["links"][0]
    if fault=="err":records[3]["link_errors"]=1
    if fault=="invalid":records[0]["links"][0]["start"]=False
    if fault=="duplicate":records[0]["audit"][1]["id"]=11
    if fault=="partial":records[-1]["links"][0]["accepted"]=True
    with pytest.raises(ValueError):e.inspect(case,records,doc)


@pytest.mark.parametrize("fault",["remove","mutate","allow","false","swapped","model","real","written","blank","type"])
def test_gates_do_not_treat_unknown_as_success(fault):
    items=e.inspect(*synthetic())
    if fault=="remove":items.pop(1)
    if fault=="mutate":items[0]["scenarios"][0]["after"]="rejected"
    if fault=="allow":items[-1]["scenarios"][1]["after"]="supports"
    if fault=="false":items[-1]["matched"]=True
    if fault=="swapped":items[-1]["scenarios"].reverse()
    if fault=="model":items[2]["votes"]=["fact","fact"]
    if fault=="real":items[-1]["same_prompt"]=True
    if fault=="written":items[2]["actual"]=True
    if fault=="blank":items.clear()
    if fault=="type":items[0]["scenarios"][0]["approved"]=[True]
    assert not e.passes(items)


def test_sealed_historical_subset_and_old_failures():
    batch=e.history()
    assert len(batch["facts"])==112 and batch["evidence"]["counts"]["technical"]==6
    assert batch["evidence"]["counts"]["complete"] is False
    c,records=e.select(batch)
    assert c["id"]=="U06" and len(records)==6
    assert [n for n,r in enumerate(batch["facts"],1) if r in records]==[16,17,18,76,77,78]
    assert all(trial_metrics.valid_fact(r,c) for r in records)


@pytest.mark.parametrize("fault",["alter","remove","swap","alter_evidence","calls","label","sequence","changed"])
def test_malformed_parent_history(fault,monkeypatch):
    actual=e.history()
    records=actual["facts"]
    if fault=="alter":records[15]["links"][0]["digest"]="a"*64
    if fault=="remove":records.pop()
    if fault=="swap":records[15],records[16]=records[16],records[15]
    if fault=="alter_evidence":actual["evidence"]["counts"]["technical"]=0
    if fault=="calls":records[1]["calls"]=0
    if fault=="label":records[15]["audit"][0]["model"]="allow"
    if fault=="sequence":records[75]["repeat"]=1
    if fault=="changed":records[77]["id"]="U01"
    monkeypatch.setattr(trial_metrics,"load",lambda:actual)
    with pytest.raises(ValueError):e.history()


@pytest.fixture
def locked(tmp_path,monkeypatch):
    root=tmp_path.resolve()/"record"
    monkeypatch.setattr(e,"ROOT",root)
    monkeypatch.setattr(e,"FILES",("services/qualified_rule.py","evaluation/qualified_replay.py"))
    e.freeze()
    return root


def test_dependencies_and_protocol(locked,monkeypatch):
    protocol=json.loads((locked/"protocol.json").read_bytes())
    assert protocol["matrix"]==e.replay.MATRIX_DIGEST and protocol["calls"]==0
    assert len(protocol["files"])==2 and protocol["technical"]==6 and protocol["unexecuted"]==8
    with pytest.raises(FileExistsError):e.freeze()
    monkeypatch.setattr(e,"FILES",e.FILES[:1])
    with pytest.raises(ValueError):e.check()


@pytest.mark.parametrize("fault",["real","config","key","openai"])
def test_no_implicit_evaluation(locked,monkeypatch,fault):
    monkeypatch.setenv("PYTHON_DOTENV_DISABLED","1")
    for key in ("DEEPSEEK_API_KEY","OPENAI_API_KEY"):monkeypatch.delenv(key,raising=False)
    if fault=="key":monkeypatch.setenv("DEEPSEEK_API_KEY","test")
    if fault=="openai":monkeypatch.setenv("OPENAI_API_KEY","test")
    if fault=="config":monkeypatch.setenv("PYTHON_DOTENV_DISABLED","0")
    with pytest.raises(ValueError):e.run(None,read_only_vm=1 if fault=="real" else True)
    assert not (locked/"result.json").exists()


@pytest.mark.parametrize("fault",["before","after","changed","different","match"])
def test_one_shot_preserve_failed_record(locked,monkeypatch,fault):
    monkeypatch.setenv("PYTHON_DOTENV_DISABLED","1")
    for key in ("DEEPSEEK_API_KEY","OPENAI_API_KEY"):monkeypatch.delenv(key,raising=False)
    calls=[]
    records=e.inspect(*synthetic())
    def collect(config):
        calls.append(1)
        if fault=="before" or (fault=="after" and len(calls)==2):raise ValueError("private details")
        data=deepcopy(records)
        if fault=="changed" and len(calls)==2:data[0]["votes"]=["private"]
        if fault=="different":data[0]["scenarios"][0]["after"]="rejected"
        return data
    monkeypatch.setattr(e,"collect",collect)
    monkeypatch.setattr(e,"benchmarks",lambda:dict(passed=True))
    result=e.run(None,read_only_vm=True)
    assert result["passed"]==(fault=="match")
    assert len(calls)==(1 if fault=="before" else 2)
    raw=(locked/"result.json").read_bytes()
    assert b"private" not in raw and b"details" not in raw
    assert json.loads(raw)==result
    seal=sha256(raw).hexdigest()
    assert e.read(seal)==result
    with pytest.raises(FileExistsError):e.run(None,read_only_vm=True)
    assert (locked/"result.json").read_bytes()==raw and len(calls)==(1 if fault=="before" else 2)
    with pytest.raises(ValueError):e.read("a"*64)
    (locked/"result.json").write_bytes(raw+b" ")
    with pytest.raises(ValueError):e.read(seal)
