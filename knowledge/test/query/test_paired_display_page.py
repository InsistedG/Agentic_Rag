"""SC-424 / TEST-424 · 在 Node 执行比较页代码，交付使用实际接口的 24 组结果。"""
import re
from pathlib import Path
from itertools import permutations

import pytest

from knowledge.test.query.test_manual_memory_page import execute
from knowledge.test.query.test_paired_display_preview import client, BODY, HIGH, PAGE


def page():
    return Path(__file__).with_name("paired_display_lab.html").read_text("utf8")


def test_accessible_pair_page():
    body = page()
    for key in ("模拟", "手册", "1080p", "原片", "viewport", "@media", "prefers-reduced-motion",
                ":focus-visible", 'role="status"', 'for="left"', 'for="right"', 'for="hz"', "<svg", "交换"):
        assert key in body
    for script in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(",
                   "sessionStorage", "localStorage", "http:", "https:", "window.open"):
        assert script not in body


DOM = r"""
const vm=require("node:vm"),data=JSON.parse(require("fs").readFileSync(0,"utf8"));
const nodes={}, requests=[], timers=[];
class Element {
  constructor(tag){this.tag=tag;this.children=[];this.dataset={};this.hidden=false;this.disabled=false}
  set innerHTML(value){throw Error("html injection")}
  set textContent(t){this.children=[t]}
  get textContent(){return this.children.map(x=>typeof x==="object"?x.textContent:x).join(" ")}
  replaceChildren(...kids){this.children=kids}
  append(...kids){this.children.push(...kids)}
  setAttribute(k,v){this[k]=v}
  addEventListener(k,f){this["on"+k]=f}
}
const el=id=>nodes[id]??=new Element(id);
const document={getElementById:el,createElement:tag=>new Element(tag)};
el("left").value="D1";el("right").value="D2";el("hz").value="75";
const env={document,AbortController,
 setTimeout:(fn,ms)=>{let t={fn,ms};timers.push(t);return t},clearTimeout:t=>{if(t)t.off=true},
 fetch:(url,opts)=>new Promise(resolve=>requests.push({url,opts,resolve}))};
vm.runInNewContext(data.src,env,{timeout:1000});
function submit(){el("pair").onsubmit({preventDefault(){}})}
function change(id,value){el(id).value=value;el(id).onchange()}
function snapshot(){return [el("a").textContent,el("b").textContent,el("status").textContent,
                          requests.length,el("compare").disabled]}
async function answer(i,r,ok=true){
 requests[i].resolve({ok,status:ok?200:503,json:async()=>r});await new Promise(done=>setImmediate(done))
}
(async()=>{BODY})().then(result=>process.stdout.write(JSON.stringify(result)));
"""


def run(body, **data):
    scripts = re.findall(r"<script>(.*?)</script>", page(), re.S)
    assert len(scripts) == 1
    return execute(DOM.replace("BODY", body), dict(src=scripts[0], **data))


def test_matrix_page(client):
    assert client.get(PAGE).text == page()
    cases = []
    for a, b in permutations(HIGH, 2):
        for hz in (60, 75):
            req = dict(left=a, right=b, hz=hz)
            cases.append(dict(req=req, res=client.post("/query", json=req).json()))
    snapshots = run("""
const results=[];
for(const [i,test] of data.cases.entries()){
 change("left",test.req.left);change("right",test.req.right);change("hz",String(test.req.hz));
 submit();await answer(i,test.res);
 results.push([requests[i].url,JSON.parse(requests[i].opts.body),...snapshot()]);
}
return results;""", cases=cases)
    for case, (url, body, a, b, status, total, disabled) in zip(cases, snapshots, strict=True):
        assert url == "/query" and case["req"] == body and not disabled
        for side, text in zip(case["res"]["rows"], (a, b), strict=True):
            assert side["dock"] in text
            assert {"yes": "可行", "no": "不可行", "unknown": "依据不足", "conflict": "手册有冲突"}[side["outcome"]] in text
            assert case["res"]["mode"] in text
            for item, clips in side["evidence"].items():
                assert item in text
                for clip in clips:
                    assert clip["text"] in text
                    assert text.count(clip["chunk_id"]) == len(clips)
            assert str(side["attempts"])+" 次检索" in text and str(side["rounds"])+" 轮补查" in text
            if side["outcome"] == "unknown":
                assert "未找到" in text


def test_swap_and_invalidate(client):
    res = client.post("/query", json=BODY).json()
    rows = run("""
const before=snapshot();submit();submit();await answer(0,data.res);const first=snapshot();
el("swap").onclick();const next=snapshot();submit();
const req=JSON.parse(requests[1].opts.body);change("hz","60");await answer(1,data.res);
const stale=snapshot();change("left","D1");change("right","D1");submit();
return [before,first,next,req,stale,snapshot()];""", res=res)
    start, first, swapped, req, late, same = rows
    assert start[3] == 0 and first[3] == 1 and "原片" in first[0]
    assert req == {"left": "D2", "right": "D1", "hz": 75}
    assert same[3] == late[3] == 2 and "不同" in same[2]
    for shot in (start, swapped, late, same):
        assert all("原片" not in s and "可行" not in s for s in shot[:2])


@pytest.mark.parametrize("fault", ["error", "timeout", "missing", "wrong", "mode", "moved", "incomplete"])
def test_fail_closed_and_retry(client, fault):
    result = client.post("/query", json=BODY).json()
    rows = run("""
submit();const bad=JSON.parse(JSON.stringify(data.res)),f=data.fault;
if(f==="missing")bad.rows.pop();
if(f==="wrong")bad.rows.reverse();
if(f==="mode")bad.mode="1080p 60Hz";
if(f==="moved")bad.rows[1].evidence=bad.rows[0].evidence;
if(f==="incomplete")bad.rows[1].evidence.H1=[];
if(f==="timeout")for(const t of timers)if(!t.off)t.fn();
await answer(0,bad,f!=="error");const failed=snapshot();submit();await answer(1,data.res);
return [failed,snapshot()];""", fault=fault, res=result)
    failed, recovered = rows
    assert all("原片" not in s and "可行" not in s for s in failed[:2])
    assert failed[3] == 1 and not failed[4] and "重试" in failed[2]
    assert recovered[3] == 2 and "不可行" in recovered[0] and "原片" in recovered[1]
