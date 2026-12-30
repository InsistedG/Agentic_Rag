"""从实际模板还原按钮与会话载入过程，仅模拟同源 focus 响应。"""
import json
import os
import re
import subprocess
from html.parser import HTMLParser

import pytest

from knowledge.test.query.test_memory_preview import _template


class _Followups(HTMLParser):
    def __init__(self):
        super().__init__()
        self.examples = []

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        if "data-followup" in data:
            assert tag == "button" and data.get("type") == "button"
            assert not {"data-query", "data-dock", "hidden", "onclick"} & data.keys()
            self.examples.append({"followup": data["data-followup"]})


_COMPARE = dict(kind="pending_compare", item="A1", options=["B1", "B2"], host="", left="", right="", mode="")
_MODE = dict(kind="pending_mode", item="D2", host="H1", left="S1", right="S2", mode="1080p")
_SETUP = dict(_MODE, kind="setup", mode="1080p 75Hz")
_FORGET = "忘记这套设备"


_HARNESS = r"""
const {ids, script, width, examples, samples, targets} = JSON.parse(require('fs').readFileSync(0,'utf8'));
const requests = [], saves = [];
let focused, index = 0;
function el(dataset={}) {
  return {dataset, disabled:false, hidden:false, value:'', children:[], addEventListener(){}, setAttribute(){},
    replaceChildren(...items){this.children=items}, focus(){focused=this}, requestSubmit(){requests.push('submit')}};
}
const dom = Object.fromEntries(ids.map(id=>[id,el()]));
const prompts = samples.map(el), buttons = examples.map(el);
const vm = require('node:vm');
const context = vm.createContext({
  window:{innerWidth:width,addEventListener(){}}, AbortSignal:{timeout:()=>null},
  document:{getElementById:id=>dom[id], createElement:el,
    querySelectorAll:s=>s==='[data-query]'?prompts:s==='[data-followup]'?buttons:[]},
  sessionStorage:{getItem:()=>JSON.stringify({session_id:'a'.repeat(48),generation:1}),
    setItem:(k,v)=>saves.push(JSON.parse(v)), removeItem(){saves.push(null)}},
  fetch:async(path,options)=>{
    requests.push([path.endsWith('/focus'),options.method||'GET']);
    return {ok:true,headers:{get:k=>k==='X-Device-Version'?String(2*index):null},
      json:async()=>({generation:1,target:targets[index]})};
  }
});
(async()=>{
  vm.runInContext(script,context,{timeout:1000});
  await new Promise(r=>setImmediate(r));
  const clicks=[], states=[];
  for(const draft of ['', '  草稿\n120 Hz ']) for(const item of buttons) {
    dom.query.value=draft; focused=null;
    await item.onclick();
    clicks.push([item.disabled,item.hidden,dom.query.value,focused===dom.query]);
  }
  for(;index<targets.length;index++) {
    if(index) await dom.refreshFocus.onclick();
    states.push({
      ready:!dom.query.readOnly && !dom.send.disabled,
      label:dom.focus.children.map(n=>n.textContent).join(' '), cls:dom.focus.className,
      actions:prompts.filter(p=>p.dataset.targets && !p.disabled && !p.hidden).map(p=>p.dataset.query),
      visible:prompts.filter(p=>p.dataset.targets && !p.hidden).map(p=>p.dataset.query)
    });
  }
  vm.runInContext('controls(true)',context,{timeout:1000});
  dom.query.value='';
  for(const item of buttons) await item.onclick();
  const locked=buttons.every(b=>b.disabled) && dom.query.value==='';
  process.stdout.write(JSON.stringify({clicks,requests,saves,states,locked}));
})();
"""


def _page(width, targets):
    page, html = _template()
    parser = _Followups()
    parser.feed(html)
    script, = re.findall(r"<script>(.*?)</script>", html, re.S)
    samples = [dict(query=d["data-query"], targets=d.get("data-targets")) for d in page.guidance]
    payload = dict(ids=list(page.ids), script=script, width=width, examples=parser.examples,
                   samples=samples, targets=targets)
    env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "WINDIR") if k in os.environ}
    proc = subprocess.run(["node", "-e", _HARNESS], input=json.dumps(payload), env=env, timeout=10,
                          capture_output=True, check=True, encoding="utf-8")
    result = json.loads(proc.stdout)
    assert result["requests"] == [[True, "GET"]] * len(targets)
    assert all(set(s) == {"session_id", "generation", "pending"} and s["pending"] is None
               for s in result["saves"])
    return result


@pytest.mark.parametrize("width", [360, 1280])
def test_followup_page_fill(width):
    """TEST-171 / SC-171 两个可编辑示例只填入输入框，保留已有草稿，锁定时无动作。"""
    result = _page(width, [None])
    assert result["clicks"] == [
        [False, False, "A1 和 B 系列有哪些接口？", True],
        [False, False, "H1 通过 D2 同时连接 S1 和 S2，1080p 可行吗？", True],
        *[[False, False, "  草稿\n120 Hz ", True]] * 2,
    ]
    assert result["locked"]


@pytest.mark.parametrize("target,expected,next_target", [
    (_COMPARE, ["A1", "B1", "B2", "待补"], None),
    (_MODE, ["H1", "D2", "S1", "S2", "1080p", "待补充刷新率"], _SETUP),
    (dict(_MODE, mode="75Hz"), ["H1", "D2", "S1", "S2", "75Hz", "待补充分辨率"], _SETUP),
])
def test_followup_page_restore(target, expected, next_target):
    """TEST-171 / SC-171 恢复时展示已知信息和唯一缺项。补齐、遗忘后按钮随最新目标更新。"""
    before, after, empty = _page(360, [target, next_target, None])["states"]
    assert before["ready"] and before["cls"] == "waiting"
    assert all(s in before["label"] for s in expected)
    assert before["actions"] == before["visible"] == [_FORGET]
    assert after["ready"]
    assert after["actions"] == (["更正为 D2", "再查一下", _FORGET] if next_target else [])
    assert empty["ready"] and not empty["actions"] and "尚未选择" in empty["label"]


@pytest.mark.parametrize("invalid", [
    dict(_COMPARE, options=["B2", "B2"]), dict(_COMPARE, options=["A1", "B2"]),
    dict(_COMPARE, options=["B1", "<B2>"]), dict(_COMPARE, mode="1080p"),
    dict(_MODE, mode="1080p 75Hz"), dict(_MODE, item="H1"), dict(_MODE, mode="075Hz"),
    dict(_MODE, mode="120"), dict(_MODE, options=["B1", "B2"]),
])
def test_followup_page_invalid(invalid):
    """TEST-171 / SC-171 异常待补形状禁止发送，刷新恢复有效目标后才允许继续。"""
    bad, good = _page(1280, [invalid, _MODE])["states"]
    assert not bad["ready"] and not bad["actions"]
    assert good["ready"] and good["actions"] == [_FORGET]


@pytest.mark.parametrize("width,height,short", [
    (740, 320, True), (814, 352, True), (900, 375, True), (360, 640, False), (1280, 800, False),
])
def test_followup_page_short_viewport(width, height, short):
    """TEST-171 / SC-171 矮屏须解除固定视口裁剪。仅检查模板断点规则，像素高度另用浏览器复核。"""
    _, html = _template()
    css = re.sub(r"\s+", "", html.split("<style>")[1].split("</style>")[0])
    rules = {}
    for query, block in re.findall(r"@media([^{]+)\{((?:[^{}]|\{[^{}]*\})*)\}", css):
        limits = re.findall(r"max-(width|height):(\d+)px", query)
        if not limits or any((width if axis == "width" else height) > int(n) for axis, n in limits):
            continue
        for selectors, declarations in re.findall(r"([^{}]+)\{([^{}]+)\}", block):
            values = dict(s.split(":", 1) for s in declarations.split(";") if s)
            for selector in selectors.split(","):
                rules.setdefault(selector, {}).update(values)
    body = rules.get("body", {})
    if short:
        assert body.get("height") == "auto" and body.get("overflow") == "auto"
        assert rules.get("main", {}).get("display") == "block"
        assert rules.get("#scroll", {}).get("overflow") == "visible"
    else:
        assert body.get("height") != "auto" and rules.get("#scroll", {}).get("overflow") != "visible"
