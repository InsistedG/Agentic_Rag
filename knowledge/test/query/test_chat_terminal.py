"""TEST-221 / SC-221 运行主聊天页原始脚本，仅替换浏览器环境、时间和传输。"""
import json
import os
from pathlib import Path
import re
import subprocess

import pytest


_REPLAY = r"""
const vm = require('node:vm'), assert = require('node:assert/strict');
const {markup, script, stream, scenario} = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));

// 用页面自身生成的标签建立节点树。消息、进度、正文和错误均由页面代码绘制。
const ids = {}, requests = [], channels = [], storage = new Map();
class Target {
  handlers = {};
  addEventListener(key, fn) { this.handlers[key] = fn; }
  removeEventListener(key, fn) { if (this.handlers[key] === fn) delete this.handlers[key]; }
  emit(key, event={}) { (this.handlers[key] ?? this['on'+key])?.(event); }
}
class Element extends Target {
  children = []; style = {}; value = ''; className = ''; disabled = false; text = '';
  constructor(tag) { super(); this.tag = tag; }
  appendChild(n) { this.children.push(n); n.parent = this; return n; }
  insertBefore(n, first) { this.children.unshift(n); n.parent = this; }
  get firstChild() { return this.children[0]; }
  remove() { if (this.parent) this.parent.children = this.parent.children.filter(n => n !== this); }
  removeAttribute(k) { delete this[k]; }
  setAttribute(k,v) { this[k] = v; }
  focus() {}
  get textContent() { return this.text + this.children.map(n=>n.textContent).join(''); }
  set textContent(v) { this.children = []; this.text = String(v); }
  get outerHTML() { return '<'+this.tag+'>'+this.textContent+'</'+this.tag+'>'; }
  set innerHTML(v) { this.textContent = ''; this.insertAdjacentHTML('beforeend', v); }
  insertAdjacentHTML(_, html) {
    const path = [this];
    for (const token of html.match(/<[^>]+>|[^<]+/g) ?? []) {
      if (token.startsWith('</')) { path.pop(); continue; }
      if (!token.startsWith('<')) { path.at(-1).text += token; continue; }
      const tag = token.match(/^<(\w+)/)?.[1];
      if (!tag) continue;
      const node = path.at(-1).appendChild(new Element(tag));
      node.className = token.match(/\bclass="([^"]+)"/)?.[1] ?? '';
      const id = token.match(/\bid="([^"]+)"/)?.[1];
      if (id) ids[id] = node;
      if (!['input','img','br','hr'].includes(tag)) path.push(node);
    }
  }
  querySelectorAll(selector) {
    const [name, ...tail] = selector.split(' '), [tag, ...classes] = name.split('.');
    const result = [];
    for (const el of this.children) {
      if ((!tag || tag === el.tag) && classes.every(k=>el.className.split(' ').includes(k)))
        result.push(...(tail.length ? el.querySelectorAll(tail.join(' ')) : [el]));
      result.push(...el.querySelectorAll(selector));
    }
    return result;
  }
  querySelector(s) { return this.querySelectorAll(s)[0] ?? null; }
}
const document = new Element('body');
document.innerHTML = markup;
document.getElementById = id => ids[id] ?? null;
document.createElement = tag => new Element(tag);
const {send, btnClear, streamToggle, input, chat} = ids;
const session = {session_id:'a'.repeat(48), generation:1};
const good = {status:'completed', answer:'RESULT', error:'', outcome:'answer', done_list:[], running_list:[]};
const faults = {
  failed:{...good, status:'failed', answer:'', error:'query_failed', outcome:'failed'},
  residue:{...good, status:'failed', answer:'PRIVATE'},
  conflict:{...good, error:'PRIVATE_ERROR'}, missing:{answer:'PRIVATE'},
  empty:{...good, answer:'  '}, object:{...good, answer:{value:'PRIVATE'}},
};
const terminal = faults[scenario] ?? good;
const tick = () => new Promise(resolve=>setImmediate(resolve));
let now = 0, seq = 0;
const timers = new Map();
function timeout(fn, delay) { timers.set(++seq, {at:now+delay, fn}); return seq; }
async function advance(ms) {
  const end = now + ms;
  while (timers.size) {
    const [id, timer] = [...timers].sort((a,b)=>a[1].at-b[1].at)[0];
    if (timer.at > end) break;
    now = timer.at;
    timers.delete(id);
    timer.fn();
    await tick();
  }
  now = end;
}
class Source extends Target {
  constructor(url) { super(); this.url=url; this.closed=false; channels.push(this); }
  close() { this.closed=true; }
  // 已进入事件队列的回调可能在 close 之后到达。
  frame(kind, payload) { this.emit(kind, {data:JSON.stringify(payload)}); }
}
const task = index => 'q_' + String(index).padStart(32,'0');
const context = vm.createContext({
  document, URL, AbortController, AbortSignal, location:{origin:'https://testserver'},
  localStorage:{getItem:k=>storage.get(k)??null, setItem:(k,v)=>storage.set(k,v), removeItem:k=>storage.delete(k)},
  setTimeout:timeout, clearTimeout:id=>timers.delete(id), EventSource:Source,
  Date:class extends Date {static now(){return now;}},
  fetch:async (url, options) => {
    const nth = requests.push({url, options});
    if (scenario==='transport') throw new Error('PRIVATE_NETWORK');
    return {ok:true, status:200, json:async()=>{
      if (!stream && scenario==='invalid') throw new SyntaxError('PRIVATE_JSON');
      return stream ? {...session, task_id:task(nth)} : {...session, ...terminal};
    }};
  }
});
async function ask(index) {
  input.value = '第'+index+'问';
  streamToggle.checked = stream;
  send.emit('click');
  await tick();
  assert.equal(requests.length, index);
  const {url, options} = requests.at(-1);
  assert.equal(new URL(url,context.location.origin).pathname, '/query');
  assert.equal(options.method,'POST');
  const payload = JSON.parse(options.body);
  assert.equal(payload.query,'第'+index+'问');
  assert.equal(payload.is_stream,stream);
  assert.equal(payload.session_id,index===1 ? undefined : session.session_id);
  if (stream) {
    assert.equal(channels.length,index);
    assert.equal(new URL(channels.at(-1).url,context.location.origin).pathname,'/stream/'+task(index));
  }
}
const bubble = () => chat.querySelectorAll('.msg.bot').at(-1).querySelector('.bubble');
const body = () => bubble().text + bubble().children.filter(n=>n.tag!=='details').map(n=>n.textContent).join('');
function released() {
  assert.ok(!send.disabled && !input.disabled && !streamToggle.disabled,'发送控件未释放');
  if (storage.has('kb_session_id')) assert.ok(!btnClear.disabled,'清空仍锁定');
  const typing = bubble().querySelector('.typing');
  assert.ok(!typing || typing.hidden || typing.style.display==='none','终态后不能继续显示生成中');
  assert.doesNotMatch(body(), /DRAFT|PRIVATE|query_failed/);
}
function failed() {
  released();
  assert.match(body(), /[\u4e00-\u9fff]/, '需要中文失败提示');
  assert.doesNotMatch(body(), /RESULT|已完成/);
  assert.doesNotMatch(bubble().textContent, /状态：已完成/);
}
(async()=>{
  vm.runInContext(script, context, {timeout:1000});
  await tick();
  await ask(1);
  if (stream) {
    const source = channels[0];
    assert.ok(send.disabled);
    source.frame('delta',{delta:'DRA'});
    source.frame('delta',{delta:'FT'});
    assert.match(body(),/DRAFT/,'旧图增量应继续生效');
    if (scenario==='progress') {
      source.frame('progress',{status:'completed',done_list:['检索']});
      assert.ok(send.disabled && !source.closed,'进度不能结束请求');
      input.value = '保留草稿';
      input.emit('keydown',{key:'Enter',preventDefault(){}});
      await tick();
      assert.equal(input.value,'保留草稿');
      assert.equal(requests.length,1);
    }
    if (scenario==='idle') {
      await advance(89999);
      assert.ok(send.disabled && !source.closed);
      source.frame('progress',{status:'processing',done_list:['检索']});
      await advance(89999);
      assert.ok(send.disabled && !source.closed, '有效进度应续期');
      await advance(1);
    } else if (scenario==='disconnect') source.emit('error');
    else if (scenario==='invalid') source.emit('final',{data:'{PRIVATE_JSON'});
    else if (scenario==='null') source.emit('final',{data:'null'});
    else source.frame('final',terminal);
    await tick();
    assert.ok(source.closed,'终态后必须关闭流');
  }
  if (['ok','progress','late'].includes(scenario)) {
    released();
    assert.equal(body().trim(),'RESULT');
  } else failed();
  if (['late','disconnect','idle'].includes(scenario)) {
    const old = channels[0];
    await ask(2);
    const next = channels[1];
    next.frame('delta',{delta:'第二轮'});
    const snapshot = chat.textContent;
    old.frame('final',{...good,answer:'LATE'});
    old.frame('progress',{status:'completed',done_list:['LATE']});
    old.frame('node_log',{msg:'LATE'});
    old.frame('delta',{delta:'LATE'});
    old.emit('error');
    await tick();
    assert.equal(chat.textContent,snapshot,'旧回调不得改写已交付内容或当前消息');
    assert.ok(send.disabled && !next.closed, '旧流不能解锁新请求');
    next.frame('final',good);
    released();
    assert.equal(body().trim(),'RESULT');
  }
  const count = requests.length;
  await advance(180000);
  assert.equal(requests.length,count,'不能自动重发');
  assert.equal(channels.length,stream ? count : 0);
})().catch(e=>{process.stderr.write(e.stack+'\n');process.exitCode=1});
"""


@pytest.mark.parametrize("stream,scenario", [
    *((stream, case) for stream in (False, True)
      for case in ("ok", "failed", "residue", "conflict", "missing", "empty", "object", "invalid")),
    (False, "transport"),
    *((True, case) for case in ("progress", "null", "disconnect", "idle", "late")),
])
def test_chat_terminal(isolated, stream, scenario):
    """TEST-221 / SC-221 同步与 SSE 共用成功边界，超时和旧回调不能影响下一轮。"""
    page = (Path(__file__).parents[2] / "front/chat.html").read_text(encoding="utf-8")
    markup, script = re.search(r"<body>(.*?)<script>(.*?)</script>", page, re.S).groups()
    env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "WINDIR") if k in os.environ}
    result = subprocess.run(["node", "-e", _REPLAY], input=json.dumps(dict(
        markup=markup, script=script, stream=stream, scenario=scenario)),
        env=env, capture_output=True, encoding="utf-8", timeout=10)
    assert result.returncode == 0, result.stderr
