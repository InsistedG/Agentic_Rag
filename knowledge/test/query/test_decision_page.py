"""独立决策页的实际脚本。Node 只替代 DOM、网络与计时。"""
import json
import os
import subprocess

import pytest

from knowledge.test.query.decision_preview import create_preview, page
from knowledge.test.query.decision_samples import chain
from knowledge.test.query.test_decision_preview import ORIGIN, preview, send


_SCRIPT = r"""
const {html,stream,result,scenario} = JSON.parse(require('node:fs').readFileSync(0,'utf8'));
class Element {
  constructor(){this.children=[];this.text='';this.events={}}
  set textContent(s){this.text=String(s);this.children=[]}
  get textContent(){return this.text+this.children.map(c=>c.textContent??c).join('')}
  append(...items){this.children.push(...items)}
  replaceChildren(...items){this.children=items;this.text=''}
  cloneNode(){return new Element()}
  addEventListener(type,fn){this.events[type]=fn}
  setAttribute(){} removeAttribute(){} focus(){}
}
const n=Object.fromEntries(Array.from(html.matchAll(/\bid="([\w-]+)"/g),m=>[m[1],new Element()]));
const document={getElementById:id=>n[id],createElement:()=>new Element(),createTextNode:s=>s,
  addEventListener(){},querySelectorAll:()=>[n.send,n.reset,n.stream]};
let source, timer, response;
class Source extends Element {
  constructor(){super();source=this}
  close(){this.closed=true}
  fire(type,data){this.events[type]?.({data:JSON.stringify(data)})}
}
require('node:vm').runInNewContext(html.match(/<script>([\s\S]*?)<\/script>/)[1],{
  document,window:{innerWidth:850},AbortSignal,EventSource:Source,
  fetch:async()=>({ok:true,json:async()=>response}),
  setTimeout:fn=>{timer=fn},clearTimeout:()=>{timer=null}
},{timeout:1000});
function submit(streaming,data){
  n.question.value='合成查询';n.stream.checked=streaming;
  response={session_id:'a'.repeat(48),...(streaming?{task_id:'q_'+'b'.repeat(32)}:data)};
  return n.form.onsubmit({preventDefault(){}});
}
(async()=>{
  const task=submit(stream,result);
  await new Promise(resolve=>setImmediate(resolve));
  const text=()=>n.dialog.textContent;
  let progress='';
  if(stream){
    source.fire('progress',{done_list:['路径与取证','PRIVATE'],running_list:['核对必要条件','草稿']});
    source.fire('delta',{answer:'草稿'});
    progress=text();
    if(scenario==='error')source.onerror();
    else if(scenario==='timeout')timer();
    else source.fire('final',result);
  }
  await task;
  const first=text(), locked=n.send.disabled;
  const retry=submit(false,{status:'completed',error:'',outcome:'direct',done_list:['路径与取证'],
    running_list:[],answer:'你好，可以问我设备接口和双屏接法。'});
  if(source){
    source.fire('progress',{done_list:['定向补查 2']});
    source.fire('final',{...result,answer:'迟到正文'});
    source.onerror();
  }
  await retry;
  console.log(JSON.stringify({progress,first,locked,after:text(),closed:!stream||(source.closed&&!timer)}));
})().catch(error=>{console.error(error);process.exitCode=1});
"""


def _replay(result, stream, scenario=""):
    params = dict(html=page(), result=result, stream=stream, scenario=scenario)
    proc = subprocess.run(["node", "-e", _SCRIPT], input=json.dumps(params), timeout=10,
                          env={k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "WINDIR") if k in os.environ},
                          capture_output=True, encoding="utf-8")
    assert proc.returncode == 0, proc.stderr
    ui = json.loads(proc.stdout)
    assert ui["closed"] and not ui["locked"]
    assert "你好，可以问我设备接口和双屏接法。" in ui["after"]
    return ui


_ANSWER = "已核实的接口规格\n\nA1 有两个 USB-A 接口和一个 HDMI 接口。〔A1 · 原片 9007199254740993〕"
_DONE = ["路径与取证", "核对必要条件", "整理可见证据", "核验陈述和来源", "答案已核验"]
_GOOD = dict(status="completed", error="", outcome="facts", answer=_ANSWER, done_list=_DONE, running_list=[])


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("bad", [
    dict(status="failed"), dict(error="PRIVATE"), dict(outcome="failed"), dict(outcome="unrecognized"),
    dict(running_list=["核验陈述和来源"]), dict(done_list=["路径与取证"]),
    dict(done_list=[*_DONE, "保守退出"]), dict(outcome="yes"),
    dict(answer="已核实的接口规格\n\n无出处的草稿"),
    dict(answer=_ANSWER.replace("9007199254740993", "9223372036854775808")),
    dict(outcome="unknown", done_list=["路径与取证", "保守退出"]),
    dict(outcome="unknown", done_list=["保守退出"], answer="可以连接。"),
    dict(outcome="direct", done_list=["路径与取证"], answer="可以连接。"),
    dict(outcome="clarify", done_list=["路径与取证"], answer="请补充或确认刷新率。\n草稿"),
    dict(answer=_ANSWER + "\n\n草稿"),
    dict(outcome="clarify", done_list=["路径与取证"], answer="请补充或确认PRIVATE。"),
    dict(outcome="unknown", answer="资料不足，尚无法确认。\n\n草稿"),
])
def test_decision_page_reject(stream, bad):
    """TEST-098 / SC-098 同步或流式异常终态不展示未核验正文，并可再次提问。"""
    ui = _replay({**_GOOD, **bad}, stream)
    assert "本次查询未完成" in ui["first"]
    assert all(s not in ui["after"] for s in ("PRIVATE", "草稿", "已核实的接口规格", "可以连接"))


@pytest.mark.parametrize("scenario", ["final", "error", "timeout"])
def test_decision_page_progress(scenario):
    """TEST-098 / SC-098 安全进度可见，断流、超时与成功终态都应忽略迟到帧。"""
    ui = _replay(_GOOD, True, scenario)
    assert "核对必要条件" in ui["progress"] and "路径与取证" in ui["progress"]
    assert all(s not in ui["progress"] for s in ("PRIVATE", "草稿", "原片"))
    assert ui["after"].startswith(ui["first"]) and "迟到正文" not in ui["after"]
    assert ("9007199254740993" if scenario == "final" else "本次查询未完成") in ui["first"]


@pytest.mark.parametrize("scenario", ["final", "error", "timeout"])
def test_decision_page_late(scenario):
    """TEST-098 / SC-098 旧订阅即使在下一次提交中继续推送受控进度，也不能篡改之前的记录。"""
    ui = _replay(_GOOD, True, scenario)
    assert ui["after"].startswith(ui["first"]) and "定向补查 2" not in ui["after"]


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("query", [
    *(chain(f"D{i}").question for i in range(1, 6)), "对比 A1 和 B2 的接口", "C1 有哪些接口？",
    "H1 通过扩展坞同时连接 S1 和 S2，1080p 75Hz 可行吗？", "你好",
])
def test_decision_page_host(isolated, monkeypatch, stream, query):
    """TEST-098 / SC-098 用真实隔离宿主生成的终态执行页面脚本，保留原句和完整十进制原片号。"""
    with preview(create_preview(monkeypatch, ORIGIN)) as client:
        result = send(client, query, stream)
    assert result["status"] == "completed"
    ui = _replay(result, stream)
    for line in result["answer"].splitlines():
        assert line.replace("〔", "").replace("〕", "") in ui["first"]


@pytest.mark.parametrize("stream", [False, True])
def test_decision_page_fallback(stream):
    """TEST-098 / SC-098 正常保守退出不能当成查询中断，过程列表中只保留受控名称。"""
    result = dict(_GOOD, outcome="unknown", answer="资料未通过核验，尚无法确认。",
                  done_list=[*_DONE[:-1], "PRIVATE", "保守退出"])
    ui = _replay(result, stream)
    assert result["answer"] in ui["first"] and "PRIVATE" not in ui["first"]
