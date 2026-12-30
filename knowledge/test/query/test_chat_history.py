"""主聊天页面的加载和清理时序。真实脚本，只有合成存储、网络与 DOM。"""
from pathlib import Path
import json
import subprocess

import pytest


_SCRIPT = r"""
const vm = require('node:vm');
const {html, scenario} = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
const sid = 'a'.repeat(48), slot = 'kb_clear_' + sid;
const saved = JSON.stringify({key:'key-original', generation:1});
const storage = new Map([['kb_session_id', sid]]);
if (scenario === 'retry') storage.set(slot, saved);
let reads = 0, prompts = 0, reloads = 0, writes = 0;
const deletes = [], messages = [], alerts = [], timers = [];
const el = {};
function node() {
  return {hidden:false, disabled:false, textContent:'', value:'', listeners:{},
    addEventListener(k,f){this.listeners[k]=f},focus(){},remove(){},
    querySelectorAll(){return []},querySelector(){return node()},appendChild(){}};
}
const document = {getElementById:id=>el[id] ??= node(), querySelectorAll:()=>[],createElement:node};
const done = () => new Promise(resolve=>setImmediate(resolve));
let release;
const hold = new Promise(resolve=>release=resolve);
const reply=(status,data)=>({ok:status>=200 && status<300,status,json:async()=>data});
const ctx=vm.createContext({
  document, setTimeout(){}, clearTimeout(){}, AbortSignal:{timeout(ms){timers.push(ms);return null}},
  location:{origin:'http://example.test',reload(){reloads++}},
  crypto:{randomUUID:()=> 'new-key'}, alert:s=>alerts.push(s), confirm(){prompts++;return true},
  localStorage:{getItem:k=>storage.get(k)??null,setItem:(k,v)=>storage.set(k,v),removeItem:k=>storage.delete(k)},
  fetch:async(url,options={})=>{
    if(options.method==='DELETE'){
      deletes.push([options.headers['If-Match'],options.headers['Idempotency-Key'],storage.get(slot)]);
      if(scenario==='race') storage.set(slot,JSON.stringify({key:'other',generation:3}));
      if(scenario==='pending') return reply(202,{status:'pending',generation:3});
      if(scenario==='conflict') return reply(409,{});
      if(scenario==='lost') throw new Error('private');
      if(scenario==='bad_ack') return reply(200,{status:'failed',generation:3});
      return reply(200,{status:'completed',generation:3});
    }
    if(options.method==='POST'){
      writes++;
      if(scenario==='switch') storage.set('kb_session_id','c'.repeat(48));
      const generation = scenario==='advanced' ? 3 : 2;
      return reply(200,{status:'completed',session_id:sid,generation,answer:'合成结果'});
    }
    reads++;
    if(reads===1){
      if(scenario==='slow') await hold;
      if(scenario==='failed') return reply(503,{});
      if(scenario==='foreign') return reply(200,{session_id:'b'.repeat(48),generation:2,items:[]});
      if(scenario==='shape') return reply(200,{session_id:sid,generation:2,items:[{}]});
      if(scenario==='bad_id') return reply(200,{session_id:sid,generation:'2',items:[]});
    }
    return reply(200,{session_id:sid,generation:2,items:[{role:'user',text:'历史记录'}]});
  }
});
const script=html.split('<script>').at(-1).split('</script>')[0];
vm.runInContext(script,ctx);
ctx.messages=messages;
vm.runInContext("addUserMsgWithTime=t=>messages.push(t);addUserMsg=t=>messages.push(t);"+
 "addBotMsgSkeleton=()=>document.createElement('div');renderProgress=()=>{};finalizeBotAnswer=()=>{}",ctx);
const click=async id=>el[id]?.listeners.click?.();
(async()=>{
  await done();
  el.input.value='手写草稿';
  const locked=[el.send.disabled,el.btnClear.disabled];
  if(scenario==='slow') {await click('send');await click('btnClear');release();await done()}
  else if(['failed','foreign','shape','bad_id'].includes(scenario)){
    await click('btnClear');
    const retry = el.historyRetry && !el.historyRetry.hidden;
    if(retry) await click('historyRetry');
  }else{
    if(scenario==='changed') storage.set('kb_session_id','c'.repeat(48));
    if(['advanced','switch'].includes(scenario)) await click('send');
    await click('btnClear');
  }
  console.log(JSON.stringify({same:storage.get('kb_session_id')===sid,locked, reads, writes, deletes, prompts, alerts, timers, reloads,
    messages,draft:el.input.value,ready:!el.send.disabled&&!el.btnClear.disabled,
    notice:el.historyNotice.textContent,saved:JSON.parse(storage.get(slot)||'null')}));
})().catch(e=>{console.error(e);process.exitCode=1});
"""


def page(scenario):
    data = {"html": Path("knowledge/front/chat.html").read_text(encoding="utf-8"), "scenario": scenario}
    result = subprocess.run(["node", "-e", _SCRIPT], text=True, input=json.dumps(data),
                            capture_output=True, timeout=10, encoding="utf-8", check=True)
    return json.loads(result.stdout)


@pytest.mark.parametrize("scenario", ["slow", "failed", "foreign", "shape", "bad_id"])
def test_chat_history_hold(scenario):
    """TEST-220 / SC-220 未展示完整历史前禁止发送及清空，重读后不得自动删除。"""
    out = page(scenario)
    assert not out["deletes"] and not out["writes"] and out["prompts"] == 0
    assert out["locked"] == [True, True] and out["ready"]
    assert out["draft"] == "手写草稿" and out["messages"] == ["历史记录"]
    assert out["reads"] == (1 if scenario == "slow" else 2)
    assert out["timers"] and all(0 < n <= 30000 for n in out["timers"])


@pytest.mark.parametrize("scenario", ["changed", "ok", "retry", "conflict", "pending", "lost", "bad_ack", "race"])
def test_chat_history_clear(scenario):
    """TEST-220 / SC-220 仅确认当前代，重试复用原键，不覆盖其他页面已登记的新请求。"""
    out = page(scenario)
    assert out["reads"] == 1 and out["messages"] == ["历史记录"]
    if scenario == "changed":
        assert not out["deletes"]
        return
    op = {"key": "key-original", "generation": 1} if scenario == "retry" else {"key": "new-key", "generation": 2}
    assert out["prompts"] == 1 and len(out["deletes"]) == 1
    match, key, recorded = out["deletes"][0]
    assert match == str(op["generation"]) and key == op["key"] and json.loads(recorded) == op
    if scenario in ("pending", "lost", "bad_ack"):
        assert out["saved"] == op and out["alerts"] and "private" not in str(out["alerts"])
    elif scenario == "race":
        assert out["saved"] == {"key": "other", "generation": 3}
    else:
        assert out["saved"] is None
    assert out["reloads"] == int(scenario in ("ok", "retry", "pending", "race"))


@pytest.mark.parametrize("scenario", ["switch", "advanced"])
def test_chat_history_new_target_while_sending(scenario):
    """TEST-220 / SC-220 发送时另一页切换会话或清空，新版本必须经展示才能删除。"""
    out = page(scenario)
    assert out["writes"] == 1
    assert not out["deletes"] and out["prompts"] == 0
    assert out["same"] == (scenario == "advanced")
    assert out["draft"] == "" and "草稿已保留" not in out["notice"]
