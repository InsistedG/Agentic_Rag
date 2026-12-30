"""SC-590 / TEST-590 · 同表补证报告的来源、交互、脱敏与离线约束。"""
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

import pytest

from knowledge.evaluation import passage_benchmark as bench,passage_report as report


@pytest.fixture(scope="module")
def data():
    return report.snapshot()


def test_only_measurement_fields(data):
    """TEST-590 / SC-590 · 双轮 132 个位置，输入、归属、前后排名均可回查。"""
    assert data["protocol"]==bench.check() and data["seal"]==bench.seal(bench.ROOT/"run-1")
    rows,meta=bench.read(bench.ROOT/"run-1",data["seal"])
    audit=bench.evaluate(rows,meta)
    assert data["audit"]==audit and audit["eligible"] and audit["passed"]
    assert data["calls"]==0 and data["production"] is False and len(data["rows"])==132
    assert sum(len(r["slots"]) for r in data["rows"])==216
    for view,row in zip(data["rows"],rows,strict=True):
        slots=[]
        for a,z,c in zip(row["base"],row["protected"],row["changes"],strict=True):
            series=lambda s:dict(positions=s["positions"],counts=s["counts"])
            slots.append(dict(base=series(a),protected=series(z),pairs=len(c["pairs"]),action=c["action"],input=c["input"]))
        assert view==dict(id=row["id"],arm=row["arm"],repeat=row["repeat"],ms=row["ms"],
                          extra_ms=row["extra_ms"],position=row["position"],slots=slots)
    raw=json.dumps(data,ensure_ascii=False)
    for c in bench.old.cases().values():
        assert all(t not in raw for t in (c["question"],*c["items"],*c["gold"],*c["phrases"]))
    assert not any(t in raw for t in ("user_id","chunk_id","signature","snapshot","messages","trace","before","registry"))


def test_layout_and_privacy():
    page=report.render({})
    for word in ("整问","分问","重排","短语","原句","聚焦","普通","无金标","新增耗时","默认","未验证",
                 "viewport","aria-live","focus-visible","@media","P95","MRR","512"):
        assert word in page
    for name in ("groups","rounds","summary","filter","search","reset","list","count","details","matrix","seals"):
        assert page.count('id="'+name+'"')==1
    skeleton=page.split("<script")[0]
    ids=re.findall(r'\bid="([^"]+)"',skeleton)
    assert len(ids)==len(set(ids)) and all(k in ids for k in re.findall(r'\bfor="([^"]+)"',skeleton))
    assert not re.search(r"https?:|\.innerHTML|\.outerHTML|insertAdjacentHTML|fetch\(|sendBeacon|unsafe-inline|"
                         r"XMLHttpRequest|WebSocket|eval\(|document.write|localStorage|sessionStorage|<iframe",page)
    for name in ("connect-src","default-src","form-action","base-uri"):
        assert name+" 'none'" in page
    for tag in ("style","script"):
        source,=re.findall(f"<{tag}>(.*?)</{tag}>",page,re.S)
        digest=b64encode(sha256(source.encode()).digest()).decode()
        assert tag+"-src 'sha256-"+digest+"'" in page


@pytest.mark.parametrize("unsafe",["%%STYLE%%","%%DATA%%","<!--","\u2028\u2029","&<script>","</script>","<svg>"])
def test_packet(unsafe):
    page=report.render(dict(text=unsafe))
    raw,=re.findall(r'<script id="data" type="application/json">(.*?)</script>',page,re.S)
    assert json.loads(raw)==dict(text=unsafe) and not set("<>&\u2028\u2029").intersection(raw)
    assert page.count("<script")==page.count("</script>")==2


@pytest.mark.parametrize("file",["seal","hash","trial","input","rows","ruling","failed"])
def test_trial_tampering_rejected(file,tmp_path,monkeypatch,data):
    if file in ("failed","ruling"):
        monkeypatch.setattr(bench,"evaluate",lambda *a:dict(data["audit"],passed=file!="failed",eligible=False))
    elif file in ("seal","hash"):
        monkeypatch.setattr(report,"SEAL" if file=="seal" else "PROTOCOL","f"*64)
    else:
        local=tmp_path.resolve()
        (local/"run-1").mkdir()
        for key,name in zip(("input","trial","rows"),("protocol.json","run-1/manifest.json","run-1/rows.jsonl")):
            raw=(bench.ROOT/name).read_bytes()
            (local/name).write_bytes(raw+(b" " if key==file else b""))
        monkeypatch.setattr(bench,"ROOT",local)
    with pytest.raises(ValueError):report.snapshot()


def test_do_not_overwrite(tmp_path):
    path=tmp_path/"p.html"
    assert report.write(path,"a")=="generated"
    assert report.write(path,"a")=="identical"
    with pytest.raises(FileExistsError):report.write(path,"b")
    assert path.read_text()=="a"


def test_complete_dom(data):
    js=r"""
const {strict:assert}=require("node:assert");
const {source,data}=JSON.parse(require("node:fs").readFileSync(0,"utf8"));
class E{
  constructor(tag){this.tag=tag;this.attributes={};this.children=[];this.textContent="";this.value="";
    this.offsetTop=0;this.offsetHeight=46;this.clientHeight=320;this.scrollTop=0;}
  setAttribute(k,v){this.attributes[k]=String(v);}
  getAttribute(k){return this.attributes[k];}
  focus(){doc.activeElement=this;}
  replaceChildren(...nodes){this.children=nodes;}
  append(...nodes){this.children.push(...nodes);}
  get text(){return [this.textContent,...this.children.map(e=>e.text)].join(" ");}
}
const nodes={}, el=id=>nodes[id] ||= new E(id);
const doc={getElementById:el,createElement:t=>new E(t)};
const events={},window={addEventListener:(key,fn)=>events[key]=fn};
el("data").textContent=JSON.stringify(data);
el("reset").tag="button";el("reset").textContent="重置";
require("node:vm").runInNewContext(source,{window,document:doc},{timeout:3000});
const walk=e=>[e,...e.children.flatMap(walk)];
const buttons=key=>walk(el(key)).filter(e=>e.tag==="button");
function click(k,s){
  const b=buttons(k).find(e=>e.text.includes(s)&&!e.disabled);
  assert.ok(b,k+" "+s);b.focus();b.onclick();
  assert.ok(Object.values(nodes).flatMap(walk).includes(doc.activeElement),"lost focus");
}
let visited=new Set(),cells=0,total=0;
assert.ok(el("details").text.includes("U09"));
// 先停在整问，筛选时仍须命中真正发生变化的问法和槽位。
click("groups","变换");
click("details","整问");
for (const [key,id,mode,slot,label] of [
  ["rescue","U09-swap","分问",2,"补回原片"],
  ["drop","U08-swap",null,2,"后移"],
  ["visible","R08-swap",null,2,"短语未覆盖"]
]){
  el("filter").value=key;el("filter").onchange();
  click("list",id);
  assert.ok(el("details").text.includes(label),id);
  const selected=buttons("details").filter(b=>b.attributes["aria-pressed"]==="true").map(b=>b.text.trim());
  assert.ok(selected.includes("第 "+slot+" 款"));
  if(mode)assert.ok(selected.includes(mode));
  click("details","第 1 款");
  assert.ok(!el("details").text.includes(label));
}
el("filter").value="";el("filter").onchange();
el("search").value="U09-swap";el("search").oninput();
assert.ok(el("details").text.includes("补回原片"));
click("groups","原题");
for(let n=1;n<=2;n++){
  click("rounds","第 "+n+" 轮");
  assert.ok(el("summary").text.includes(String(Math.round(data.audit.rounds[n-1].p95_ms))));
  for(const [label,count] of [["原题",6],["变换",12],["共用",22],["无金标",8]]){
    click("groups",label);
    assert.equal(buttons("list").length,count);
    const ids=buttons("list").map(b=>b.attributes["data-id"]);
    assert.equal(new Set(ids).size,count);
    for(const id of ids){
      const choice=buttons("list").find(b=>b.attributes["data-id"]===id);
      choice.focus();choice.onclick();assert.ok(buttons("list").includes(doc.activeElement));
      for(const row of data.rows.filter(r=>r.repeat===n&&r.id===id)){
        if(row.arm!=="common")click("details",row.arm==="whole"?"整问":"分问");
        for(const [i,slot] of row.slots.entries()){
          if(row.slots.length===2)click("details","第 "+(i+1)+" 款");
          assert.ok(el("details").text.includes(id));
          const outer=walk(el("details")).find(e=>e.attributes["data-position"]);
          assert.equal(outer.attributes["data-position"],String(row.position));
          assert.equal(outer.attributes["data-slot"],String(i+1));
          visited.add(row.position);total++;
          for(const stage of ["base","protected"]){
            const mark=walk(outer).filter(e=>e.attributes["data-view"]===stage);
            assert.equal(mark.length,6);
            mark.forEach((cell,j)=>{
              assert.equal(cell.attributes["data-stage"],String(j));
              const rank=slot[stage].positions[j];
              assert.ok(cell.text.includes(count===8?"无金标":rank===null?"未保留":String(rank)));
              assert.ok(cell.text.includes(String(slot[stage].counts[j])));
              cells++;
            });
          }
          const inputs=walk(outer).filter(e=>e.attributes["data-input"]);
          assert.equal(inputs.length,2);
          for(const [j,view] of inputs.entries()){
            const t=j?slot.input?.extra:slot.input;
            if(t){
              assert.ok(view.text.includes(String(t.tokens))&&view.text.includes(String(t.retained)));
              assert.equal(view.attributes["data-phrase"],String(t.phrase));
              assert.equal(view.attributes["data-line"],String(t.line));
            }else assert.ok(view.text.includes(count===8?"无金标":"未评分"));
          }
          if(id==="U08"&&i===0)assert.ok(outer.text.includes("后移"));
          if(id==="U09"&&row.arm==="split"&&i===0)assert.ok(outer.text.includes("补回"));
        }
      }
    }
  }
  click("groups","原题");
  for(const [key,count] of [["drop",1],["rescue",1],["visible",3]]){
    el("filter").value=key;el("filter").onchange();assert.equal(buttons("list").length,count);
  }
  el("search").value="  u09 ";el("search").oninput();assert.equal(buttons("list").length,1);
  el("search").value="invalid";el("search").oninput();assert.equal(buttons("list").length,0);
  assert.ok(el("details").text.includes("没有匹配"));click("details","清空筛选");
  assert.equal(buttons("list").length,6);click("reset","重置");
  assert.ok(el("details").text.includes("U09"));events.resize?.();
}
console.log(JSON.stringify({positions:visited.size,cells,total}));
"""
    source=Path(report.__file__).with_name("passage_view.js").read_text("utf8")
    result=subprocess.run(["node","-e",js],input=json.dumps(dict(source=source,data=data),ensure_ascii=False),
                          timeout=25,encoding="utf8",capture_output=True)
    assert result.returncode==0,result.stderr
    assert json.loads(result.stdout)==dict(positions=132,cells=2592,total=216)
