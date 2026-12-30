"""SPEC-152 三组配对、逐商品的反证与支持、原片回查。"""

import pytest

from knowledge.evaluation.constraint_benchmark import score as grade
from knowledge.test import live_phase12_probe as probe

pytestmark = pytest.mark.usefixtures("isolated")


def mixed():
    names = ["样机甲", "样机乙"]
    texts = ["甲设备允许双屏。", "乙设备只能用一台屏幕。"]
    ids = ["466677542607937900", "466677542607937901"]
    signs = ["supports","refutes"]
    case = dict(id="Q01", items=names, question="两台机器能否分别接双屏？", expected="restriction",
                reference="第一款允许，第二款不允许。",gold=ids,phrases=["允许双屏","只能用一台"],directions=signs)
    docs = {key:"前"+text+"后" for key,text in zip(zip(names,ids),texts)}
    answer = dict(path="agentic", missing=[], reason="restriction", steps=[], sources=[
        dict(item=name, text=text, start=1,end=len(text)+1,chunk_id=key,polarity=sign)
        for name,text,key,sign in zip(names,texts,ids,signs)])
    return case,docs,answer


def score(case,docs,answer):
    return grade(case,docs,answer,"semantic")


def test_each_direction():
    """TEST-511 / SC-511 · 同题一款支持另一款反证，原单极性判据不能替代逐槽证据。"""
    case,docs,answer=mixed()
    row=score(case,docs,answer)
    assert row["ok"] and row["gold_hits"]==row["required"]==2
    assert row["sources"]==case["gold"]
    assert [p["slot"] for p in row["proof"]]==[0,1]
    assert [p["polarity"] for p in row["proof"]]==case["directions"]
    assert all(p["target"] for p in row["proof"]) and "双屏" not in str(row)
    answer["sources"].reverse()
    assert score(case,docs,answer)["ok"]


@pytest.mark.parametrize("changed", ["direction","condition","moved","missing","unknown","tool","offset","wrong","numeric"])
def test_mixed_errors(changed):
    """TEST-511 / SC-511 · 单个槽错配、位置漂移或工具故障不提升为成功。"""
    case,docs,answer=mixed()
    head,tail=answer["sources"]
    if changed=="direction":
        tail["polarity"]="supports"
    elif changed=="condition":
        case["phrases"][0]="切换到双屏"
    elif changed=="moved":
        head["item"]=tail["item"]
    elif changed=="missing":
        answer["missing"]=case["items"][:1]
    elif changed=="unknown":
        answer["reason"]="facts"
    elif changed=="tool":
        answer["steps"]=[dict(status="timeout")]
    elif changed=="offset":
        head["start"]=True
    elif changed=="wrong":
        tail["text"]="另一篇"
    else:
        tail["chunk_id"]=int(tail["chunk_id"])
    report=score(case,docs,answer)
    assert not report["ok"]
    assert bool(report["source_errors"]) == (changed in ("moved","offset","wrong","numeric"))


def test_diagnostic_positions():
    """TEST-512 / SC-512 · 已揭晓样例三组一次，固定顺序，不混入原文或新题。"""
    order=list(probe.schedule(True))
    assert len(order)==30
    assert {c["id"] for c,_,_ in order}==set("H03 H04 H11 N02 N04 N06 N11 N12 N18 N19".split())
    for i in range(0,30,3):
        assert {m for _,m,_ in order[i:i+3]}=={"agent","candidate","semantic"}
        assert all(r==1 for _,_,r in order[i:i+3])
        assert len({c["id"] for c,_,_ in order[i:i+3]})==1


@pytest.mark.parametrize("method,flags", [("agent",(False,False)),("candidate",(True,False)),("semantic",(False,True))])
def test_three_way(method,flags):
    """TEST-512 / SC-512 · 计量位于真实服务边界，三版只选择对应策略，逐槽片语不复用。"""
    from knowledge.test import live_phase11_probe as old_probe
    case,docs,answer=mixed()
    sent=[]
    class Service:
        def agent_query(self,items,q,**kw):
            sent.append((kw.get("optimized",False),kw.get("semantic",False)))
            kw["progress"]("阶段")
            for i,s in enumerate(answer["sources"],1):
                for k in ("ranked","owned","visible","selected","approved","published"):
                    kw["observer"](k,i,[(s["chunk_id"],None if k in ("ranked","owned") else s["text"])])
            meter.records.append(dict(prompt_tokens=7,completion_tokens=3,total_tokens=10,
                                      prompt_cache_hit_tokens=0,prompt_cache_miss_tokens=7))
            return dict(answer, retrieved=2,checked=2,rounds=0,
                        usage=dict(reserved=1,reported=1,prompt_tokens=7,completion_tokens=3))
    meter=old_probe.previous.Meter()
    row=probe.measure(Service(),case,method,1,docs,meter)
    assert sent==[flags]
    assert row["ok"] and row["limit_ok"] and row["calls"]==1 and row["repeat"]==1
    assert [r["published"] for r in row["trace"]] == [[1,True],[1,True]]
    assert all(p["target"] for p in row["proof"]) and "双屏" not in str(row)


def test_failure_row():
    """TEST-512 / SC-512 · 已付费的异常保留计数、分母及未知金额，禁止重试与异常原文。"""
    from knowledge.test import live_phase11_probe as old_probe
    case,docs,_=mixed()
    meter=old_probe.previous.Meter()
    class Failed:
        def agent_query(self,*a,**kw):
            meter.start(None)
            raise TimeoutError("PRIVATE_FAULT")
    row=probe.measure(Failed(),case,"semantic",2,docs,meter)
    assert row["calls"]==1 and row["usd"] is None and row["failed"] and row["required"]==2
    assert row["failure"]=="service_timeout" and "PRIVATE_FAULT" not in str(row)


def test_holdout():
    """TEST-511 / SC-511 · 新题冻结且旧题不重合，正反混合和各分组完整。"""
    import json
    from pathlib import Path
    from knowledge.evaluation import constraint_benchmark as b
    path=Path(__file__).parents[2]/"evaluation/data/live_manual_v3.json"
    rows=json.loads(path.read_bytes())
    b.validate(rows)
    assert b.load_cases()==rows
    assert len({item for r in rows for item in r["items"]})==6
    assert [r["id"] for r in rows if r["expected"]=="restriction"]==["Q01","Q02","Q03","Q07","Q08","Q09"]
    assert sum(len(r["gold"]) for r in rows)==20
    assert any(set(r["directions"])=={"supports","refutes"} for r in rows)
    with pytest.raises(ValueError):
        b.load_cases(path.read_bytes()+b" ")
    plan=list(probe.schedule(False))
    assert len(plan)==120
    assert len(set((c["id"],m,n) for c,m,n in plan))==120
    for i in range(0,60,3):
        assert [m for _,m,_ in plan[i:i+3]] == [m for _,m,_ in plan[i+60:i+63]][::-1]


def test_v3_snapshot(monkeypatch):
    """TEST-511 / SC-511 · 同一原片、唯一归属、关键片语逐槽校验。"""
    from knowledge.evaluation import decision_benchmark as legacy
    from knowledge.evaluation import constraint_benchmark as b
    case,docs,_=mixed()
    module=b
    rows=[dict(item_name=n,chunk_id=int(k),content=d,title="手册") for (n,k),d in docs.items()]
    def freeze(rows,owned):
        keys=sorted((r["item_name"],str(r["chunk_id"]),r["title"],r["content"]) for r in rows)
        monkeypatch.setattr(module,"CORPUS",legacy.base.digest(keys))
        monkeypatch.setattr(module,"OWNERS",legacy.base.digest(sorted(owned)))
    freeze(rows,docs)
    extended=dict(case,phrase=case["phrases"][0])
    assert module.snapshot(rows,set(docs),[extended])==docs
    with pytest.raises(ValueError):
        module.snapshot(rows,set(docs),[dict(extended,phrases=["允许双屏","另一种能力"])])
    partial=set(docs)-{next(iter(docs))}
    freeze(rows,partial)
    with pytest.raises(ValueError):
        module.snapshot(rows,partial,[extended])
    freeze(rows,docs)
    with pytest.raises(ValueError):
        module.snapshot(rows,partial,[extended])
    extra=rows+[dict(rows[1],chunk_id=111)]
    owned=set(docs)|{("样机乙","111")}
    freeze(extra,owned)
    with pytest.raises(ValueError):
        module.snapshot(extra,owned,[extended])


@pytest.mark.parametrize("key,bad", [
    ("question",None),("question",1),("question",2),("question",3),("question",4),
    ("reference","  "),("items",1),("items",2),("items",3),
    ("phrases",["A"," "]),("phrases",[]),("phrases",["demo@example.invalid","句子"]),
    ("directions",["supports","supports"]),("directions",["unknown","refutes"]),
    ("gold",[466677542607937900,"123"]),("gold",["１２","13"]),("expected","facts")
])
def test_split_exposure(key,bad):
    """TEST-511 / SC-511 · 确认两次既有题集及开发分区、格式变体与错误标签均被拒绝。"""
    from knowledge.evaluation import constraint_benchmark as b
    cases=b.load_cases()
    if key=="question":
        bad=["",cases[1]["question"]+"！",b.base.load_cases()[1]["question"],
             b.previous.load_cases()[1]["question"],b.base.CASES[0][1]][bad or 0]
    if key=="items":
        bad=[None,cases[0]["items"][:1]*2,b.base.load_cases()[0]["items"],b.previous.load_cases()[0]["items"]][bad]
    cases[0][key]=bad
    with pytest.raises(ValueError):
        b.validate(cases)
