"""SC-559 / TEST-559 · 独立回查原片，无法凭行内标签或账单推出证据正确。"""
from copy import deepcopy
from hashlib import sha256
import json

import pytest

from knowledge.evaluation import trial_cases as cases,trial_metrics as metrics
from knowledge.test import live_phase17_probe as probe
from knowledge.test.query.test_trial_metrics import fact


@pytest.fixture(scope="module")
def sample():
    group=cases.load_cases()
    docs={(name,cid):phrase+"。" for c in group for name,cid,phrase in zip(c["items"],c["gold"],c["phrases"])}
    rows=[fact(c,m,n,m!="agent" or c["id"]!="U01") for c,m,n in cases.schedule(group)]
    return group,docs,rows


def test_unseen_docs_do_not_prove_original(sample):
    group,docs,rows=sample
    subset={k:"其他内容" for k in docs}
    assert all(metrics.valid_fact(r,c) for r,(c,_,_) in zip(rows,cases.schedule(group)))
    assert hasattr(metrics,"verify_quotes")
    with pytest.raises(ValueError):
        metrics.verify_quotes(rows,group,subset)


def test_scope_and_proof_record(sample):
    group,docs,rows=sample
    audit=metrics.verify_quotes(rows,group,docs)
    assert audit["linked"]==108 and audit["published"]==106 and audit["correct_direction"]==106
    assert audit["anchors"]==106 and audit["per_arm"]["field"]["published"]==36
    assert not any(s in json.dumps(audit,ensure_ascii=False) for s in [*docs.values(),"question","label","prompt"])


@pytest.mark.parametrize("kind",[
    "missing_item","missing_selected_only","text","prefix","digest","source","different_slot","tag","sign","offset",
    "missing_link","wrong_selection","changed_link_id","invalid_selection","order","postfixed","forged_wrong_target",
])
def test_cannot_replace_a_proof(kind,sample):
    group,docs,rows=deepcopy(sample)
    r=rows[2]
    proof=r["proof"][0]
    key=(group[0]["items"][0],proof["cid"])
    if kind=="missing_item":docs["其他型号",key[1]]=docs.pop(key)
    elif kind=="missing_selected_only":
        rows[0]["links"][0]["cid"]="9"*18
    elif kind=="text":docs[key]="不同内容"
    elif kind=="prefix":docs[key]="前缀"+docs[key]
    elif kind=="digest":proof["digest"]="a"*64
    elif kind=="source":proof["cid"]="9"*18
    elif kind=="different_slot":proof["slot"]=1
    elif kind=="tag":proof["target"]=False
    elif kind=="sign":proof["polarity"]="refutes" if proof["polarity"]=="supports" else "supports"
    elif kind=="offset":proof["start"]=True
    elif kind=="missing_link":r["links"]=[]
    elif kind=="wrong_selection":r["links"][0]["accepted"]=False
    elif kind=="changed_link_id":r["links"][0]["id"]=12
    elif kind=="invalid_selection":r["links"][0]["digest"]="0"*64
    elif kind=="order":rows[0],rows[1]=rows[1],rows[0]
    elif kind=="postfixed":proof["end"]+=1
    else:
        docs[key]="接口与手册不一致。"
        proof.update(end=len(docs[key]),digest=sha256(docs[key].encode()).hexdigest())
        r["links"][0]["digest"]=proof["digest"]
    with pytest.raises(ValueError):
        metrics.verify_quotes(rows,group,docs)


def test_nonmatching_quote_kept_but_not_counted(sample):
    group,docs,rows=deepcopy(sample)
    case=group[0]
    r=rows[2]
    p=r["proof"][0]
    k=(case["items"][0],p["cid"])
    t="显示器的其他设置。"
    start=len(docs[k])
    docs[k]+=t
    digest=sha256(t.encode()).hexdigest()
    p.update(digest=digest,start=start,end=start+len(t),target=False)
    r["links"][0].update(digest=digest,start=start,end=start+len(t))
    r.update(ok=False,gold_hits=0)
    for name in ("selected","approved","published"):
        r["trace"][0][name][1]=False
    result=metrics.verify_quotes(rows,group,docs)
    assert result["published"]==106 and result["anchors"]==result["correct_direction"]==105


def test_partial_position_counts(sample):
    group,docs,rows=sample
    out=metrics.verify_quotes(rows[:3],group,docs)
    assert out["positions"]==3 and out["published"]==2 and not out["complete"]
    with pytest.raises(ValueError):
        metrics.verify_quotes([],group,docs)


def test_attestation_requires_sealed_qa(sample,monkeypatch,tmp_path):
    group,docs,rows=sample
    monkeypatch.setattr(probe,"ROOT",tmp_path)
    monkeypatch.setattr(probe.pins,"PINNED",{})
    with pytest.raises(ValueError):
        metrics.attest(docs)
    assert not list(tmp_path.iterdir())


def test_two_stages_and_attestation_end_to_end(sample,monkeypatch,tmp_path,isolated):
    from knowledge.test.query.test_clause_runner import sdk,valid_checks,votes
    from knowledge.test.query.test_trial_runner import seal
    from knowledge.test.live_phase11_probe import now
    group,docs,rows=sample
    monkeypatch.setattr(probe,"ROOT",tmp_path)
    monkeypatch.setattr(probe.pins,"PINNED",{})
    monkeypatch.setattr(probe.pins,"EVIDENCE",None)
    monkeypatch.setattr(probe,"identity",lambda:dict(protocol="0"*64,corpus="1"*64,owners="2"*64))
    monkeypatch.setattr(probe.guard,"available",lambda:True)
    monkeypatch.setattr(probe,"read",lambda config,group:docs)
    jobs=probe.plan("pairs")
    sent=[]
    # 两次模拟预检路径、两组模拟请求。手册部分的网络层只需验证计量与清单。
    actions=valid_checks()+[votes(len(j["lines"])) for j in jobs]+valid_checks()+[{"ok":True}]*360
    with sdk(monkeypatch,actions,sent) as (model,_):
        probe.batch(model,"pairs",jobs,lambda book,j:probe.decision(model,book,j),probe.identity(),lambda:True)
        seal(tmp_path)
        assert metrics.load()["control_ready"]
        original=iter(rows)
        def call(book,job):
            row=deepcopy(next(original))
            book.begin(12)
            stamp=now()
            for _ in range(row["calls"]):
                probe.bounded_chat(model,14,lambda:None,output_tokens=1024).invoke("合成回执验证")
            return probe.prior._end(row,book,stamp)
        result=probe.batch(model,"facts",probe.plan("facts"),call,probe.identity(),lambda:True)
    assert result["complete"] and result["sent"]==360
    seal(tmp_path)
    unverified=metrics.load()
    assert unverified["costs"]["total"]["calls"]==462
    assert unverified["evidence"] is None and "unverified_quotes" in unverified["summary"]["blockers"]
    assert metrics.attest(None)=="generated"
    proof=tmp_path/"evidence.json"
    monkeypatch.setattr(probe.pins,"EVIDENCE",probe.prior.fingerprint(proof))
    assert metrics.attest(None)=="identical"
    data=metrics.load()
    assert data["evidence"]["counts"]["published"]==106 and data["summary"]["comparable"]
    assert data["summary"]["blockers"]==["controls"] and not data["summary"]["release"]
    saved=proof.read_bytes()
    proof.write_bytes(saved+b" ")
    with pytest.raises(ValueError):
        metrics.load()
    record=json.loads(saved)
    record["counts"]["published"]+=1
    proof.write_bytes(json.dumps(record).encode())
    monkeypatch.setattr(probe.pins,"EVIDENCE",probe.prior.fingerprint(proof))
    with pytest.raises(ValueError):
        metrics.load()


@pytest.mark.parametrize("kind",["tool","timeout","failed"])
def test_technical_failure_does_not_erase_other_provenance(sample,kind):
    group,docs,rows=deepcopy(sample)
    r=rows[2]
    if kind=="tool":
        r.update(tool_error=True,ok=False)
    elif kind=="timeout":
        r["events"][0]["ms"]=14002
    else:
        r.update(failed=True,ok=False,action="failed",proof=[],sources=[],trace=[],links=[],audit=[],limit_ok=False)
    evidence=metrics.verify_quotes(rows,group,docs)
    assert not evidence["complete"] and evidence["technical"]==1
    assert evidence["published"]==(105 if kind=="failed" else 106)
    assert metrics.evaluate(rows,[])["quality"] is None
    wrong=rows[1]
    wrong["proof"][0]["digest"]="b"*64
    with pytest.raises(ValueError):
        metrics.verify_quotes(rows,group,docs)
