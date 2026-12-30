"""TEST-193 / SC-193 运行多轮页真实脚本，截住冲突后的设备确认，观测输入框和副作用。"""
import json
import os
import re
import subprocess

import pytest

from knowledge.test.query.test_followup_page import _MODE
from knowledge.test.query.test_memory_preview import _template

_DRAFT = "  希望保留的手写条件\n  75 Hz  "
_SID = "a" * 48
_VERSION = "9007199254740993"
_KEY = "12345678-1234-1234-1234-123456789abc"

_SCRIPT = r"""
const vm = require('node:vm');
const x = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
const posts = [], reads = [], writes = [], streams = [];
const saved = {session_id:x.sid, generation:4, pending:null};
const tick = () => new Promise(resolve=>setImmediate(resolve));
let resume, closed = 0;
const wait = new Promise(resolve=>{resume=resolve});
function element(tag, dataset={}) {
  return {tag, dataset, value:'', children:[], isConnected:true, handlers:{},
    append(...nodes){this.children.push(...nodes)}, replaceChildren(...nodes){this.children=nodes},
    cloneNode:()=>element('svg'), addEventListener(k,f){this.handlers[k]=f},
    querySelectorAll:()=>[], setAttribute(){}, removeAttribute(){}, scrollIntoView(){}, focus(){}};
}
const dom = Object.fromEntries(x.ids.map(id=>[id, element('div')]));
const q = dom.query, sample = element('button', {query:x.sample});
const fixed = element('button', x.example);
const reply = (status,body,ver) => ({status,ok:status>=200 && status<300,json:async()=>body,
  headers:{get:k=>k==='X-Device-Version'?ver:null}});
const ctx = vm.createContext({
  document:{getElementById:id=>dom[id], createElement:element, createTextNode:element,
    querySelectorAll:s=>s==='[data-query]'?[sample]:s==='[data-'+x.kind+']'?[fixed]:[],
    addEventListener(){}}, window:{addEventListener(){}}, AbortSignal,
  confirm:()=>true, crypto:{randomUUID:()=>x.key},
  sessionStorage:{getItem:()=>x.first?null:JSON.stringify(saved),
    setItem:(k,v)=>writes.push([k,JSON.parse(v)]), removeItem(){writes.push(null)}},
  EventSource:class {
    constructor(path){streams.push(path);setImmediate(()=>this.onerror())}
    addEventListener(){} close(){closed++}
  },
  fetch:async(path,options)=>{
    if (options.method==='POST') {
      posts.push([path,JSON.parse(options.body),options.headers]);
      if (x.network) throw Error(x.network);
      return reply(x.post,{session_id:x.sid,generation:4,task_id:'q_'+'c'.repeat(32),
        status:'completed',error:'',outcome:'clarify',answer:'待补充'});
    }
    reads.push([options.method||'GET',path]);
    if (options.method==='DELETE') return reply(x.clear,{generation:5,status:'pending'});
    if (!posts.length) return reply(200,{generation:4,target:x.target},x.version);
    await wait;
    return reply(x.focus,{generation:x.generation,target:x.changed?null:x.target},x.after);
  }
});
const content = node=>[node.textContent,...node.children.map(content)].join(' ');
(async()=>{
  vm.runInContext(x.script,ctx,{timeout:1000});
  await tick();
  dom.stream.checked=x.stream;
  const write = text=>{q.value=text;q.handlers.input()};
  if (x.source==='trial') dom.fills.children.find(n=>n.tag==='button').onclick();
  if (x.source==='fixed') fixed.onclick();
  if (x.edit) write(x.draft);
  const before=q.value;
  if (x.source==='sample') sample.onclick();
  else dom.form.onsubmit({preventDefault(){}});
  await tick(); await tick();
  const waiting=[q.value,q.readOnly,dom.send.disabled];
  if (x.newer) write(x.newer);
  resume();
  await tick(); await tick();
  const message=content(dom.notice)+' '+content(dom.dialog);
  const after=q.value;
  if (x.clear) await dom.clearSession.onclick();
  process.stdout.write(JSON.stringify({before,waiting,after,latest:q.value,blocked:q.readOnly,message,
    posts,reads,writes,streams,closed}));
})();
"""


def _exercise(*, source="manual", stream=False, edit=True, changed=False,
              first=False, generation=4, post=409, focus=200, network="", newer="", kind="followup",
              version_after=None, clear=None):
    page, html = _template()
    script, = re.findall(r"<script>(.*?)</script>", html, re.S)
    sample = page.prompts[0]
    example = re.search(fr'data-{kind}="([^"]+)"', html)[1]
    payload = dict(ids=list(page.ids), script=script, target=None if source == "fixed" else _MODE,
                   sample=sample, example={kind: example}, kind=kind, sid=_SID, draft=_DRAFT,
                   source=source, stream=stream, edit=edit, changed=changed, first=first,
                   generation=generation, post=post, focus=focus, network=network, newer=newer,
                   clear=clear, key=_KEY, version=_VERSION, after=version_after if version_after is not None else
                   ("9007199254740994" if changed else _VERSION))
    env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "WINDIR") if k in os.environ}
    run = subprocess.run(["node", "-e", _SCRIPT], input=json.dumps(payload), env=env,
                         encoding="utf-8", capture_output=True, check=True, timeout=10)
    trace = json.loads(run.stdout)
    assert len(trace["posts"]) == 1
    path, body, headers = trace["posts"][0]
    assert path == "/query"
    sent = sample if source == "sample" else trace["before"].strip()
    assert sent and body == {"query": sent, "is_stream": stream, **({} if first else {"session_id": _SID})}
    if first:
        assert "If-Match" not in headers and "X-Device-Version" not in headers
    else:
        assert headers["If-Match"] == "4" and headers["X-Device-Version"] == _VERSION
    reads = 0 if first else 1 if post in (401, 403, 404) else 2
    operations = [["GET", f"/history/{_SID}/focus"]] * reads
    allowed = [dict(session_id=_SID, generation=n, pending=None) for n in (4, generation)]
    if clear:
        operations.append(["DELETE", f"/history/{_SID}"])
        pending = dict(key=_KEY, generation=4, version=payload["after"])
        allowed.extend(dict(session_id=_SID, generation=n, pending=pending) for n in (4, 5))
    assert trace["reads"] == operations
    for key, value in trace["writes"]:
        assert key == "shopkeeper.memory.v1"
        assert value in allowed
    expected = ["/stream/q_" + "c" * 32] if stream and post == 200 else []
    assert trace["streams"] == expected and trace["closed"] == len(expected)
    return trace


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("changed", [False, True])
def test_focus_draft_confirmed(stream, changed):
    """TEST-193 / SC-193 只有确认同会话同代次后才恢复完整原文，设备更新也要提示核对。"""
    trace = _exercise(stream=stream, changed=changed)
    assert trace["waiting"] == ["", True, True]
    assert trace["after"] == _DRAFT and not trace["blocked"]
    assert re.search(r"核对|核实|确认|检查|复核", trace["message"])


@pytest.mark.parametrize("source,kind", [
    ("trial", "followup"), ("fixed", "dock"), ("fixed", "followup"), ("fixed", "replan"),
])
@pytest.mark.parametrize("edit", [False, True])
def test_focus_draft_fill(source, kind, edit):
    """TEST-193 / SC-193 试填本身不恢复，编辑后按手写处理。"""
    trace = _exercise(source=source, kind=kind, edit=edit, stream=True)
    assert trace["waiting"] == ["", True, True]
    assert trace["after"] == (_DRAFT if edit else "")


@pytest.mark.parametrize("case", [
    dict(first=True), dict(first=True, stream=True), dict(generation=5), dict(generation=3),
    dict(post=401), dict(post=403), dict(post=404), dict(post=503),
    dict(focus=401), dict(focus=403), dict(focus=404), dict(focus=409), dict(focus=503),
    dict(version_after="01"), dict(network="timeout"), dict(network="409"),
    dict(post=200), dict(post=200, stream=True), dict(post=200, stream=True, focus=401),
    dict(post=200, stream=True, focus=409),
])
def test_focus_draft_not_restored(case):
    """TEST-193 / SC-193 首问、未确认、失权、换代、网络异常、已接单或 SSE 断连都不重填。"""
    trace = _exercise(**case)
    assert trace["after"] == ""
    if case.get("post") in (401, 403, 404) or "focus" in case or "version_after" in case:
        assert trace["blocked"]


@pytest.mark.parametrize("edit", [False, True])
def test_focus_draft_sample(edit):
    """TEST-193 / SC-193 快捷提问冲突只核对设备，不把样例写入输入框或替换无关草稿。"""
    trace = _exercise(source="sample", edit=edit, changed=True)
    draft = _DRAFT if edit else ""
    assert trace["waiting"] == [draft, True, True]
    assert trace["after"] == draft


def test_focus_draft_no_overwrite():
    """TEST-193 / SC-193 读回响应迟到时不覆盖新输入。"""
    trace = _exercise(newer="稍后核对另一台设备")
    assert trace["after"] == "稍后核对另一台设备"


@pytest.mark.parametrize("status", [202, 409])
def test_focus_draft_clear(status):
    """TEST-193 / SC-193 清理前主动丢弃已恢复的手写内容，清理待确认或发生冲突也不带回。"""
    trace = _exercise(clear=status, changed=True)
    assert trace["after"] == _DRAFT
    assert trace["latest"] == "" and trace["blocked"]
