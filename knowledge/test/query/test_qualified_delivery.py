"""SC-597 / TEST-597 · 合成案例与历史反事实分屏验收。"""
from base64 import b64encode
from hashlib import sha256
from pathlib import Path
import json
import re
import subprocess

import pytest

from knowledge.evaluation import qualified_report as report, qualified_evidence as e, qualified_cases


@pytest.fixture(scope="module")
def data():
    return report.snapshot()


def test_only_demonstrations_and_qualified_counts(data):
    """TEST-597 / SC-597 · 真实历史只展示获准状态，合成演示逐项核对。"""
    stored=e.read(report.SEAL)
    assert report.PROTOCOL==e.check()
    assert data["assumptions"]==stored["assumptions"] and data["matrix"]==stored["benchmarks"]["matrix"]
    assert data["production"] is False and data["calls"]==0
    assert [r["correct"] for r in data["history"]]==[47,48]
    assert data["remaining"]==["K01A"]
    records=qualified_cases.synthetic()
    assert len(data["examples"])==96
    observed=set()
    for row in data["examples"]:
        sample=records[row["number"]-1]
        assert row["group"]==sample["group"] and row["expected"]==sample["expected"]
        assert row["test"]==sample["test"] and row["group"] in data["matrix"]["groups"]
        trial=e.replay.compare(**row["test"])
        assert row["before"]==trial["before"] and row["after"]==row["expected"]==trial["after"]
        assert row["test"]["question"]!=row["test"]["heading"]
        observed.add((row["device"],row["group"]))
    assert len(observed)==96
    raw=json.dumps(data,ensure_ascii=False)
    for case in e.trial_cases.load_cases():
        assert all(s not in raw for s in (case["question"],*case["items"],*case["gold"],*case["phrases"]))
    assert not any(t in raw for t in ("chunk_id","source_key","user_id","cid","raw_input","trace","messages"))


def test_offline_integrity_markup_and_caveats(data):
    page=report.render(data)
    for label in ("合成","限定","反证","初选","假设","真实","未验证","默认","历史","模型票","冲突","K01A",
                  "viewport","aria-live","focus-visible","@media"):
        assert label in page
    for name in ("tabs","stats","demo","history","device","group","example","assume","rounds","decision","sources"):
        assert page.count('id="'+name+'"')==1
    assert not re.search(r"https?:|\.innerHTML|\.outerHTML|insertAdjacentHTML|fetch\(|sendBeacon|unsafe-inline|"
                         r"XMLHttpRequest|WebSocket|eval\(|document.write|localStorage|sessionStorage|<iframe",page)
    for name in ("connect-src","default-src","form-action","base-uri"):
        assert name+" 'none'" in page
    for kind in ("style","script"):
        raw,=re.findall(f"<{kind}>(.*?)</{kind}>",page,re.S)
        digest=b64encode(sha256(raw.encode()).digest()).decode()
        assert kind+"-src 'sha256-"+digest+"'" in page


@pytest.mark.parametrize("text",["</script>","<script>","<!--","&<>","%%TOKEN%%","%%DATA%%","\u2028\u2029"])
def test_data_is_inert(text):
    html=report.render(dict(test=text))
    data,=re.findall('<script id="data" type="application/json">(.*?)</script>',html,re.S)
    assert json.loads(data)==dict(test=text) and not set("<>&\u2028\u2029").intersection(data)
    assert html.count("<script")==html.count("</script>")==2


@pytest.mark.parametrize("bad",["seal","protocol","claim","passed","production","unknown","initial","calls","history"])
def test_do_not_display_unverified_facts(bad,monkeypatch):
    record=e.read(report.SEAL)
    if bad=="seal":monkeypatch.setattr(report,"SEAL","f"*64)
    elif bad=="protocol":monkeypatch.setattr(report,"PROTOCOL","f"*64)
    else:
        if bad=="claim":record["assumptions"][0]["scenarios"][1]["after"]="supports"
        if bad=="passed":record["passed"]=False
        if bad=="production":record["production"]=True
        if bad=="unknown":record["assumptions"][1]["votes"]=["fact","fact"]
        if bad=="initial":record["assumptions"][0]["initial"]="supports"
        if bad=="calls":record["calls"]=True
        if bad=="history":record["benchmarks"]["groups"][0]["after"]["correct"]=48
        monkeypatch.setattr(e,"read",lambda seal:record)
    with pytest.raises(ValueError):report.snapshot()


def test_read_only(tmp_path):
    file=tmp_path/"index.html"
    assert report.write(file,"local")=="generated" and report.write(file,"local")=="identical"
    with pytest.raises(FileExistsError):report.write(file,"other")


def test_every_displayed_example_and_assumption(data):
    js=r"""
const {strict:a}=require("node:assert");
const {source,data}=JSON.parse(require("node:fs").readFileSync(0,"utf8"));
class E{
  constructor(tag){this.tag=tag;this.children=[];this.textContent="";this.attributes={};this.value="";this.hidden=false;}
  setAttribute(k,v){this.attributes[k]=String(v);}
  getAttribute(k){return this.attributes[k];}
  append(...children){this.children.push(...children);}
  replaceChildren(...children){this.children=children;}
  focus(){doc.activeElement=this;}
  get text(){return [this.textContent,...this.children.map(e=>e.text)].join(" ");}
}
const all={},el=id=>all[id] ||= new E(id);
const doc={getElementById:el,createElement:t=>new E(t)};
el("data").textContent=JSON.stringify(data);
require("node:vm").runInNewContext(source,{document:doc},{timeout:1800});
const walk=e=>[e,...e.children.flatMap(walk)];
const buttons=id=>walk(el(id)).filter(e=>e.tag==="button");
function click(id,text){
  const b=buttons(id).find(e=>e.text.includes(text));a.ok(b,id+" "+text);
  b.focus();b.onclick();a.ok(Object.values(all).flatMap(walk).includes(doc.activeElement));
}
function choose(id,value){
  const option=el(id).children.find(e=>e.value===value);a.ok(option,id+" "+value);
  el(id).value=option.value;el(id).onchange();
}
a.ok(!el("demo").hidden&&el("history").hidden);
let n=0,m=0;
for(const r of data.examples){
  choose("device",r.device);choose("group",r.group);
  let e=el("example");
  a.ok(e.text.includes(r.test.question));
  r.test.lines.forEach(line=>a.ok(e.text.includes(line)));
  a.equal(e.attributes["data-after"],r.after);a.equal(e.attributes["data-before"],r.before);
  a.equal(e.attributes["data-number"],String(r.number));
  n++;
}
click("tabs","历史");
a.ok(el("demo").hidden&&!el("history").hidden);
for(const row of data.assumptions.filter(r=>r.method==="field")){
  click("rounds","第 "+row.repeat+" 轮");
  a.ok(el("sources").text.includes("未知"));
  for(const [i,s] of row.scenarios.entries()){
    click("assume","假设 "+(i+1));
    a.equal(el("decision").attributes["data-verdict"],s.after);
    a.ok(el("decision").text.includes(s.after==="refutes"?"限定反证":"拒答"));
    a.ok(el("decision").text.includes("假设"));m++;
  }
}
click("tabs","合成");
a.ok(!el("demo").hidden&&el("history").hidden);
console.log(JSON.stringify({n,m}));
"""
    source=Path(report.__file__).with_name("qualified_view.js").read_text("utf8")
    result=subprocess.run(["node","-e",js],input=json.dumps(dict(source=source,data=data),ensure_ascii=False),
                          capture_output=True,encoding="utf8",timeout=25)
    assert result.returncode==0,result.stderr
    assert json.loads(result.stdout)==dict(n=96,m=8)
