"""TEST-291 / SC-291 运行文件导入原页脚本。文件、网络和时钟完全合成。"""
import json
import os
from pathlib import Path
import subprocess

import pytest


_SCRIPT = r"""
const vm = require('node:vm'), assert = require('node:assert/strict');
const {page, scenario} = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
const ids={}, cards=[], timers=new Map(), requests=[], pending=[], errors=[];
const name='手册 <修订版> & 说明.'+(scenario==='pdf'?'PDF':scenario==='zip'?'Zip':'md');
let now=0, seq=0, posts=0;
class Element {
  style={}; textContent=''; children=[]; handlers={}; fields={};
  addEventListener(k,f){this.handlers[k]=f}
  appendChild(node){this.children.push(node)}
  replaceChildren(){this.children=[]}
  querySelector(label){return this.fields[label]??=new Element()}
  set innerHTML(t){this.children=[]}
  prepend(card){cards.unshift(card)}
  insertAdjacentHTML(_,html){
    const card=new Element();
    ids[html.match(/id="([^"]+)"/)[1]]=card;
    card.markup=html;
    this.prepend(card);
  }
}
for(const [,id] of page.matchAll(/\bid="([\w-]+)"/g))ids[id]=new Element();
if(ids.fileTemplate) ids.fileTemplate.content={firstElementChild:{cloneNode:()=>new Element()}};
const doc={getElementById:id=>ids[id], createElement:()=>new Element()};
const tick=()=>new Promise(resolve=>setImmediate(resolve));
function schedule(fn,ms,repeat=false){timers.set(++seq,{fn,at:now+ms,interval:repeat?ms:0});return seq}
async function advance(ms){
  const end=now+ms;
  while(timers.size){
    const [key,next]=[...timers].sort((a,b)=>a[1].at-b[1].at)[0];
    if(next.at>end)break;
    now=next.at; timers.delete(key);
    if(next.interval)timers.set(key,{...next,at:now+next.interval});
    next.fn();
    await tick();
  }
  now=end;
}
const task=i=>'deadbeef-1111-4000-8000-'+String(i).padStart(12,'0');
const md=['entry_node','Markdown图片处理','文档切分','主体名称识别','向量生成','导入向量数据库','导入知识图谱'];
const path=scenario==='pdf'?[md[0],'PDF转Markdown',...md.slice(1)]:md;
const ok={status:'completed',answer:'',error:'',done_list:path,running_list:[]};
const working={...ok,status:'processing',done_list:path.slice(0,2),running_list:[path[2]]};
const fail={...working,status:'failed',error:'PRIVATE',answer:'PRIVATE'};
const badId={missing:undefined,query:'q_'+'a'.repeat(32),foreign:'../status',upper:task(1).toUpperCase(),numeric:1};
const network=async(url,opt={})=>{
  if(url==='https://testserver/upload'){
    posts++; assert.equal(opt.method,'POST'); assert.equal(opt.body.file.name,name);
    if(scenario==='upload_error') throw Error('PRIVATE');
    if(scenario==='upload_timeout')return new Promise(()=>{});
    if(scenario==='upload_body_timeout')return {ok:true,json:()=>new Promise(()=>{})};
    const id=scenario in badId?badId[scenario]:task(posts);
    return {ok:true,json:async()=>({task_id:id})};
  }
  requests.push(url);
  const i=requests.length;
  if(scenario==='slow'||(scenario==='parallel'&&i===1)||scenario==='timeout')
    return new Promise(resolve=>pending.push({resolve,signal:opt.signal}));
  if(scenario==='body_timeout')
    return {ok:true,json:()=>new Promise(resolve=>pending.push({resolve,signal:opt.signal}))};
  if(scenario==='interrupted'&&i>1)throw Error('PRIVATE');
  if(scenario==='offline')throw Error('PRIVATE');
  if(scenario==='404'||(scenario==='recover'&&[1,2,4,5].includes(i)))return {ok:false,status:404};
  if(scenario==='bad_json')return {ok:true,json:async()=>{throw Error('PRIVATE')}};
  const broken={
    wrong_order:{...ok,done_list:[...path].reverse()}, unknown:{...ok,status:'PRIVATE'},
    wrong_name:{...ok,done_list:['PRIVATE',...path.slice(1)]}, missing_step:{...ok,done_list:path.slice(1)},
    duplicate:{...ok,done_list:[path[0],...path.slice(0,-1)]}, wrong_shape:{...ok,running_list:'PRIVATE'},
    leaked:{...ok,answer:'PRIVATE'}, errored:{...ok,error:'PRIVATE'}, active:{...ok,running_list:[path[0]]}
  };
  let body=broken[scenario]??ok;
  if(scenario==='failed')body=fail;
  if(scenario==='failure_priority')body={status:'failed',done_list:['PRIVATE']};
  if(scenario==='recover'&&i===3)body=working;
  if(scenario==='interrupted')body=working;
  if(scenario==='working'&&i<5)body={...ok,status:'processing'};
  if(scenario==='parallel')body=fail;
  return {ok:true,json:async()=>body};
};
const context=vm.createContext({
  document:doc,window:{location:{origin:'https://testserver'}},AbortController,
  console:{error:(...args)=>errors.push(String(args))},fetch:network,
  FormData:class{append(k,v){this[k]=v}},
  setTimeout:schedule,setInterval:(fn,ms)=>schedule(fn,ms,true),
  clearInterval:k=>timers.delete(k),clearTimeout:k=>timers.delete(k)
});
function view(card){
  const get=q=>card.querySelector(q);
  return {name:get('.file-name').textContent,badge:get('.status-badge').textContent,
          progress:get('.progress-wrapper').querySelector('.progress-text').textContent,
          logs:get('.log-list').children.map(li=>li.textContent).join('\n')};
}
const reply=()=>({ok:true,json:async()=>ok});
(async()=>{
  vm.runInContext(page.match(/<script>([\s\S]*?)<\/script>/)[1],context,{timeout:1000});
  const file={name,size:123};
  if(scenario==='parallel')ids.dropZone.handlers.drop({preventDefault(){},dataTransfer:{files:[file,file]}});
  else ids.fileInput.handlers.change({target:{files:[file]}});
  await tick();
  const card=cards.at(-1);
  if(scenario==='name'){
    assert.ok(!card.markup?.includes(name));
    assert.equal(view(card).name,name);
    return;
  }
  await advance(5000);
  if(scenario==='parallel'||scenario==='slow'){
    assert.equal(requests.length,posts,'同一任务不能并发轮询');
    if(posts===2){
      assert.equal(view(cards[0]).badge,'失败');
      assert.deepEqual(requests,[1,2].map(i=>'https://testserver/status/'+task(i)));
    }
    pending[0].resolve(reply());
    await tick();
  }
  if(scenario==='working')assert.notEqual(view(card).progress,'100%');
  await advance(180000);
  const state=view(card);
  assert.equal(posts,scenario==='parallel'?2:1);
  assert.doesNotMatch(JSON.stringify([state,errors]),/PRIVATE/);
  if(['md','pdf','zip','recover','slow','parallel','working'].includes(scenario)){
    assert.equal(state.badge,'已完成');
    assert.equal(state.progress,'100%');
    assert.equal(requests.length,scenario==='recover'?6:scenario==='working'?5:posts);
    assert.ok(state.logs.includes('导入知识图谱')&&!state.logs.includes('正在处理'));
    if(scenario==='parallel')assert.equal(view(cards[0]).badge,'失败');
  }else{
    assert.notEqual(state.progress,'100%');
    assert.doesNotMatch(state.logs,/正在处理|开始上传/);
    if(scenario.startsWith('fail')){
      assert.equal(state.badge,'失败');
      assert.match(state.logs,/导入失败，请先核对入库情况，避免重复导入/);
      assert.equal(requests.length,1);
    }else{
      assert.equal(state.badge,'未确认');
      assert.match(state.logs,/核对/);
      if(scenario==='interrupted'){
        assert.equal(requests.length,4);
        assert.match(state.logs,/Markdown图片处理/);
        assert.equal(state.progress,'29%');
      }else{
        assert.equal(requests.length,scenario in badId||scenario.startsWith('upload_')?0:3);
      }
    }
  }
  if(scenario==='timeout'||scenario==='body_timeout'){
    assert.equal(pending.length,3);
    assert.ok(pending.every(entry=>entry.signal.aborted));
    for(const p of pending)p.resolve(scenario==='timeout'?reply():ok);
    await tick();
  }
  assert.ok(requests.every(url=>[task(1),task(2)].some(id=>url==='https://testserver/status/'+id)));
  assert.equal(timers.size,0);
  assert.deepEqual(view(card),state);
})().catch(e=>{console.error(e.stack);process.exitCode=1});
"""


@pytest.mark.parametrize("scenario", [
    "md", "pdf", "zip", "name", "failed", "failure_priority", "slow", "parallel", "working",
    "recover", "404", "offline", "interrupted", "bad_json", "timeout", "body_timeout",
    "upload_error", "upload_timeout", "upload_body_timeout",
    "missing", "query", "foreign", "upper", "numeric", "wrong_order", "wrong_name", "unknown",
    "missing_step", "duplicate", "wrong_shape", "leaked", "errored", "active",
])
def test_import_page_status(isolated, scenario):
    page = (Path(__file__).parents[2] / "front/import.html").read_text(encoding="utf-8")
    env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "WINDIR") if k in os.environ}
    result = subprocess.run(["node", "-e", _SCRIPT], input=json.dumps(dict(page=page, scenario=scenario)),
                            env=env, capture_output=True, encoding="utf-8", timeout=8)
    assert result.returncode == 0, result.stderr
