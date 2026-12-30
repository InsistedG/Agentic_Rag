"""SC-183 实际多轮模板和脚本，仅在 Node 内模拟 DOM、会话存储和同源焦点读取。"""
import json
import os
import re
import subprocess

import pytest

from knowledge.test.query.test_followup_page import _COMPARE, _MODE, _SETUP
from knowledge.test.query.test_memory_preview import _template

_DOCK = dict(_SETUP, kind="pending", item="")
_RESOLUTION = dict(_MODE, mode="75Hz")
_DRAFT = "  先保留我的条件\n 120 Hz "


_SCRIPT = r"""
const vm = require('node:vm');
const data = JSON.parse(require('node:fs').readFileSync(0,'utf8'));
const requests = [], writes = [];
let focused, index = 0;
function element(tag) {
  return {tag, hidden:false, children:[], value:'', textContent:'', handlers:{},
    replaceChildren(...items){this.children=items}, focus(){focused=this},
    addEventListener(k,fn){this.handlers[k]=fn}, setAttribute(k,v){this[k]=v},
    requestSubmit(){requests.push('submit')}};
}
const dom = Object.fromEntries(data.ids.map(id=>[id,element('div')]));
const q=dom.query;
q.placeholder=data.placeholder;
const context=vm.createContext({
  document:{getElementById:id=>dom[id],createElement:element,querySelectorAll:()=>[]},
  window:{innerWidth:data.width,addEventListener(){}},AbortSignal:{timeout:()=>null},confirm:()=>true,
  sessionStorage:{
    getItem:()=>JSON.stringify({session_id:'a'.repeat(48),generation:1}),
    setItem:(key,v)=>writes.push([key,JSON.parse(v)]), removeItem:()=>writes.push('clear')},
  fetch:async(path,opts)=>{
    requests.push([opts.method||'GET',path.endsWith('/focus')]);
    const frame=data.frames[index];
    return {ok:!frame.error,status:frame.error||200,
      headers:{get:k=>k==='X-Device-Version'?(frame.version??String(index+1)):null},
      json:async()=>({target:frame.target,generation:1})};
  }
});
const run=s=>vm.runInContext(s,context,{timeout:1000});
const buttons=()=>dom.fills?.children.filter(b=>b.tag==='button')||[];
const state=()=>({
  shown:dom.fills?.hidden===false, otherHidden:!!dom.dockExamples?.hidden,
  label:dom.fills?.children[0]?.textContent||'', values:buttons().map(b=>b.textContent),
  placeholder:q.placeholder, blocked:q.readOnly, text:q.value
});
(async()=>{
  run(data.script);
  await new Promise(r=>setImmediate(r));
  const initial=state(), clicks=[], changes=[];
  const old=buttons();
  for(const button of old){
    q.value='';focused=null;
    button.onclick();
    clicks.push([button.type, q.value, focused===q, !button.disabled]);
  }
  if(old.length && data.draft!==null){
    q.value=data.draft; q.handlers.input?.();
    old[0].onclick();
  }
  const draft=q.value, notice=dom.notice.textContent;
  for(index=1;index<data.frames.length;index++){
    const stale=buttons();
    const refresh=dom.refreshFocus.onclick();
    stale[0]?.onclick();
    const locked=state();
    await refresh;
    stale[0]?.onclick();
    changes.push({locked,after:state()});
  }
  if(data.lock) run(data.lock);
  const final=state();
  if(dom.newSession.disabled) run('controls(false)');
  dom.newSession.onclick();
  old[0]?.onclick();
  process.stdout.write(JSON.stringify({initial,clicks,changes,draft,notice,requests,writes,final,reset:state()}));
})();
"""


def _exercise(*frames, width=360, draft=None, lock=None):
    page, html = _template()
    script, = re.findall(r"<script>(.*?)</script>", html, re.S)
    default = page.controls["query"][1]["placeholder"]
    payload = dict(ids=list(page.ids), script=script, placeholder=default, width=width,
                   frames=frames, draft=draft, lock=lock)
    env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "WINDIR") if k in os.environ}
    result = subprocess.run(["node", "-e", _SCRIPT], input=json.dumps(payload), env=env,
                            timeout=10, capture_output=True, check=True, encoding="utf-8")
    trace = json.loads(result.stdout)
    assert trace["requests"] == [["GET", True]] * len(frames)
    assert trace["writes"] == [["shopkeeper.memory.v1", {
        "session_id": "a" * 48, "generation": 1, "pending": None}], "clear"]
    assert trace["reset"]["placeholder"] == default
    assert not trace["reset"]["shown"] and not trace["reset"]["values"] and not trace["reset"]["text"]
    return trace


@pytest.mark.parametrize("width", [320, 1280])
@pytest.mark.parametrize("target, field, kind, values", [
    (_COMPARE, "型号", "选项", ["B1", "B2"]),
    (_DOCK, "扩展坞", "选项", ["D1", "D2", "D3", "D4", "D5"]),
    (_MODE, "刷新率", "示例", ["75 Hz", "120 Hz"]),
    (_RESOLUTION, "分辨率", "示例", ["1080p"]),
])
def test_fill_controls_values(width, target, field, kind, values):
    """TEST-183 / SC-183 只展示当前缺项。每个值可编辑、只试填、不代发，不许覆盖用户输入。"""
    trace = _exercise(dict(target=target), dict(target=target), width=width, draft=_DRAFT)
    initial = trace["initial"]
    assert initial["shown"] and initial["otherHidden"] and not initial["blocked"]
    assert not initial["text"] and initial["values"] == values
    assert field in initial["placeholder"] and kind in initial["label"]
    assert not any(t in initial["label"] + initial["placeholder"] for t in ("可用", "支持", "推荐"))
    assert trace["clicks"] == [["button", v, True, True] for v in values]
    assert trace["draft"] == trace["final"]["text"] == _DRAFT and "保留" in trace["notice"]


@pytest.mark.parametrize("bad", [
    dict(target=dict(_COMPARE, options=["B1", "OTHER"])), dict(target=dict(_MODE, item="D9")),
    dict(target=dict(_DOCK, host="H8")), dict(target=dict(_MODE, mode="075Hz")),
    dict(target=_COMPARE, version="01"), dict(error=503), dict(error=401),
])
def test_fill_controls_refresh(bad):
    """TEST-183 / SC-183 原输入未编辑时切题清除旧试填，刷新中和异常后拒绝残留按钮。"""
    trace = _exercise(dict(target=_COMPARE), dict(target=_MODE), dict(target=_SETUP), bad)
    assert trace["draft"] == "B2"
    first, second, last = trace["changes"]
    assert first["after"]["values"] == ["75 Hz", "120 Hz"] and not first["after"]["text"]
    assert not second["after"]["otherHidden"]
    for row in [*(c["locked"] for c in trace["changes"]), second["after"], last["after"]]:
        assert not row["shown"] and not row["values"] and not row["text"]
        assert row["placeholder"] == trace["reset"]["placeholder"]


@pytest.mark.parametrize("lock", ["controls(true)", "expired=true; controls(false)",
                                  "session.pending={key:'retry'}; controls(false)",
                                  "unconfirmed=true; controls(false)"])
def test_fill_controls_lock(lock):
    """TEST-183 / SC-183 忙碌、过期、清理中、焦点未确认时不保留旧试填按钮或值。"""
    trace = _exercise(dict(target=_DOCK), lock=lock)
    assert trace["initial"]["shown"] and trace["final"]["blocked"]
    assert not trace["final"]["values"] and not trace["final"]["text"]
    assert trace["final"]["placeholder"] == trace["reset"]["placeholder"]


def test_fill_controls_group():
    """TEST-183 / SC-183 试填组初始收起，有可读名称，利用可换行的示例区域兼容窄屏。"""
    page, html = _template()
    assert "fills" in page.controls
    group = page.controls["fills"][1]
    assert "hidden" in group and group["role"] == "group" and "试填" in group["aria-label"]
    assert "examples" in group["class"].split()
    assert re.search(r"\.examples\s*\{[^}]+flex-wrap:\s*wrap", html)
