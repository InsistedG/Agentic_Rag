"""SC-606 / TEST-606 · 逐题、费用、判据、窄屏和离线报告。"""
from base64 import b64encode
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

import pytest

from knowledge.evaluation import blind_cases as cases,blind_metrics as metrics,blind_report as report
from knowledge.test.query.test_blind_metrics import ideal,omit


@pytest.fixture(scope="module")
def data(ideal):
    audit=metrics.evaluate(ideal)
    return report.packet(ideal,dict(audit,all=dict(calls=1650,total_usd=.2,unknown=0),health=dict(calls=30),
                                    original_positions=8,original_stop="recovery_failed",stop="complete"))


def test_safe_packet_projects_every_result(data,ideal):
    """TEST-606 / SC-606 · 前后批不重叠，真实原文和凭据不得出现在交互数据中。"""
    assert len(data["questions"])==100 and len(data["rows"])==600
    assert data["stats"]["selected"]=="A" and data["stats"]["production"] is False
    for view,row in zip(data["rows"],ideal,strict=True):
        for k in ("position","repeat","arm","id","ms","strict","outcome","technical","rounds"):
            assert view[k]==row[k]
        assert [p["page"] for p in view["sources"]]==[p["page"] for p in row["proof"]]
        assert view["calls"]==len(row["events"])
    packet=json.dumps(data,ensure_ascii=False)
    assert not any(s in packet for s in ("样例原句","chunk_id","shared_secret","api_key","memory_owner","headers",
                                        "start_time","raw_text","prompt_tokens","proof","令牌"))
    for q in cases.load().values():
        assert all(key not in packet for c in q["claims"] for key in c["ids"])


def test_offline_integrity_and_titles(data):
    page=report.render(data)
    for label in ("真实","问答","候选","强对照","默认","盲测","未执行","首批","失败","续测",
                  "门槛","P95","nDCG","MRR","aria-live","focus-visible","viewport","@media"):
        assert label in page
    for key in ("rounds","headline","scores","category","filter","search","reset","list","details","gates","sources"):
        assert page.count('id="'+key+'"')==1
    for name in ("connect-src","default-src","form-action","base-uri"):
        assert name+" 'none'" in page
    assert not re.search(r"\.innerHTML|\.outerHTML|insertAdjacentHTML|fetch\(|sendBeacon|unsafe-inline|eval\(|"
                         r"XMLHttpRequest|WebSocket|document.write|localStorage|sessionStorage|<iframe",page)
    for name in ("script","style"):
        text,=re.findall(f"<{name}>(.*?)</{name}>",page,re.S)
        assert name+"-src 'sha256-"+b64encode(sha256(text.encode()).digest()).decode()+"'" in page


@pytest.mark.parametrize("text",["<script>","</script>","<!--","&<>","\u2028\u2029","%%TOKEN%%","%%DATA%%"])
def test_escaping(text):
    page=report.render(dict(test=text))
    embedded,=re.findall('<script id="data" type="application/json">(.*?)</script>',page,re.S)
    assert json.loads(embedded)=={"test":text} and not set("<>&\u2028\u2029").intersection(embedded)
    assert page.count("<script")==page.count("</script>")==2


def test_write_once(tmp_path):
    path=tmp_path/"index.html"
    assert report.write(path,"local")=="generated" and report.write(path,"local")=="identical"
    with pytest.raises(FileExistsError):report.write(path,"new")


@pytest.mark.parametrize("end",[0,8,72,319,600])
def test_dom_each_case_no_false_completeness(end,ideal):
    rows=ideal[:end]
    summary=dict(metrics.evaluate(rows),all=dict(calls=33,total_usd=.01,unknown=0),health=dict(calls=5),
                 original_positions=8,original_stop="recovery_failed",stop="complete" if end==600 else "environment")
    packet=report.packet(rows,summary)
    js=r"""
const {strict:a}=require("node:assert");
const {source,data}=JSON.parse(require("node:fs").readFileSync(0,"utf8"));
class E{
 constructor(tag){this.tag=tag;this.children=[];this.textContent="";this.attrs={};this.value="";
  this.offsetTop=this.offsetLeft=this.scrollTop=this.scrollLeft=0;this.clientHeight=this.clientWidth=320;
  this.offsetHeight=40;this.offsetWidth=100;}
 setAttribute(k,v){this.attrs[k]=String(v);}
 getAttribute(k){return this.attrs[k];}
 append(...n){this.children.push(...n);}
 replaceChildren(...n){this.children=n;}
 focus(){doc.activeElement=this;}
 get text(){return [this.textContent,...this.children.map(e=>e.text)].join(" ");}
}
const elements={},el=id=>elements[id] ||= new E(id),doc={createElement:k=>new E(k),getElementById:el};
const window={addEventListener:()=>{}};
el("data").textContent=JSON.stringify(data);el("reset").tag="button";el("reset").textContent="重置";
require("node:vm").runInNewContext(source,{document:doc,window},{timeout:3000});
const walk=e=>[e,...e.children.flatMap(walk)];
const buttons=id=>walk(el(id)).filter(x=>x.tag==="button");
function click(b){a.ok(b);b.focus();b.onclick();}
let count=0,absent=0;
for(let r=1;r<=2;r++){
 click(buttons("rounds").find(b=>b.text.includes("第 "+r+" 轮")));
 a.equal(buttons("list").length,100);
 const ids=buttons("list").map(b=>b.attrs["data-id"]);
 for(const id of ids){
  click(buttons("list").find(b=>b.attrs["data-id"]===id));
  a.ok(el("details").text.includes(data.questions[id].question));
  const views=walk(el("details")).filter(e=>e.attrs["data-arm"]);
  a.equal(views.length,3);
  for(const view of views){
    const row=data.rows.find(t=>t.id===id&&t.repeat===r&&t.arm===view.attrs["data-arm"]);
    if(row){
      a.equal(view.attrs["data-position"],String(row.position));
      a.ok(view.text.includes(row.technical?"技术失败":row.strict?"通过":"未通过"));count++;
    }else {a.ok(view.text.includes("未执行"));absent++;}
  }
 }
 el("category").value="memory";el("category").onchange();a.equal(buttons("list").length,10);
 el("search").value=" p086 ";el("search").oninput();a.equal(buttons("list").length,1);
 el("search").value="absent";el("search").oninput();a.ok(el("details").text.includes("没有匹配"));
 click(el("reset"));a.equal(buttons("list").length,100);
 el("filter").value="pending";el("filter").onchange();
 a.equal(buttons("list").length,ids.filter(id=>data.rows.filter(t=>t.id===id&&t.repeat===r).length<3).length);
 click(el("reset"));
}
console.log(JSON.stringify({count,absent}));
"""
    script=Path(report.__file__).with_name("blind_view.js").read_text("utf8")
    p=subprocess.run(["node","-e",js],input=json.dumps(dict(source=script,data=packet),ensure_ascii=False),
                     encoding="utf8",capture_output=True,timeout=30)
    assert p.returncode==0,p.stderr
    assert json.loads(p.stdout)==dict(count=end,absent=600-end)


@pytest.mark.parametrize("mode,expected",[
    ("delivered","pass"),("dropped","retrieval"),("rejected","review"),
    ("wrong_sign","direction"),("not_selected","selection"),("technical","service"),
    ("unsupported","incomplete"),("scope","action"),("no_answer","action"),
])
def test_mistakes_have_an_explanation_without_regrading(ideal,mode,expected):
    original=next(r for r in ideal if r["id"]=="P001")
    record=deepcopy(original)
    if mode!="delivered":record["strict"]=False
    if mode=="dropped":record["ranks"][0]["positions"]=[None]
    if mode=="rejected":record.update(reason="verification_rejected",hits=0,outcome="unknown",proof=[])
    if mode=="wrong_sign":record.update(false_block=True)
    if mode=="not_selected":record["traces"][0][-1]["selected"]=0
    if mode=="technical":record.update(technical=True,state="timeout")
    if mode=="unsupported":record.update(hits=0)
    if mode=="scope":record.update(outcome="clarify")
    if mode=="no_answer":record.update(outcome="direct")
    before=deepcopy(record)
    row=report.packet([record],dict(production=False))["rows"][0]
    assert row["explanation"]==expected and row["strict"]==record["strict"] and before==record


def test_answerable_denominator_separate_from_guard_questions(data):
    for arm in "ABC":
        detail=data["answerable"][arm]
        assert detail==dict(correct=170,required=170,recorded=170)


@pytest.mark.parametrize("end",[0,8,81,600])
def test_review_csv_includes_missing_positions_and_no_formulas(end,ideal):
    import csv,io
    part=report.packet(ideal[:end],dict())
    part["questions"]["P001"]["question"]="=1+2"
    raw=report.table(part)
    assert raw.startswith(b"\xef\xbb\xbf")
    doc=list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))
    assert len(doc)==601 and len(set(map(len,doc)))==1
    assert [int(r[0]) for r in doc[1:]]==list(range(1,601))
    assert sum("未执行" in r for r in doc[1:])==600-end
    assert sum("'=1+2" in r for r in doc[1:])==6
    assert all(not s.startswith(("=","+","@","-","\r","\t")) for row in doc for s in row)
    assert "原文" not in doc[0] and "提问" in doc[0] and "真实模型请求" in doc[0]


def test_docs_keep_the_two_batches_separate(data):
    import csv,io
    rows=list(csv.DictReader(io.StringIO(report.table(data).decode("utf-8-sig"))))
    assert all(row["批次"]==("首批" if i<8 else "续测") for i,row in enumerate(rows))
    assert all(row["结果"]=="通过" for row in rows)
    assert sum(int(row["真实模型请求"])for row in rows)==1620


def test_no_credit_for_rules_uncovered_in_new_test(data):
    assert data["scope"]==dict(qualified=0,independent=11,paired=16)
    assert "没有命中" in report.render(data) and "限定修改" in report.render(data)


def test_selected_cases_are_explicitly_post_measurement_only(data):
    html=report.render(data)
    for k in ("P035","P040","P051","P052","P070","人工复核","未改分","配件","不同页"):
        assert k in html
    assert "机会均等" not in html
    assert "生产已通过" not in html


def test_total_fits_its_card_and_no_wrap():
    html=report.render({})
    assert re.search(r"\.totals strong\{[^}]*white-space:nowrap",html)
    assert "总分最高" not in html
