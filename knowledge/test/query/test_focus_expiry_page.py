"""真实多轮页脚本，使用可独立推进的单调时间和墙钟。无网络或真实定时器。"""
import json
import os
import re
import subprocess

import pytest

from knowledge.test.query.test_fill_controls import _COMPARE, _DOCK, _MODE, _SETUP
from knowledge.test.query.test_memory_preview import _template


_DRAFT = "  目标刷新率\n75 Hz  "
_SCRIPT = r"""
const vm=require('node:vm');
const data=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
let wall=1000000, mono=500, seq=0, reads=0;
const timers=new Map(), requests=[], writes=[];
function element(tag) {
  return {tag,children:[],handlers:{},dataset:{},value:'',textContent:'',
    addEventListener(k,fn){this.handlers[k]=fn}, setAttribute(){}, removeAttribute(){},
    cloneNode(){return element(tag)},replaceChildren(...rows){this.children=rows},
    append(...items){this.children.push(...items)},focus(){},scrollIntoView(){}};
}
const dom=Object.fromEntries(data.ids.map(id=>[id,element('div')]));
const q=dom.query, sample=element('button'), example=dom.replan;
sample.dataset.query='A1 有哪些接口？';
example.dataset.replan=data.example;
const document=Object.assign(element(),{visibilityState:'visible',hidden:false,
  getElementById:id=>dom[id],createElement:element,createTextNode:element,
  querySelectorAll:s=>s==='[data-query]'?[sample]:s==='[data-replan]'?[example]:[]});
const window=Object.assign(element(),{innerWidth:360});
const clock={
  performance:{now:()=>mono},
  setTimeout(fn,delay){timers.set(++seq,{fn,delay}); return seq},
  clearTimeout(id){timers.delete(id)}
};
const context=vm.createContext({
  window,document,Date:{now:()=>wall},...data.legacy?{}:clock,
  confirm:()=>true,crypto:{randomUUID:()=>'a'.repeat(8)+'-aaaa-aaaa-aaaa-'+'a'.repeat(12)},
  AbortSignal:{timeout:()=>null},
  sessionStorage:{getItem:()=>JSON.stringify({session_id:'a'.repeat(48),generation:1}),
    setItem:(k,v)=>writes.push(JSON.parse(v)),removeItem:()=>writes.push(null)},
  fetch:async(path,opts)=>{
    requests.push(opts.method||'GET');
    if(!path.endsWith('/focus')) return {ok:false,status:503};
    const f=data.frames[reads++];
    if(!f) throw Error('extra read');
    wall+=f.wall||0; mono+=f.mono||0;
    return {ok:!f.error,status:f.error||200, headers:{get:k=>({
      'X-Device-Version':String(reads),'X-Device-TTL-Ms':f.ttl
    })[k]??null},json:async()=>({target:f.target,generation:f.generation||1})};
  }
});
const step=()=>new Promise(done=>setImmediate(done));
const buttons=()=>dom.fills.children.filter(n=>n.tag==='button');
const snapshot=()=>({text:q.value,blocked:q.readOnly && dom.send.disabled,
  timers:[...timers.values()].map(t=>t.delay),buttons:buttons().map(b=>b.textContent),
  title:dom.focus.children[0]?.textContent,notice:dom.notice.textContent,requests:[...requests]});
const advance=(w,m)=>{wall+=w;mono+=m};
const fire=()=>{const first=timers.entries().next().value; if(first){timers.delete(first[0]); first[1].fn()}};
const edit=()=>{q.value=data.draft;q.handlers.input()};
const visible=()=>document.handlers.visibilitychange?.();
const submit=()=>dom.form.onsubmit({preventDefault(){}});
(async()=>{
  vm.runInContext(data.source,context,{timeout:1000});
  await step();
  const initial=snapshot(), original=timers.values().next().value, old=buttons()[0];
  const result=await (async()=>{ /*actions*/ })();
  await step();
  process.stdout.write(JSON.stringify({initial,result,final:snapshot(),writes}));
})();
"""


def _page(*frames, actions="", legacy=False):
    page, html = _template()
    source, = re.findall(r"<script>(.*?)</script>", html, re.S)
    payload = dict(source=source, ids=list(page.ids), frames=frames, legacy=legacy,
                   draft=_DRAFT, example=page.controls["replan"][1]["data-replan"])
    env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "WINDIR") if k in os.environ}
    proc = subprocess.run(["node", "-e", _SCRIPT.replace("/*actions*/", actions)], input=json.dumps(payload), env=env,
                          timeout=10, capture_output=True, check=True, encoding="utf-8")
    trace = json.loads(proc.stdout)
    for record in trace["writes"]:
        if record:
            assert set(record) == {"session_id", "generation", "pending"}
    return trace


@pytest.mark.parametrize("target,ttl", [
    (_COMPARE, "300000"), (_DOCK, "300000"), (_MODE, "300000"), (_SETUP, "86400000"),
    (dict(kind="single", item="A1"), "86400000"),
])
def test_focus_expiry_page_schedule(target, ttl):
    """TEST-192 / SC-192 从读取开始扣除网络耗时，采用先到的时钟，不能延长有效期。"""
    initial = _page(dict(target=target, ttl=ttl, wall=5, mono=18.5))["initial"]
    assert not initial["blocked"] and initial["timers"] == [int(ttl) - 18]


@pytest.mark.parametrize("target,ttl", [
    (_MODE, "0"), (_MODE, "-1"), (_MODE, "01"), (_MODE, "1.0"), (_MODE, "1e3"),
    (_MODE, " 5"), (_MODE, "1, 2"), (_MODE, ""), (_MODE, "300001"), (_COMPARE, "300001"),
    (_DOCK, "300001"), (_SETUP, "86400001"), (None, "100"), (_MODE, "10"),
])
def test_focus_expiry_page_invalid(target, ttl):
    """TEST-192 / SC-192 到达前已耗尽、空目标带期限或非法期限须锁定，允许手动恢复，无自动循环。"""
    row = _page(dict(target=target, ttl=ttl, wall=10), dict(target=_MODE, ttl="20"),
                actions="fire();visible();submit();const stale=snapshot();await dom.refreshFocus.onclick();return stale")
    assert row["initial"]["blocked"] and not row["initial"]["buttons"] and not row["initial"]["timers"]
    assert row["result"]["requests"] == ["GET"]
    assert row["final"]["requests"] == ["GET", "GET"]
    assert not row["final"]["blocked"] and row["final"]["timers"] == [20]


def test_focus_expiry_page_legacy():
    """TEST-192 / SC-192 缺少期限头和计时 API 的离线模板仍可正常恢复和试填。"""
    final = _page(dict(target=_MODE), actions="advance(400000,400000);visible();old.onclick()", legacy=True)["final"]
    assert final["text"] == "75 Hz" and final["requests"] == ["GET"] and not final["timers"]


@pytest.mark.parametrize("action", ["fire()", "visible()", "window.handlers.focus?.()", "submit()",
                                    "sample.onclick()", "old.onclick()", "example.onclick()"])
@pytest.mark.parametrize("wall,mono", [(79, 100), (100, 0)])
def test_focus_expiry_page_recheck(action, wall, mono):
    """TEST-192 / SC-192 到期瞬间各入口只能串行重读一次，重读中锁定并保留手写原文。"""
    actions = f"""
    old.onclick(); edit(); advance({wall},{mono}); {action};
    const locked=snapshot();
    visible(); fire(); submit(); old.onclick(); sample.onclick(); example.onclick();
    return locked;
    """
    row = _page(dict(target=_MODE, ttl="100"), dict(target=None), actions=actions)
    lock, final = row["result"], row["final"]
    assert lock["blocked"] and not lock["buttons"] and not lock["timers"]
    assert lock["text"] == final["text"] == _DRAFT
    assert not final["blocked"] and not final["buttons"] and final["title"] == "尚未选择"
    assert final["requests"] == ["GET", "GET"] and "核对" in final["notice"]


@pytest.mark.parametrize("next_state,blocked", [
    (dict(target=_MODE, ttl="0"), True), (dict(error=503), True),
    (dict(target=None), False), (dict(target=_COMPARE, ttl="22"), False),
])
def test_focus_expiry_page_trial(next_state, blocked):
    """TEST-192 / SC-192 回读失败、耗尽或切题均清除未编辑试填，旧回调与旧按钮不得复活。"""
    row = _page(dict(target=_MODE, ttl="100"), next_state, actions="""
    old.onclick();const filled=snapshot();advance(100,100);fire();await step();
    original?.fn();old.onclick();visible();return filled;
    """)
    assert row["result"]["text"] == "75 Hz"
    final = row["final"]
    assert not final["text"] and final["blocked"] is blocked and final["requests"] == ["GET", "GET"]
    assert final["timers"] == ([22] if next_state.get("target") == _COMPARE else [])
    assert final["buttons"] == (["B1", "B2"] if next_state.get("target") == _COMPARE else [])


@pytest.mark.parametrize("action,expected", [
    ("dom.newSession.onclick()", ["GET"]),
    ("await dom.refreshFocus.onclick()", ["GET", "GET"]),
    ("await dom.clearSession.onclick()", ["GET", "DELETE"]),
])
def test_focus_expiry_page_cancel(action, expected):
    """TEST-192 / SC-192 新会话、手动刷新换代和清理中移除旧时钟，迟到回调不影响后来设备。"""
    row = _page(dict(target=_MODE, ttl="100"), dict(target=_COMPARE, ttl="500", generation=2),
                actions=f"edit();{action};advance(100,100);original?.fn();old.onclick();visible()")
    assert row["initial"]["timers"] == [100] and row["final"]["requests"] == expected
    assert row["final"]["timers"] == ([500] if len(expected) == 2 and expected[-1] == "GET" else [])
    assert not row["final"]["text"]


def test_focus_expiry_page_early():
    """TEST-192 / SC-192 切出页面和过早唤醒时不能提前过期，后续按剩余时间继续计时。"""
    row = _page(dict(target=_MODE, ttl="100"), dict(target=None), actions="""
    advance(80,60);fire();visible();
    document.hidden=true;document.visibilityState='hidden';advance(20,20);visible();
    const hidden=snapshot();fire();return hidden;
    """)
    assert row["result"]["requests"] == ["GET"] and row["result"]["timers"] == [20]
    assert row["final"]["requests"] == ["GET", "GET"] and not row["final"]["timers"]


@pytest.mark.parametrize("during_prompt", [False, True])
def test_focus_expiry_page_clear(during_prompt):
    """TEST-192 / SC-192 清理前已过期或停在确认框时到期，不得用过期设备版本清理。"""
    actions = """
    edit();
    let prompts=0;
    context.confirm=()=>{prompts++;advance(100,100);return true};
    """ + ("" if during_prompt else "advance(100,100);") + """
    await dom.clearSession.onclick();
    return prompts;
    """
    row = _page(dict(target=_MODE, ttl="100"), dict(target=None), actions=actions)
    assert row["final"]["requests"] == ["GET", "GET"]
    assert row["result"] == int(during_prompt) and row["final"]["text"] == _DRAFT
    assert row["final"]["title"] == "尚未选择" and not row["final"]["blocked"]
