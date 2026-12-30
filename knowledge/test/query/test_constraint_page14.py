"""SPEC-154 · TEST-536 / SC-536，交互数据来自同一规则和只读账本。"""
from base64 import b64encode
from hashlib import sha256
import json
import re

import pytest

from knowledge.evaluation import bound_report as b
from knowledge.evaluation import bound_metrics as m
from knowledge.services.constraint_rules import decide
from knowledge.test.query.test_constraint_gate14 import full,groups


def fake(monkeypatch,groups):
    rows,pairs=groups
    data=dict(facts=rows,pairs=pairs,summary=m.evaluate(rows,pairs),identity={"protocol":"a"*64},
              stopped={},manifests={},health={},costs={})
    monkeypatch.setattr(m,"load",lambda:data)
    return data


def test_decision_grid():
    """每个档位、秒数、问法均可逐一复核，无网络与客户端依赖。"""
    demo=b.demo()
    assert len(demo["duration"])==3*2*60 and len(demo["scope"])==3
    for r in demo["duration"]+demo["scope"]:
        value=decide(r["q"],r["text"])
        assert (value.rule,value.direction)==(r["rule"],r["direction"])
    table={(r["dial"],r["seconds"],r["tone"]):r["direction"] for r in demo["duration"]}
    assert len(table)==360
    for tone in ("positive","negative"):
        assert table["10A",30,tone]=="supports" and table["10A",31,tone]=="refutes"
        assert table["5A",20,tone]==table["unset",31,tone]=="unknown"
    assert {v["direction"] for v in demo["scope"]}=={"unknown","supports","refutes"}


def test_raw_projection(monkeypatch,groups):
    """清单与原件口径一致。留出参考答案、内部账单、异常和原始事件不随页面导出。"""
    data=fake(monkeypatch,groups)
    data["facts"][0].update(fake="PRIVATE-TEXT",failure="PRIVATE-TEXT")
    data["pairs"][0].update(original_answer="PRIVATE-TEXT")
    payload=b.snapshot()
    assert len(payload["facts"])==120 and len(payload["pairs"])==64 and len(payload["cases"])==20
    assert len(payload["controls"])==16
    for actual,expected in zip(payload["facts"],data["facts"],strict=True):
        assert all(actual[k]==expected[k] for k in ["id","ok","method","repeat","proof","trace","action","audit"])
    assert payload["summary"]==data["summary"]
    js=json.dumps(payload,ensure_ascii=False)
    assert all(s not in js for s in ("PRIVATE-TEXT","prompt_cache_hit_tokens",'"events":','"reference":','"gold":'))
    assert all("phrases" in c and "items" in c for c in payload["cases"])


def test_stopped_projection(monkeypatch,groups):
    data=fake(monkeypatch,groups)
    data["facts"]=data["facts"][:5]
    data["pairs"]=[]
    data["stopped"]={"facts":"quota","pairs":"not_started"}
    data["summary"]=m.evaluate(data["facts"],data["pairs"],stopped=data["stopped"])
    payload=b.snapshot()
    assert payload["summary"]["missing"]==115 and not payload["summary"]["comparable"]
    assert payload["stopped"]==data["stopped"] and len(payload["facts"])==5 and not payload["pairs"]
    assert "null" in b.render(payload)


def test_enforced_load(monkeypatch):
    def bad():
        raise ValueError("unsealed")
    monkeypatch.setattr(m,"load",bad)
    with pytest.raises(ValueError,match="unsealed"):
        b.snapshot()


def test_page(monkeypatch,groups):
    fake(monkeypatch,groups)
    payload=b.snapshot()
    page=b.render(payload)
    assert page.startswith("<!doctype html>") and 'lang="zh-CN"' in page
    assert "%%" not in page and "viewport" in page and "@media" in page
    assert all(x in page for x in ("边界实验","手册实测","条件对照","验收与开销","独立","合成","默认"))
    assert all(x not in page for x in ("http://","https://","fetch(","WebSocket","XMLHttpRequest","localStorage",
                                       ".innerHTML","outerHTML","document.write","eval(","unsafe-inline","src="))
    data,=re.findall(r'<script id="data" type="application/json">(.+?)</script>',page,re.S)
    assert json.loads(data)==payload
    for tag in ["script","style"]:
        body,=re.findall(fr"<{tag}>(.*?)</{tag}>",page,re.S)
        token=b64encode(sha256(body.encode()).digest()).decode()
        assert f"{tag}-src 'sha256-{token}'" in page
    for header in ("default-src 'none'","connect-src 'none'","base-uri 'none'","form-action 'none'"):
        assert header in page


@pytest.mark.parametrize("value",["</script><script>x()</script>","<!--","a&b",">","%%SCRIPT%%","\u2028","\u2029"])
def test_escaping(value):
    """数据不得产生 HTML 标签、替换脚本或执行模板。"""
    html=b.render(dict(q=value))
    data,=re.findall(r'<script id="data" type="application/json">(.+?)</script>',html,re.S)
    assert "<" not in data and ">" not in data and "&" not in data and "\u2028" not in data and "\u2029" not in data
    assert json.loads(data)=={"q":value} and html.count("</script>")==2


def test_nonfinite():
    with pytest.raises(ValueError):
        b.render({"ms":float("nan")})


def test_distinct_missing_and_billing(monkeypatch,groups):
    """TEST-536 / SC-536 · 技术账单未知数与业务缺证题通过数绝不能复用。"""
    data=fake(monkeypatch,groups)
    snap=b.snapshot()
    for method,score in snap["summary"]["quality"].items():
        for i,r in enumerate(score["rounds"]):
            categories=snap.get("by_kind",{}).get(method,[{},{}])[i]
            assert categories==dict(restriction=6,facts=8,unknown=4,clarify=2)
            assert r["unknown"]==0 and sum(categories.values())==r["correct"]
    data["summary"]["quality"]["scoped"]["rounds"][0]["correct"]-=1
    with pytest.raises(ValueError,match="inconsistent"):
        b.snapshot()


def test_recorded_results():
    """TEST-536 / SC-536 · 直接读首批原件复算，未执行任何付费调用。"""
    snap=b.snapshot()
    assert snap["summary"]["comparable"] and not snap["summary"]["release"]
    assert [snap["summary"]["quality"][k]["correct"] for k in ("agent","scoped","bound")]==[24,30,20]
    assert len(snap["facts"])==120 and len(snap["pairs"])==64
    assert sum(len(r["proof"]) for r in snap["facts"])==116
    assert all(d["unknown"]==4 for group in snap["by_kind"].values() for d in group)
    assert snap["costs"]["total"]["calls"]==snap["costs"]["total"]["known"]==425
    assert snap["costs"]["total"]["timed_nano"]==45454044
    assert len(snap["pins"])==6 and b.render(snap)==(m.probe.ROOT/"index.html").read_text("utf8")
