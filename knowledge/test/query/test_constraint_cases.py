"""SPEC-154 · 受控合成与手册首测的输入和判据。"""
from copy import deepcopy
import json

import pytest
from knowledge.evaluation import bound_cases as c


def test_design():
    """TEST-533 / SC-533 · 冻结数量、相互隔离、逆序和轮换。"""
    group=c.load_cases()
    assert len(group)==20 and sum(len(r["gold"]) for r in group)==18
    assert len({i for r in group for i in r["items"]})>=8
    assert [r["id"] for r in group]==[f"T{i:02}" for i in range(1,21)]
    expected=[]
    for n in [1,2]:
        for i,row in enumerate(group):
            idx=i%3
            order=c.METHODS[idx:]+c.METHODS[:idx]
            expected.extend((row,m,n) for m in (order if n==1 else reversed(order)))
    assert list(c.schedule(group))==expected
    assert len(c.exposed())==89 and not any(set(r["gold"])&c.exposed() for r in group)


def test_counterfactuals():
    """TEST-533 / SC-533 · 每个对照各两个问题，两版不同首位。"""
    rows=list(c.counterfactuals())
    assert len(rows)==64 and len(c.controls())==16
    for i in range(16):
        a,b,x,y=rows[i*4:i*4+4]
        assert (a["method"],b["method"])==(("scoped","bound") if i%2==0 else ("bound","scoped"))
        assert x["method"]==b["method"] and y["method"]==a["method"]
        assert a["lines"]==b["lines"]==x["lines"]==y["lines"]
        assert a["id"]==b["id"]==f"P{i+1:02}A" and x["id"]==y["id"]==f"P{i+1:02}B"
        assert a["question"]==b["question"]!=x["question"]==y["question"]


@pytest.mark.parametrize("path,fn",[(c.DATA,c.load_cases),(c.PAIRS,c.controls)])
def test_input_integrity(path,fn):
    """TEST-533 / SC-533 · 统一换行，禁止换题、删题或裁判期改签。"""
    raw=path.read_bytes().replace(b"\r\n",b"\n")
    assert fn(raw.replace(b"\n",b"\r\n"))==fn()
    with pytest.raises(ValueError):
        fn(raw+b" ")


@pytest.mark.parametrize("change", [
    lambda g:g.pop(), lambda g:g.append(g[0]),
    lambda g:g[0].update(id="T02"), lambda g:g[3].update(items=[g[3]["items"][0]]*2),
    lambda g:g[1].update(gold=[c.previous.load_cases()[0]["gold"][0]]),
    lambda g:g[3].update(gold=[g[3]["gold"][0]]*2),
    lambda g:g[5].update(phrases=g[4]["phrases"]),
    lambda g:g[0].update(question=g[1]["question"]+"？"),
    lambda g:g[0].update(question=c.previous.load_cases()[1]["question"]),
    lambda g:g[0].update(question=c.previous.development()[0]["question"]),
    lambda g:g[0].update(reference=""),lambda g:g[0].update(foo=True),
    lambda g:g[0].update(gold=[int(g[0]["gold"][0])]),lambda g:g[0].update(directions=["supports"]),
    lambda g:g[1].update(expected="facts"),lambda g:g[-1].update(phrases=["没有资料"]),
    lambda g:g[-1].update(items=g[3]["items"]),lambda g:g[0].update(items=["Unregistered"]),
    lambda g:g[5].update(gold=["do_not_use"]),lambda g:g[5].update(phrases=["仅"]),
    lambda g:g[0].update(directions=[True]),lambda g:g[0].update(reference="user@private.com"),
])
def test_reject_changed_schema(change):
    """TEST-533 / SC-533 · 未知来源、历史重复、无效命题或标注一律拦截。"""
    g=json.loads(c.DATA.read_bytes())
    change(g)
    with pytest.raises(ValueError):
        c.validate(g)


def records():
    case=c.load_cases()[3]
    docs=dict(zip(zip(case["items"],case["gold"]),case["phrases"]))
    sources=[dict(item=name,chunk_id=k,text=t,start=0,end=len(t),polarity=case["directions"][i])
             for i,((name,k),t) in enumerate(docs.items())]
    answer=dict(sources=sources,reason="restriction",missing=[],path="agentic")
    return case,docs,answer


def test_per_item_score():
    """TEST-533 / SC-533 · 双商品方向分开复算，冲突不能计为命中。"""
    case,docs,answer=records()
    result=c.score(case,docs,answer,"bound")
    assert result["ok"] and result["gold_hits"]==2
    answer["sources"].append(dict(answer["sources"][0], polarity="supports"))
    result=c.score(case,docs,answer,"bound")
    assert result["ok"] is False and result["gold_hits"]==1


@pytest.mark.parametrize("change",[
    lambda s:s.update(start=1),lambda s:s.update(end=-1),
    lambda s:s.update(chunk_id=0),lambda s:s.update(item="错配"),lambda s:s.update(text="改文"),
])
def test_unseen_sources(change):
    """TEST-533 / SC-533 · 来源错误保留，错误引文不可作证。"""
    case,docs,answer=records()
    change(answer["sources"][0])
    row=c.score(case,docs,answer,"scoped")
    assert not row["ok"] and row["source_errors"]==1 and not row["proof"]


def test_no_evidence_invented():
    """TEST-533 / SC-533 · 对缺证题乱作答须单独记错，不能引发越界或变成技术故障。"""
    case,docs,answer=records()
    unknown=dict(case,expected="unknown",gold=[],directions=[],phrases=[])
    result=c.score(unknown,docs,answer,"bound")
    assert result["unsupported"] and not result["ok"]
    assert len(result["proof"])==2 and not any(p["target"] for p in result["proof"])
    with pytest.raises(ValueError):
        c.score(case,docs,answer,"manual")


@pytest.mark.parametrize("change",[
    lambda g:g.pop(),lambda g:g[0].update(id="P02"),lambda g:g[0].update(unknown=False),
    lambda g:g[0].update(lines=[]),lambda g:g[0].update(lines=["a"]*4),
    lambda g:g[0].update(lines=["contact@private.com"]),lambda g:g[0].update(title=""),
    lambda g:g[1].update(tests=g[0]["tests"]),lambda g:g[2]["tests"].pop(),
    lambda g:g[0]["tests"][0].update(expected="invalid"),lambda g:g[0]["tests"][1].update(question=""),
    lambda g:g[0]["tests"][0].update(label=True),
])
def test_controls_schema(change):
    """TEST-533 / SC-533 · 题面对照禁止变形和隐私字段。"""
    g=deepcopy(c.controls())
    change(g)
    with pytest.raises(ValueError):
        c.validate_controls(g)


def test_exposed_phrase(monkeypatch):
    """TEST-533 / SC-533 · Phase 13 已使用的片语也应排除。"""
    g=c.load_cases()
    pid=next(iter(c.exposed()-c.previous.exposed()))
    doc={("某款",pid):"无重复"}
    monkeypatch.setattr(c.previous,"snapshot",lambda r,o,x:doc)
    assert c.snapshot([],set(),g)==doc
    doc["某款",pid]="  ".join(g[0]["phrases"][0])
    with pytest.raises(ValueError):
        c.snapshot([],set(),g)
    doc["某款",pid]="无重复"
    g[0]["gold"][0]=pid
    with pytest.raises(ValueError):
        c.snapshot([],set(),g)


@pytest.mark.parametrize("method",["bound","scoped"])
@pytest.mark.parametrize("vote,result",[
    ("block","refutes"),("unclear","rejected"),("outside","rejected"),
    ("bad","invalid"),("lost","invalid"),("duplicate","invalid"),("format","invalid")
])
def test_blind_judgment(method,vote,result):
    """TEST-533 / SC-533 · 严格盲核验，错号与业务保守退出分开。"""
    from types import SimpleNamespace
    calls=[]
    def ask(prompt,data,model):
        calls.append(data)
        if vote=="format":
            raise ValueError("invalid")
        row=dict(id=21 if vote=="lost" else 11,effect="block" if vote in ("lost","duplicate") else vote)
        return model.model_validate({"labels":(row,row) if vote=="duplicate" else (row,)})
    case=dict(next(c.counterfactuals()),method=method,question="能运行40秒吗？",
              lines=["运行时间最多30秒。"],expected="refutes")
    summary=c.assess(case,SimpleNamespace(ask=ask))
    assert len(calls)==1 and set(calls[0])=={"question","products","review"}
    assert calls[0]["review"]==[dict(id=11,slot=1,text=case["lines"][0])]
    assert summary["observed"]==result and summary["failed"]==(result=="invalid")
    assert summary["ok"]==(result=="refutes") and summary["method"]==method
    assert bool(summary["audit"])==(method=="bound" and result!="invalid")
    assert "question" not in summary and "lines" not in summary


def test_bound_protects_against_bad_permission():
    """TEST-533 / SC-533 · 复用独立候选，错误模型许可不覆盖超限，保留基线判断。"""
    from types import SimpleNamespace
    model=SimpleNamespace(ask=lambda p,d,m:m.model_validate({"labels":({"id":11,"effect":"allow"},)}))
    job=dict(id="P00A",lines=["运行时间上限为10秒。"],question="可以运行11秒吗？",expected="refutes")
    assert c.assess(dict(job,method="bound"),model)["observed"]=="refutes"
    assert c.assess(dict(job,method="scoped"),model)["observed"]=="supports"
    with pytest.raises(ValueError):
        c.assess(dict(job,method="agent"),model)
