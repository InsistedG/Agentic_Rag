"""SC-556 / TEST-556 · 替换模型和只读数据，运行真实查询链路，不借用历史派发。"""
from types import SimpleNamespace
import json

import pytest

from knowledge.test import live_phase17_probe as probe
from knowledge.test.query.test_clause_agent import answers
from knowledge.test.query.test_live_agent import A,B
from knowledge.test.query.test_live_constraints import simulated


def meter():
    reservations=[]
    return SimpleNamespace(begin=reservations.append,records=[],finish=lambda:[],reservations=reservations)


def rig(monkeypatch,dual,missing=False,bad=False):
    lines={A:["HDMI 接口位于主机背面。"]}
    if dual:
        lines[B]=["HDMI 接口可用于传输图像。" if missing else "HDMI 接口位于主机左侧。"]
    vote=dict(labels=[dict(id=13,effect="fact")]) if bad else answers(*(["fact"]*len(lines)))
    service,client,lab=simulated(monkeypatch,lines,vote,initial=lambda t:"supports")
    docs={(name,str(lab.entry(name,t)["chunk_id"])):t for name,(t,) in lines.items()}
    c=dict(items=list(lines),question=("两款的 HDMI 接口分别在哪里？" if dual else "HDMI 接口在哪里？"),
           gold=[k for _,k in docs],id="U00",expected="facts",phrases=["接口位于主机背面","接口位于主机左侧"][:len(lines)],
           directions=["supports"]*len(lines),reference="内部判据不外发")
    return c,docs,service,client


@pytest.mark.parametrize("method",["agent","scoped","field"])
@pytest.mark.parametrize("dual",[True,False])
def test_measure_does_not_expose_gold(isolated,monkeypatch,dual,method):
    c,docs,service,client=rig(monkeypatch,dual)
    book=meter()
    result=probe.measure(service,book,c,method,2,docs)
    assert book.reservations==[12] and result["repeat"]==2
    assert result["method"]==method and not result["failed"] and result["ok"]
    assert result["gold_hits"]==len(docs) and result["source_errors"]==0 and result["absent"]==[]
    assert 0<result["reserved"]<=12 and result["rounds"]<=2 and len(result["tools"])<=6
    assert result["reported"]==0 and not result["limit_ok"]
    assert len(result["audit"])==(len(docs) if method=="field" else 0)
    assert [p["target"] for p in result["proof"]]==[True]*len(docs)
    assert len(result["trace"])>=len(docs)
    assert all(s["published"]==[1,True] for s in result["trace"][-len(docs):])
    for t in [c["reference"],*c["gold"],"U00","directions","phrases","expected"]:
        assert t not in str(client.sent)
    assert not any(t in json.dumps(result,ensure_ascii=False) for t in [*docs.values(),c["reference"],c["question"]])


def test_dual_partial_rejection_and_audit(isolated,monkeypatch):
    case,docs,service,_=rig(monkeypatch,True,missing=True)
    out=probe.measure(service,meter(),case,"field",1,docs)
    assert not out["failed"] and not out["ok"] and out["absent"]==[1]
    assert out["gold_hits"]==1 and out["action"]=="verification_rejected"
    assert [a["final"] for a in out["audit"]]==["supports","unknown"]
    assert out["trace"][-1]["published"]==[0,False]


def test_wrong_tag_is_a_technical_fault(isolated,monkeypatch):
    case,docs,service,_=rig(monkeypatch,False,bad=True)
    out=probe.measure(service,meter(),case,"field",1,docs)
    assert out["failed"] and not out["ok"] and not out["proof"] and not out["audit"]


@pytest.mark.parametrize("method",["agent","scoped","field"])
def test_ownership_and_original_offset(isolated,monkeypatch,method):
    c,docs,service,_=rig(monkeypatch,False)
    wrong={k:"前置"+v for k,v in docs.items()}
    out=probe.measure(service,meter(),c,method,1,wrong)
    assert not out["ok"] and out["source_errors"]==1 and out["proof"]==[]


@pytest.mark.parametrize("method",["agent","scoped","field"])
def test_clarify_is_never_sent(isolated,monkeypatch,method):
    c,docs,service,client=rig(monkeypatch,False)
    c.update(question="对比这两款的接口",expected="clarify",gold=[],directions=[],phrases=[])
    out=probe.measure(service,meter(),c,method,1,docs)
    assert not out["failed"] and out["ok"] and not client.sent
    assert out["calls"]==0 and out["limit_ok"] and out["action"]=="clarify"


@pytest.mark.parametrize("method,round_no",[("bound",1),("clause",2),("manual",1),("field",True),("agent",0),("agent",3)])
def test_unapproved_experiment_never_called(isolated,monkeypatch,method,round_no):
    case,docs,service,client=rig(monkeypatch,False)
    book=meter()
    with pytest.raises(ValueError):
        probe.measure(service,book,case,method,round_no,docs)
    assert not book.reservations and not client.sent


@pytest.mark.parametrize("method",["agent","scoped","field"])
@pytest.mark.parametrize("dual",[True,False])
def test_link_selection_to_each_published_quote(isolated,monkeypatch,method,dual):
    c,docs,service,_=rig(monkeypatch,dual)
    out=probe.measure(service,meter(),c,method,2,docs)
    assert out["link_errors"]==0
    assert out["links"]==[dict(id=11+10*i,cid=s["cid"],digest=s["digest"],accepted=True,start=s["start"],end=s["end"])
                          for i,s in enumerate(out["proof"])]


def test_selected_but_rejected_quote_is_not_lost(isolated,monkeypatch):
    c,docs,service,_=rig(monkeypatch,True,missing=True)
    out=probe.measure(service,meter(),c,"field",1,docs)
    assert out["link_errors"]==0 and len(out["links"])==2
    assert [x["accepted"] for x in out["links"]]==[True,False]
    assert out["links"][1]["id"]==21 and out["links"][1]["cid"]==c["gold"][1]


def test_rejected_candidates_still_have_original_coordinates(isolated,monkeypatch):
    c,docs,service,_=rig(monkeypatch,True,missing=True)
    out=probe.measure(service,meter(),c,"field",1,docs)
    for i,(k,t) in enumerate(docs.items()):
        entry=out["links"][i]
        assert (entry["start"],entry["end"])==(0,len(t))
