"""运行多轮页面的实际脚本。仅提供最小 DOM、存储、事件和网络替身。"""
from html.parser import HTMLParser
import json
import os
import re
import subprocess

import pytest

from knowledge.test.query.decision_samples import chain
from knowledge.test.query.test_memory_preview import _template


class _Examples(HTMLParser):
    def __init__(self):
        super().__init__()
        self.buttons = []
        self.stack = []

    def handle_starttag(self, tag, attrs):
        item = dict(attrs)
        if tag not in ("area", "base", "br", "col", "embed", "hr", "img", "input", "link",
                       "meta", "param", "source", "track", "wbr"):
            self.stack.append(item)
        if "data-dock" in item:
            assert tag == "button" and item.get("type") == "button"
            assert "data-query" not in item and "onclick" not in item and item.get("tabindex") != "-1"
            assert not any("hidden" in p or p.get("aria-hidden") == "true" or "inert" in p
                           for p in self.stack)
            self.buttons.append(item)

    def handle_endtag(self, tag):
        self.stack.pop()


def _examples():
    page, html = _template()
    parser = _Examples()
    parser.feed(html)
    return page, html, parser.buttons


def test_example_entry():
    """TEST-160 / SC-160 三个独立、可聚焦的样例按钮不占用原先九个直接发送入口。"""
    page, _, buttons = _examples()
    assert len(page.prompts) == 9
    assert sorted(b["data-dock"] for b in buttons) == ["D3", "D4", "D5"]


_HARNESS = r"""
const vm = require('node:vm');
const data = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
const requests = [], changes = [];
let focused = null;
function element(dataset={}) {
  return {dataset, disabled:false, hidden:false, value:'', textContent:'', checked:false,
    addEventListener(){}, setAttribute(){}, removeAttribute(){}, replaceChildren(){}, append(){},
    scrollIntoView(){}, setSelectionRange(){}, focus(){focused=this}, cloneNode:element,
    requestSubmit(){requests.push('submit')}};
}
const dom = Object.fromEntries(data.ids.map(id=>[id,element()]));
const samples = data.samples.map(element);
const docks = data.docks.map(button => Object.assign(element(button.dataset),{disabled:button.disabled}));
const ctx = vm.createContext({
  document:{getElementById:id=>dom[id],createElement:element,createTextNode:element,
    querySelectorAll:s=>s==='[data-dock]'?docks:s==='[data-query]'?samples:[]},
  window:{innerWidth:data.width, addEventListener(){}}, confirm:()=>true,
  sessionStorage:{getItem:()=>null, setItem(){changes.push('save')}, removeItem(){changes.push('clear')}},
  AbortSignal:{timeout:()=>null}, fetch:async(path,options)=>{requests.push(path); throw Error()}
});
const execute = script => vm.runInContext(script, ctx, {timeout:1000});
const state = () => execute("JSON.stringify([session, targetKind, deviceVersion])");
const inspect = item => ({dock:item.dataset.dock, handler:typeof item.onclick==='function',
  disabled:item.disabled, value:dom.query.value, focused:focused===dom.query,
  editable:!dom.query.readOnly && !dom.send.disabled, visible:!item.hidden && !dom.home.hidden});
(async()=>{
  execute(data.script);
  await new Promise(r=>setImmediate(r));
  const initial = docks.map(inspect);
  if(data.mode!=='initial') {
    execute("session = {session_id:'a'.repeat(48), generation:2}; targetKind='setup'; deviceVersion='6';");
    if(data.mode==='pending') execute("session.pending={key:'pending'}");
    if(data.mode==='expired') execute("expired=true");
    if(data.mode==='unconfirmed') execute("unconfirmed=true");
    execute(data.mode==='busy'?'controls(true)':'controls(false)');
  }
  const before = state(), clicked = [];
  for(const item of docks) {
    dom.query.value = data.draft;
    focused = null;
    if(item.onclick) await item.onclick();
    clicked.push(inspect(item));
  }
  const after = state(), writes = [...changes];
  if(data.mode==='busy') execute('controls(false)');
  dom.newSession.onclick();
  focused = null;
  if(docks[0]?.onclick) await docks[0].onclick();
  const reset = docks.length?inspect(docks[0]):null;
  console.log(JSON.stringify({initial,clicked,reset,requests,writes,stable:before===after}));
})();
"""


def _exercise(mode, *, draft="", width=1280):
    page, html, buttons = _examples()
    script, = re.findall(r"<script>(.*?)</script>", html, re.S)
    payload = dict(ids=list(page.ids), script=script, mode=mode, draft=draft, width=width,
                   samples=[dict(query=a["data-query"], targets=a.get("data-targets")) for a in page.guidance],
                   docks=[dict(dataset=dict(dock=b["data-dock"]), disabled="disabled" in b) for b in buttons])
    env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "WINDIR") if k in os.environ}
    trace = subprocess.run(["node", "-e", _HARNESS], input=json.dumps(payload), env=env, timeout=10,
                           capture_output=True, check=True, encoding="utf-8")
    data = json.loads(trace.stdout)
    assert {row["dock"] for row in data["initial"]} == {"D4", "D3", "D5"}
    assert all(row["visible"] and row["handler"] and not row["disabled"] for row in data["initial"])
    assert not data["requests"] and not data["writes"] and data["stable"]
    return data


@pytest.mark.parametrize("width", [360, 1280])
@pytest.mark.parametrize("mode", ["initial", "setup"])
def test_example_fill(width, mode):
    """TEST-160 / SC-160 手机与桌面脚本中每个按钮均只预填可编辑问题并聚焦，不自动提交。"""
    for item in _exercise(mode, width=width)["clicked"]:
        assert item["editable"] and item["focused"] and not item["disabled"]
        assert item["value"] == chain(item["dock"]).question


@pytest.mark.parametrize("draft", ["尚未发送的设备条件", "  120 Hz\n补充条件  ", chain("D2").question])
def test_example_draft(draft):
    """TEST-160 / SC-160 保护用户编辑中的文字以及首尾空白和换行。"""
    assert all(item["value"] == draft for item in _exercise("setup", draft=draft)["clicked"])


@pytest.mark.parametrize("mode", ["busy", "unconfirmed", "pending", "expired"])
def test_example_locked(mode):
    """TEST-160 / SC-160 查询、待核验、待清空和失效时禁止预填，显式新会话后恢复。"""
    data = _exercise(mode)
    for row in data["clicked"]:
        assert row["disabled"] and not row["value"] and not row["focused"]
    reset = data["reset"]
    assert reset["editable"] and reset["focused"] and not reset["disabled"]
    assert reset["value"] == chain(reset["dock"]).question
