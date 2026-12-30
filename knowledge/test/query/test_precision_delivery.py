"""SC-575 / TEST-575 · 封存复演、筛选及本机只读交付。"""
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

import pytest

from knowledge.evaluation import precision_replay as replay, precision_report as report


@pytest.fixture(scope="module")
def data():
    return report.snapshot()


def test_every_record_and_its_source(data):
    """TEST-575 / SC-575 · 展示原件与重新执行的所有输出须一致。"""
    assert data["seal"] == sha256((replay.ROOT/"phase19"/"seal.json").read_bytes().replace(b"\r\n",b"\n")).hexdigest()
    assert data["production"] is False and data["requests"] == 0 and data["advance"] is True
    assert data["matrix"]["full"]["correct"] == sum(data["categories"].values()) == 2748
    assert data["matrix"]["base"]["correct"] == 2124
    assert set(data["groups"]) == {"15","17"}
    for phase in (15,17):
        g = data["groups"][str(phase)]
        assert g["cases"] == replay.cases(phase).controls()
        assert g["full"] == replay.load(phase)
        for i,row in enumerate(g["full"]["rows"]):
            case = g["cases"][i//2]
            assert row["id"] == case["id"]+"AB"[i%2]
            assert row["target"] == case["tests"][i%2]["expected"]
            assert len(row["votes"]) == len(case["lines"])
        assert len(g["ablation"]) == 6
    assert all(token not in str(data) for token in ("events","usage","user_id","messages_raw","chunk_id"))


def test_html_closed_and_usable():
    html = report.render({})
    for label in ("已见合成题", "真实问答", "默认", "未解决", "改对", "未改变", "模型", "原文", "消融",
                  "viewport", "aria-live", "focus-visible", "@media"):
        assert label in html
    for name in ("batches","outcomes","group","list","details","count","summary","matrix","search","reset"):
        assert html.count('id="'+name+'"') == 1
    ids = re.findall(r'\bid="([^"]+)"',html.split("<script")[0])
    assert len(ids) == len(set(ids)) and all(k in ids for k in re.findall(r'\bfor="([^"]+)"',html))
    for name in ("connect-src","default-src","form-action","base-uri"):
        assert name+" 'none'" in html
    for name in ("script","style"):
        source, = re.findall(f"<{name}>(.*?)</{name}>",html,re.S)
        digest = b64encode(sha256(source.encode()).digest()).decode()
        assert name+"-src 'sha256-"+digest+"'" in html
    assert not re.search(r"https?:|\.innerHTML|\.outerHTML|insertAdjacentHTML|fetch\(|sendBeacon|unsafe-inline|"
                         r"XMLHttpRequest|WebSocket|eval\(|document.write|localStorage|sessionStorage|<iframe",html)


@pytest.mark.parametrize("text",["</script>", "<script>", "&<span>", "%%DATA%%", "%%STYLE%%", "<!--", "\u2028\u2029"])
def test_inert_passage(text):
    page = report.render(dict(passage=text))
    packet, = re.findall('<script id="data" type="application/json">(.*?)</script>', page, re.S)
    assert json.loads(packet) == {"passage":text}
    assert not set("<>&\u2028\u2029").intersection(packet)
    assert page.count("<script") == page.count("</script>") == 2


@pytest.mark.parametrize("filename", ["matrix.jsonl","seal.json","replay.json","protocol.json"])
def test_modified_frozen_package(monkeypatch, tmp_path, filename):
    for name in replay._FILES:
        raw = (replay.ROOT/"phase19"/name).read_bytes()
        (tmp_path/name).write_bytes(raw+b"\n" if filename==name else raw)
    monkeypatch.setattr(report,"FOLDER",tmp_path)
    with pytest.raises(ValueError,match="changed_record"):
        report.snapshot()


def test_stale_algorithm(monkeypatch):
    monkeypatch.setattr(replay,"build",lambda:{})
    with pytest.raises(ValueError,match="different_replay"):
        report.snapshot()


def test_existing_delivery_is_read_only(tmp_path):
    f = tmp_path/"index.html"
    assert report.write(f,"a") == "generated" and report.write(f,"a") == "identical"
    with pytest.raises(FileExistsError):
        report.write(f,"b")
    assert f.read_text("utf8") == "a"


def test_dom_all_rows_filters_and_empty_state(data):
    js = r"""
const {strict:assert} = require("node:assert");
const vm = require("node:vm");
const {source,data} = JSON.parse(require("node:fs").readFileSync(0,"utf8"));
class E {
  constructor(tag) {
    this.tag=tag; this.children=[]; this.attributes={}; this.value=""; this.textContent="";
    this.offsetHeight=45; this.scrollTop=0; this.clientHeight=300;
  }
  setAttribute(name,value){this.attributes[name]=value;}
  replaceChildren(...items){this.children=items;}
  append(...items){this.children.push(...items);}
  getBoundingClientRect(){return {top:5};}
  focus(){dom.activeElement=this;}
  get text(){return this.textContent+" "+this.children.map(c=>c.text).join(" ");}
}
const elements={};
const id=k=>elements[k] ||= new E(k);
id("data").textContent=JSON.stringify(data);
const dom = {createElement:t=>new E(t),getElementById:k=>k.startsWith("control-")
    ? Object.values(elements).flatMap(box=>allButtons(box)).find(c=>c.id===k) : id(k)};
vm.runInNewContext(source,{document:dom},{timeout:1000});
function allButtons(el) {
  return [el,...el.children.flatMap(c=>allButtons(c))].filter(c=>c.tag==="button");
}
function select(idName,text) {
  const b=allButtons(id(idName)).find(c=>c.text.includes(text));
  assert.ok(b&&!b.disabled, text);
  b.focus();
  b.onclick();
  assert.ok(allButtons(id(idName)).includes(dom.activeElement), "lost keyboard focus "+text);
}
function assertRow(r,c,t) {
  const info=id("details").text;
  for (const s of [r.id, c.title, t.question,...c.lines,...r.votes]) assert.ok(info.includes(s),s);
  assert.equal(id("tiles").children.filter(b=>b.attributes["aria-pressed"]==="true").length,1);
  assert.equal(id("list").children.filter(b=>b.attributes["aria-pressed"]==="true").length,1);
}
let seen=0, checks=0;
for (const phase of ["15","17"]) {
  select("batches","Phase "+phase);
  const {full,cases}=data.groups[phase];
  const sub=i=>cases[Math.floor(i/2)];
  assert.equal(id("list").children.length,48);
  assert.equal(id("tiles").children.length,48);
  const testRow=(row,i)=>assertRow(row,sub(i),sub(i).tests[i%2]);
  for (const [i,r] of full.rows.entries()) {
    select("list",r.id); testRow(r,i);
    select("details","另一问"); testRow(full.rows[i^1],i^1);
    id("tiles").children.find(b=>b.title.startsWith(r.id)).onclick();
    testRow(r,i);
    if (i<47){select("details","下一题");testRow(full.rows[i+1],i+1);}
    if (i>0){select("list",r.id);select("details","上一题");testRow(full.rows[i-1],i-1);}
    id("search").value=r.id.toLowerCase();id("search").oninput();
    assert.equal(id("list").children.length,1);testRow(r,i);
    id("reset").onclick();
    seen++;
  }
  const predicate = {全部:r=>true,改对:r=>r.before!==r.target&&r.after===r.target,
    未解决:r=>r.after!==r.target,未改变:r=>r.before===r.after&&r.after===r.target};
  for (const [state,ok] of Object.entries(predicate)) {
    select("outcomes", state);
    for (const name of ["",...new Set(cases.map(c=>c.group))]) {
      id("group").value=name;id("group").onchange();
      const kept=full.rows.filter((r,i)=>ok(r)&&(!name||name===sub(i).group));
      assert.equal(id("count").textContent,kept.length+" / 48 问");
      const buttons=allButtons(id("list"));
      assert.equal(buttons.length,kept.length);
      for (let j=0;j<buttons.length;j++) assert.ok(buttons[j].text.includes(kept[j].id));
      if (!kept.length) assert.ok(id("details").text.includes("没有匹配"));
      checks++;
    }
  }
  id("search").value="找不到的题";id("search").oninput();
  select("details","显示全部");assert.equal(id("list").children.length,48);
  id("search").value=cases[0].lines[0];id("search").oninput();
  assert.equal(id("list").children.length,2);
}
assert.ok(id("matrix").text.includes("2,748")&&id("matrix").text.includes("+494"));
const table=id("matrix").children.find(v=>v.tag==="table");
for (const tr of table.children.slice(1)) {
  assert.equal(tr.children.length,5);
  for (const c of tr.children.slice(1)) assert.ok(c.attributes["data-label"]);
}
console.log(JSON.stringify({seen,checks}));
"""
    source = Path(report.__file__).with_name("precision_view.js").read_text("utf8")
    out = subprocess.run(["node","-e",js], input=json.dumps(dict(source=source,data=data),ensure_ascii=False),
                         capture_output=True, encoding="utf8", timeout=30)
    assert out.returncode == 0, out.stderr[:900]
    assert json.loads(out.stdout) == {"seen":96,"checks":56}


def test_rebuilt_single_file(data):
    path = report.FOLDER/"index.html"
    html = report.render(data)
    assert path.read_text("utf8") == html
    packet, = re.findall('<script id="data" type="application/json">(.*?)</script>',html,re.S)
    assert json.loads(packet) == data
