"""SC-582 / TEST-582 · 脱敏交付、逐题回查、无网络和键盘交互。"""
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

import pytest

from knowledge.evaluation import individual_benchmark as bench, individual_report as report


@pytest.fixture(scope="module")
def data():
    return report.snapshot()


def test_source_and_every_visible_position(data):
    """TEST-582 / SC-582 · 展示数据能逐题、逐轮追到首批封存件，无题目、片号、摘要以外的来源信息。"""
    assert data["seal"]==bench.seal(bench.ROOT/"run-1") and data["protocol"]==bench.check()
    rows,meta=bench.read(bench.ROOT/"run-1",data["seal"])
    assert data["audit"]==bench.evaluate(rows,meta)
    assert data["audit"]["passed"] and data["production"] is False and data["calls"]==0
    assert len(data["rows"])==len(rows)==132
    for r,v in zip(rows,data["rows"],strict=True):
        assert v==dict(id=r["id"],arm=r["arm"],repeat=r["repeat"],position=r["position"],ms=r["ms"],
                       slots=[dict(counts=s["counts"],positions=s["positions"]) for s in r["slots"]])
    content=json.dumps(data,ensure_ascii=False)
    for c in bench.cases().values():
        assert all(x not in content for x in [c["question"],*c["items"],*c["phrases"],*c["gold"]])
    for part in ("chunk_id","signature","trace","user_id","messages","title","originals","reference"):
        assert part not in content


def test_page_csp_and_offline_support():
    html=report.render({})
    for label in ("分问","整问","重排","聚焦窗口","复核","无金标","默认","模型规划","时延","未验证",
                  "viewport","aria-live","focus-visible","@media"):
        assert label in html
    for name in ("rounds","groups","filter","list","details","count","summary","search","reset","matrix"):
        assert html.count('id="'+name+'"')==1
    ids=re.findall(r'\bid="([^"]+)"',html.split("<script")[0])
    assert len(ids)==len(set(ids)) and all(k in ids for k in re.findall(r'\bfor="([^"]+)"',html))
    for name in ("connect-src","default-src","form-action","base-uri"):
        assert name+" 'none'" in html
    for name in ("script","style"):
        src,=re.findall(f"<{name}>(.*?)</{name}>",html,re.S)
        digest=b64encode(sha256(src.encode()).digest()).decode()
        assert name+"-src 'sha256-"+digest+"'" in html
    assert not re.search(r"https?:|\.innerHTML|\.outerHTML|insertAdjacentHTML|fetch\(|sendBeacon|unsafe-inline|"
                         r"XMLHttpRequest|WebSocket|eval\(|document.write|localStorage|sessionStorage|<iframe",html)


@pytest.mark.parametrize("text",["</script>", "<script>", "&<span>", "%%DATA%%", "%%STYLE%%", "<!--", "\u2028\u2029"])
def test_data_nonexecutable(text):
    page=report.render(dict(passage=text))
    packet,=re.findall('<script id="data" type="application/json">(.*?)</script>',page,re.S)
    assert json.loads(packet)=={"passage":text}
    assert not set("<>&\u2028\u2029").intersection(packet)
    assert page.count("<script")==page.count("</script>")==2


@pytest.mark.parametrize("file",["manifest.json","rows.jsonl","protocol.json"])
def test_edit_detected(tmp_path,monkeypatch,file):
    root=bench.ROOT
    (tmp_path/"run-1").mkdir()
    for path in (root/"protocol.json",root/"run-1/manifest.json",root/"run-1/rows.jsonl"):
        raw=path.read_bytes()
        (tmp_path/path.relative_to(root)).write_bytes(raw+(b" " if file==path.name else b""))
    monkeypatch.setattr(bench,"ROOT",tmp_path)
    with pytest.raises(ValueError):
        report.snapshot()


def test_read_only_output(tmp_path):
    path=tmp_path/"index.html"
    assert report.write(path,"one")=="generated"
    assert report.write(path,"one")=="identical"
    with pytest.raises(FileExistsError):
        report.write(path,"two")
    assert path.read_text()=="one"


def test_dom_positions_search_and_rounds(data):
    js=r"""
const {strict:assert}=require("node:assert");
const {source,data}=JSON.parse(require("node:fs").readFileSync(0,"utf8"));
class E {
  constructor(tag){this.tag=tag; this.children=[];this.attributes={};this.value="";this.textContent="";
    this.offsetTop=0; this.offsetHeight=50;this.scrollTop=0;this.clientHeight=300;}
  setAttribute(key,v){this.attributes[key]=String(v);}
  replaceChildren(...children){this.children=children;}
  append(...children){this.children.push(...children);}
  focus(){doc.activeElement=this;}
  get text(){return this.textContent+" "+this.children.map(v=>v.text).join(" ");}
}
const elements={},el=k=>elements[k] ||= new E(k);
el("data").textContent=JSON.stringify(data);
el("reset").tag="button";el("reset").textContent="重置";
const doc={createElement:t=>new E(t),getElementById:el};
const events={};
const window={addEventListener:(name,callback)=>{events[name]=callback;}};
require("node:vm").runInNewContext(source,{document:doc,window},{timeout:1500});
const walk=e=>[e,...e.children.flatMap(walk)];
const buttons=name=>walk(el(name)).filter(e=>e.tag==="button");
function click(name,q){
  let b=buttons(name).find(e=>e.text.includes(q)&&!e.disabled);
  assert.ok(b,q);b.focus();b.onclick();
  if(name!=="details")assert.ok(buttons(name).includes(doc.activeElement),q+" focus");
}
let seen=new Set(),cells=0;
assert.ok(el("details").text.includes("U09"));
assert.ok(el("details").text.includes("重排"));
assert.ok(el("summary").text.includes("未采用"));
assert.ok(["12/12","11/12","24/24","22/24"].every(k=>el("summary").text.includes(k)));
el("list").scrollLeft=0;
el("list").getBoundingClientRect=()=>({left:12,right:332,top:60,bottom:100});
buttons("list").find(b=>b.text.includes("U09")).getBoundingClientRect=()=>({left:616,right:721,top:65,bottom:96});
assert.equal(typeof events.resize,"function");
events.resize();
assert.equal(el("list").scrollLeft,389);
delete el("list").getBoundingClientRect;
for(const repeat of [1,2]){
  click("rounds","第 "+repeat+" 轮");
  const rows=data.rows.filter(r=>r.repeat===repeat);
  const metrics=data.audit.rounds[repeat-1];
  for (const k of ["whole","split"]) assert.ok(el("summary").text.includes((metrics.p95_ms[k]/1000).toFixed(3)));
  for(const [label,accept,count] of [
      ["原题",r=>r.arm!=="common"&&r.id.length===3,6],
      ["变换",r=>r.id.length>3,12],
      ["共用",r=>r.arm==="common"&&Number(r.id.slice(1))<15,22],
      ["无金标",r=>r.arm==="common"&&Number(r.id.slice(1))>=15,8]]){
    click("groups",label);
    const group=rows.filter(accept);
    const ids=[...new Set(group.map(r=>r.id))];
    assert.equal(ids.length,count);
    assert.equal(buttons("list").length,count);
    for(const id of ids){
      click("list",id);
      const region=el("details");
      assert.ok(region.text.includes(id));
      assert.equal(buttons("list").filter(b=>b.attributes["aria-pressed"]==="true").length,1);
      for(const row of group.filter(r=>r.id===id)){
        seen.add(row.position);
        const marked=walk(region).filter(e=>e.attributes["data-position"]===String(row.position));
        assert.equal(marked.length,1);
        const box=marked[0];
        assert.ok(box.text.includes((row.ms/1000).toFixed(3)));
        let marks=walk(box).filter(e=>e.attributes["data-stage"]!==undefined);
        assert.equal(marks.length,row.slots.length*6);
        for(const [i,s] of row.slots.entries()){
          for(const [j,p] of s.positions.entries()){
            const cell=marks[i*6+j];
            assert.equal(cell.attributes["data-stage"],String(j));
            assert.equal(cell.attributes["data-slot"],String(i+1));
            let expect=count===8?"无金标":p===null?"未命中":String(p);
            assert.ok(cell.text.includes(expect),[id,i,j,cell.text,expect].join(" "));
            assert.ok(cell.text.includes(String(s.counts[j])));
            cells++;
          }
        }
      }
    }
  }
  click("groups","原题");
  el("filter").value="lost";el("filter").onchange();
  assert.equal(buttons("list").length,1);
  assert.ok(el("details").text.includes("U09"));
  el("search").value="not-found";el("search").oninput();
  assert.equal(buttons("list").length,0);
  assert.ok(el("details").text.includes("没有匹配"));
  click("details","清空筛选");
  assert.equal(buttons("list").length,6);
  el("search").value=" u09 ";el("search").oninput();
  assert.equal(buttons("list").length,1);
  click("reset","重置");
  assert.equal(buttons("list").length,6);
}
console.log(JSON.stringify({cells,seen:seen.size}));
"""
    source=Path(report.__file__).with_name("individual_view.js").read_text("utf8")
    result=subprocess.run(["node","-e",js],input=json.dumps(dict(source=source,data=data),ensure_ascii=False),
                          capture_output=True,encoding="utf8",timeout=30)
    assert result.returncode==0,result.stderr
    assert json.loads(result.stdout)==dict(cells=6*sum(len(r["slots"]) for r in data["rows"]),seen=132)
