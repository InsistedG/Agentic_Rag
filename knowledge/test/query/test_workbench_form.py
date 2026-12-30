"""实际工作台模板中的单轮表单。Node 替代浏览器，数据由目录给出。"""
import json
import os
from pathlib import Path
import subprocess

import pytest

from knowledge.processor.query_process.agent.catalog import B1Catalog


CATALOG = {"interfaces": ["A1", "B2", "C1"],
           "layouts": [["H1", "D1", "S1", "S2"], ["H1", "D2", "S5", "S6"]], "simulated": True}
PAGE = Path("knowledge/api/agent_workbench.html")
_HARNESS = r"""
const {page, catalog, steps} = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
const vm = require('node:vm');
const assert = require('node:assert/strict');
const nodes = {}, calls = [], streams = [], timers = new Map();
let next=0, response, unreadable=false;
class Element {
  constructor(){this.value='';this.children=[];this.text='';this.events={};this.dataset={};this.hidden=false}
  set textContent(t){this.children=[];this.text=String(t)}
  get textContent(){return this.text + this.children.map(e=>e.textContent??e).join('')}
  set innerHTML(v){throw Error('模板数据不应当作 HTML')}
  append(...items){this.children.push(...items)}
  replaceChildren(...items){this.text='';this.children=items}
  setAttribute(k,v){this[k]=String(v)}
  addEventListener(k,f){this.events[k]=f}
  emit(k,d){return (this.events[k]??this['on'+k])?.(d)}
  focus(){}
  scrollIntoView(){}
}
for(const [,id] of page.matchAll(/\bid="([\w-]+)"/g))nodes[id]=new Element();
assert.ok(nodes.catalog && nodes.question && nodes.run,'主页面还没有目录表单');
nodes.catalog.textContent=JSON.stringify(catalog);
const doc={getElementById:id=>nodes[id],createElement:()=>new Element()};
class Stream extends Element {
  constructor(url){super();this.url=url;streams.push(this)}
  close(){this.closed=true}
  frame(name,data){this.emit(name,{data:JSON.stringify(data)})}
}
const context = vm.createContext({
  document:doc, AbortSignal, EventSource:Stream,
  get localStorage(){throw Error('不能读取旧会话')},get sessionStorage(){throw Error('不能持久化')},
  setTimeout(fn,ms){timers.set(++next, {fn,ms});return next},clearTimeout(k){timers.delete(k)},
  fetch:async(url,opts)=>{
    calls.push([url,JSON.parse(opts.body)]);
    if(unreadable)throw Error('PRIVATE');
    return {ok:true,status:200,json:async()=>response};
  }
});
const script=page.match(/<script>([\s\S]*?)<\/script>/)[1];
vm.runInContext(script,context,{timeout:1000});
function change(id,v,k='change'){nodes[id].value=v;nodes[id].emit(k,{target:nodes[id]})}
const submit=async()=>{nodes.form.emit('submit',{preventDefault(){}}); await new Promise(r=>setImmediate(r))};
(async()=>{let result;
eval(steps);
if(result?.then)result=await result;
console.log(JSON.stringify(result));
})().catch(e=>{console.error(e.stack);process.exitCode=1});
"""


def replay(steps, catalog=CATALOG):
    page = PAGE if PAGE.exists() else Path("knowledge/front/chat.html")
    params = dict(page=page.read_text(encoding="utf-8"), catalog=catalog, steps=steps)
    result = subprocess.run(["node", "-e", _HARNESS], capture_output=True, encoding="utf-8",
                            input=json.dumps(params), timeout=8,
                            env={k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "WINDIR") if k in os.environ})
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


@pytest.mark.parametrize(("actions", "expected", "items"), [
    ("change('kind','single');change('first','C1')", "C1 有哪些接口？", ["C1"]),
    ("change('kind','compare');change('first','C1');change('second','A1')",
     "对比 C1 和 A1 的接口", ["C1", "A1"]),
    ("change('kind','display');change('layout','1')",
     "H1 通过 D2 同时连接 S5 和 S6，1080p 75Hz 可行吗？", ["H1", "D2", "S5", "S6"]),
    ("change('layout','0');change('resolution','2160');change('rate','60')",
     "H1 通过 D1 同时连接 S1 和 S2，2160p 60Hz 可行吗？", ["H1", "D1", "S1", "S2"]),
])
def test_workbench_form_resolve(actions, expected, items):
    """TEST-224 / SC-224 表单与服务端真实目录解析一致，不能自动发送。"""
    text, calls = replay(actions + ";result=[nodes.question.value,calls]")
    assert text == expected and calls == []
    catalog = B1Catalog(interfaces=tuple(CATALOG["interfaces"]),
                        layouts=tuple(tuple(row) for row in CATALOG["layouts"]))
    assert list(catalog.resolve(text).items) == items


@pytest.mark.parametrize("interfaces,kind", [(["P1"], "single"), (["P1", "P2"], "compare")])
def test_workbench_form_subset(interfaces, kind):
    """TEST-224 / SC-224 只有接口目录时禁用双屏，没有第二个型号不可比较。"""
    catalog = {"interfaces": interfaces, "layouts": [], "simulated": False}
    options, query, requests = replay(
        "result=[nodes.kind.children.map(x=>x.value),nodes.question.value,calls]", catalog)
    assert "display" not in options and kind in options and bool("compare" in options) == (len(interfaces) > 1)
    assert interfaces[0] in query and not requests


def test_workbench_form_manual():
    """TEST-224 / SC-224 改写问句不拼入旧条件，用户没点提交时没有网络。"""
    text, calls = replay("change('question','  你好  ','input');result=[nodes.question.value,calls]")
    assert text == "  你好  " and not calls
