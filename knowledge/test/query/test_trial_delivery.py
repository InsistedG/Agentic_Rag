"""SC-560 / TEST-560 · 两批实测分开呈现，计量与证据都由封存批次复建。"""
from base64 import b64encode
from hashlib import sha256
import json
import re
import subprocess
from pathlib import Path

import pytest

from knowledge.evaluation import trial_metrics as metrics
from knowledge.evaluation import trial_cases as cases
from knowledge.evaluation import trial_report as report


def test_two_sources_and_visible_limits():
    html = report.render({})
    for text in ("真实问答","合成原句","同一份","同目录","缺证","费用","默认","技术故障","命中","反驳","未执行"):
        assert text in html
    for name in ("switch","scores","list","case","filter","group","round","totals","proof","count","gates"):
        assert html.count('id="'+name+'"') == 1
    assert all(word in html for word in ("aria-live","viewport","focus-visible","@media"))


@pytest.mark.parametrize("value",[
    "<img src=x onerror=alert(1)>","</script><script>1</script>","</style>","a\u2028b\u2029", "&",
    "%%DATA%%","%%SCRIPT%%","%%TOKEN%%","%%STYLE%%","<!--"
])
def test_html_cannot_reinterpret_evidence(value):
    html = report.render({"data":value})
    packet, = re.findall('<script id="data" type="application/json">(.*?)</script>',html,re.S)
    assert json.loads(packet) == {"data":value}
    assert not set(packet).intersection("<>&\u2028\u2029")
    assert html.count("<script")==html.count("</script>")==2


def test_closed_delivery():
    page = report.render({})
    for name in ("connect-src","default-src","form-action","base-uri"):
        assert name+" 'none'" in page
    for name in ("style","script"):
        raw, = re.findall(f"<{name}>(.*?)</{name}>",page,re.S)
        digest = b64encode(sha256(raw.encode()).digest()).decode()
        assert name+"-src 'sha256-"+digest+"'" in page
    ids = re.findall(r'\bid="([^"]+)"',page.split("<script")[0])
    assert len(ids) == len(set(ids))
    assert all(i in ids for i in re.findall(r'\bfor="([^"]+)"',page))
    assert not re.search(r"(https?:|\.innerHTML|\.outerHTML|insertAdjacentHTML|fetch\(|sendBeacon|unsafe-inline|"
                         r"XMLHttpRequest|WebSocket|eval\(|document.write|localStorage|sessionStorage|<iframe)",page)


def test_no_implicit_failures_or_double_billing(isolated):
    raw = metrics.load()
    data = report.snapshot()
    assert data["cases"] == cases.load_cases() and data["controls"] == cases.controls()
    assert data["costs"] == raw["costs"] and data["summary"] == raw["summary"]
    assert data["evidence"] == raw["evidence"]
    assert data["pins"] == {**metrics.probe.pins.PINNED,"evidence.json":metrics.probe.pins.EVIDENCE}
    assert not data["summary"]["release"] and not data["summary"]["recommend"]
    assert len(data["facts"]) == len(raw["facts"]) and len(data["pairs"]) == len(raw["pairs"])
    for public, source in zip(data["pairs"],raw["pairs"],strict=True):
        for k in ("id","observed","audit","votes","method","failed"):
            assert public[k] == source[k]
        assert public["cost"]["calls"] == source["calls"]
    for public, source in zip(data["facts"],raw["facts"],strict=True):
        for k in ("id","ok","method","repeat","proof","links","trace","audit","ms","action"):
            assert public[k] == source[k]
        assert public["absent"] == source.get("absent")
        assert public["technical"] == metrics._technical(source)
        assert public["cost"]["calls"] == source["calls"]
    assert not any(k in json.dumps(data) for k in ('"usage"','"events"','"messages"','"prompt"','"endpoint"'))
    assert report.render(data) == report.render(report.snapshot())


def test_missing_slots_counted_and_no_fault_as_business_failure():
    measure = getattr(report,"diagnostics",lambda rows: {})
    sample = [dict(id="U01",method="field",repeat=1,ok=True,technical=False),
              dict(id="U02",method="field",repeat=1,ok=False,technical=True),
              dict(id="U03",method="field",repeat=1,ok=False,technical=False)]
    result = measure(sample)
    assert result.get("field") == [
        dict(passed=1,miss=1,fault=1,pending=17),
        dict(passed=0,miss=0,fault=0,pending=20)]
    assert result["agent"] == result["scoped"] and result["scoped"][0]["pending"] == 20
    with pytest.raises(ValueError):
        measure(sample+sample[:1])
    for key,value in [("id","U00"),("repeat",True),("method","manual"),("technical",True)]:
        with pytest.raises(ValueError):
            measure([dict(sample[0],**{key:value})])


def test_diagnostic_rows_are_recomputed_after_sealing():
    data = report.snapshot()
    assert data["diagnostics"] == report.diagnostics(data["facts"])
    for arm,rounds in data["diagnostics"].items():
        for n,group in enumerate(rounds,1):
            assert sum(group.values()) == 20
            rows = [r for r in data["facts"] if r["method"]==arm and r["repeat"]==n]
            assert group["fault"] == sum(r["technical"] for r in rows)
            assert group["passed"] == sum(r["ok"] and not r["technical"] for r in rows)
            assert group["pending"] == 20-len(rows)
    if any(r["technical"] for r in data["facts"]):
        assert data["summary"]["quality"] is None and not data["gates"]


def test_untrusted_trial_fails_closed(monkeypatch):
    monkeypatch.setattr(metrics.probe.pins,"PROTOCOL","0"*64)
    with pytest.raises(ValueError):
        report.snapshot()


def test_output_protected(tmp_path):
    path = tmp_path/"check.html"
    assert report.write(path,"页面") == "generated"
    assert report.write(path,"页面") == "identical"
    with pytest.raises(FileExistsError):
        report.write(path,"不同")
    assert path.read_text("utf8") == "页面"


def test_filters_include_every_mixed_position():
    """按题显示，可同时命中技术失败与未执行。不能用技术缺位判定候选胜负。"""
    script = Path(report.__file__).with_name("trial_view.js").read_text("utf8")
    js = r"""
const vm=require("node:vm");
const data=JSON.parse(require("node:fs").readFileSync(0,"utf8"));
class Element {
  constructor(){this.children=[];this.dataset={};this.value="";}
  append(e){this.children.push(e);}
  setAttribute(key,v){this[key]=v;}
  replaceChildren(){this.children=[];}
  getBoundingClientRect(){return {top:0};}
}
const nodes={};
const document={getElementById:id=>nodes[id]??=new Element(),createElement:()=>new Element()};
document.getElementById("round").value="2";
const states=["pass","miss","fault","pending"], arms=["agent","scoped","field"];
const cases=[],facts=[],expected={fault:[],pending:[],loss:[],gain:[],pass:[],miss:[]};
for(const a of states)for(const b of states)for(const c of states){
  const id=[a,b,c].join("_");
  cases.push({id,expected:"unknown",items:[],gold:[],phrases:[]});
  [a,b,c].forEach((s,i)=>{
    if(s!=="pending") facts.push({id,repeat:2,method:arms[i],technical:s==="fault",ok:s==="pass",
      cost:{total_usd:0},links:[],proof:[],trace:[]});
  });
  const f=[a,b,c].includes("fault"),p=[a,b,c].includes("pending");
  if(f)expected.fault.push(id);
  if(p)expected.pending.push(id);
  if(!f&&!p) expected[(a===c&&b===c)?c:c==="pass"?"gain":"loss"].push(id);
}
document.getElementById("data").textContent=JSON.stringify({cases,facts,costs:{},diagnostics:{},summary:{},
  health:[],controls:[],stopped:{},gates:{},identity:{},pins:{}});
vm.runInNewContext(data.src,{document},{timeout:2000});
nodes.group.value="all";
const results={};
for(const k in expected){
  nodes.filter.value=k;
  nodes.filter.onchange();
  results[k]=nodes.list.children.map(e=>e.dataset.id);
}
console.log(JSON.stringify({results,expected}));
"""
    proc = subprocess.run(["node","-e",js],input=json.dumps(dict(src=script)),text=True,
                          encoding="utf8",capture_output=True,check=True,timeout=8)
    data = json.loads(proc.stdout)
    for key,expected in data["expected"].items():
        assert data["results"][key] == expected, key
