"""TEST-202 / SC-202 用隔离 ASGI 的真实响应驱动整页脚本，按原片逐条核对检索来源。"""
import json
import os
import re
import subprocess

import pytest

from knowledge.test.query.decision_samples import chain
from knowledge.test.query.test_memory_preview import ORIGIN, _dock_headers, _template, client, create_preview
from knowledge.test.query.test_replan_delivery import FULL


# 每个场景都从合成目录独立计算期望的编号和正文，不依赖后端投影顺序或步骤数量。
_NEW = {"H1": 1, "D2": 1, "S5": 2, "S6": 3}
_CASES = [
    (FULL, "yes", _NEW),
    ("再查一下", "yes", _NEW),
    ("更正为 D4", "no", {"H1": 1, "D4": 2, "S5": 2}),
    ("再查一下", "clarify", {}),
    (chain("D5").question, "conflict", {"H1": 1, "D5": 1, "S1": 1, "S2": 1}),
    (chain("D3").question, "unknown", {"H1": 1, "S1": 1, "S2": 1}),
]
_CHANNELS = {1: "embedding", 2: "hyde", 3: "kg"}


def _capture(c, stream):
    rows, sid, focus = [], None, None
    for index, (query, outcome, _) in enumerate(_CASES):
        realtime = stream if index % 2 == 0 else not stream
        payload = dict(query=query, is_stream=realtime)
        if sid:
            payload["session_id"] = sid
        post = c.post("/query", json=payload, headers=_dock_headers(focus) if focus else {})
        assert post.status_code == 200
        receipt = post.json()
        sid = sid or receipt["session_id"]
        assert receipt["session_id"] == sid
        frames, result = [], receipt
        if realtime:
            response = c.get("/stream/" + receipt["task_id"])
            assert response.status_code == 200
            frames = re.findall(r"^event: (\w+)\ndata: (.+)$", response.text, re.M)
            assert frames[-1][0] == "final" and sum(t == "final" for t, _ in frames) == 1
            assert any(t == "progress" for t, _ in frames)
            assert all("citation_origins" not in data for _, data in frames[:-1])
            result = json.loads(frames[-1][1])
        assert result["status"] == "completed" and result["outcome"] == outcome
        focus = c.get(f"/history/{sid}/focus")
        assert focus.status_code == 200
        rows.append(dict(payload=payload, receipt=receipt, frames=frames, result=result,
                         focus=focus.json(), headers=dict(focus.headers)))
    return rows


_REPLAY = r"""
const vm=require('node:vm'), assert=require('node:assert/strict');
const {ids,script,rows}=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
function element(tag){
  return {tag, children:[], value:'', textContent:'', handlers:{}, isConnected:true,
    append(...nodes){for(const n of nodes){n.parent=this;this.children.push(n)}},
    replaceChildren(...nodes){this.children=[];this.append(...nodes)},
    after(node){
      const siblings=this.parent.children;
      node.parent=this.parent;
      siblings.splice(siblings.indexOf(this)+1,0,node);
    },
    get firstElementChild(){return this.children[0]},
    querySelectorAll(selector){
      assert.equal(selector,'.proof small');
      return proofs(this).flatMap(p=>p.children.filter(n=>n.tag==='small'));
    },
    addEventListener(name,fn){this.handlers[name]=fn},cloneNode:()=>element('svg'),
    scrollIntoView(){}, removeAttribute(){}, focus(){}};
}
const proofs=body=>body.children.filter(p=>p.className?.split(' ').includes('proof'));
const dom=Object.fromEntries(ids.map(id=>[id,element(id)]));
const answers=()=>dom.dialog.children.filter(n=>n.tag==='article').map(a=>a.children.at(-1));
let row, calls;
const ctx=vm.createContext({
  document:{getElementById:id=>dom[id],createElement:element,createTextNode:element,
    querySelectorAll:()=>[],addEventListener(){}},window:{addEventListener(){}},
  sessionStorage:{getItem:()=>null,setItem(){}},AbortSignal,setTimeout:()=>1,clearTimeout(){},
  fetch:async(path,options)=>{
    calls.push(path);
    const post=options.method==='POST';
    if(post) assert.deepEqual(JSON.parse(options.body),row.payload);
    return {status:200,ok:true,json:async()=>post?row.receipt:row.focus,
      headers:{get:k=>row.headers[k.toLowerCase()]??null}};
  },
  EventSource:class {
    constructor(path){
      calls.push(path);
      this.handlers={};
      setImmediate(()=>{
        for(const [event,data] of row.frames){
          if(event==='progress') assert.equal(proofs(answers().at(-1)).length,0);
          this.handlers[event]?.({data});
        }
      });
    }
    addEventListener(k,f){this.handlers[k]=f}
    close(){calls.push('close')}
  }
});
(async()=>{
  vm.runInContext(script,ctx,{timeout:1000});
  const tick=()=>new Promise(r=>setImmediate(r));
  await tick();
  for(row of rows){
    calls=[];
    dom.stream.checked=row.payload.is_stream;
    dom.query.value=row.payload.query;
    dom.query.handlers.input();
    dom.form.onsubmit({preventDefault(){}});
    while(dom.newSession.disabled) await tick();
    assert.deepEqual(calls,['/query',...(row.frames.length?['/stream/'+row.receipt.task_id,'close']:[]),
      '/history/'+row.receipt.session_id+'/focus']);
  }
  // 完成全部提交再检查每一轮，避免新答案重绘或污染旧标签。
  const shown=answers().map(body=>({
    title:body.firstElementChild.textContent,
    citations:proofs(body).map(p=>({text:p.textContent,source:p.children[0].textContent,
      labels:p.children.filter(n=>n.tag==='span').map(n=>n.textContent)}))
  }));
  process.stdout.write(JSON.stringify(shown));
})();
"""


@pytest.mark.parametrize("stream", [False, True])
def test_citation_origin_roundtrip(isolated, monkeypatch, stream):
    """TEST-202 / SC-202 同一会话交替同步和 SSE，反证、冲突与缺证不串用前轮标签。"""
    app = create_preview(monkeypatch, ORIGIN)
    with client(app) as c:
        page, _ = _template()
        script, = re.findall(r"<script>(.*?)</script>", c.get("/front/chat.html").text, re.S)
        rows = _capture(c, stream)
    env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "WINDIR") if k in os.environ}
    proc = subprocess.run(["node", "-e", _REPLAY], input=json.dumps(dict(ids=list(page.ids), script=script,
                                                                       rows=rows)), env=env, timeout=10,
                          encoding="utf-8", capture_output=True, check=True)
    shown = json.loads(proc.stdout)
    lab = app.state.lab
    for turn, row, (_, _, devices) in zip(shown, rows, _CASES, strict=True):
        result = row["result"]
        assert turn["title"] == result["answer"].splitlines()[0]
        expected = {}
        for item, number in devices.items():
            for sentence in lab.catalog(item, _CHANNELS[number]):
                key = str(lab.entry(item, sentence)["chunk_id"])
                assert int(key) > 2**53
                expected[item, key] = (sentence, number)
        assert len(turn["citations"]) == len(expected) == len(devices) + int("D5" in devices)
        for proof in turn["citations"]:
            item, key = proof["source"].split(" · 原片 ")
            sentence, number = expected.pop((item, key))
            assert proof["text"] == sentence and f"{sentence}〔{proof['source']}〕" in result["answer"]
            assert len(proof["labels"]) == 1, (item, key, proof["labels"])
            label, = proof["labels"]
            for index, (channel, phase) in enumerate([("向量", "首轮"), ("HyDE", "补查 1"), ("图谱", "补查 2")], 1):
                assert (channel in label) == (phase in label) == (index == number)
            origins = [o for o in result["citation_origins"] if (o["item"], o["chunk_id"]) == (item, key)]
            assert origins == [dict(item=item, chunk_id=key, hits=[dict(channel=_CHANNELS[number], round=number)])]
        assert not expected
