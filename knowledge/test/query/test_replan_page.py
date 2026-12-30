"""多轮页跨渠道双屏样例。Node 只运行当前模板，焦点与终态使用合成输入。"""
import json
import os
import re
import subprocess

import pytest

from knowledge.test.query.test_decision_receipt import _END, _EXTRA, _START, _expected, _project, _terminal
from knowledge.test.query.test_fill_controls import _DOCK, _MODE, _RESOLUTION, _exercise
from knowledge.test.query.test_memory_preview import _template


_QUESTION = "H1 通过 D2 同时连接 S5 和 S6，1080p 75Hz 可行吗？"
_DRAFT = "  我的双屏配置\n120 Hz  "
_SCRIPT = r"""
const vm = require('node:vm');
const data = JSON.parse(require('node:fs').readFileSync(0,'utf8'));
const effects = [];
let focused;
function element() {
  return {dataset:{}, value:'', hidden:false, addEventListener(){}, replaceChildren(){},
    focus(){focused=this}, requestSubmit(){effects.push('submit')}};
}
const dom = Object.fromEntries(data.ids.map(id=>[id,element()]));
const b=dom.replan, q=dom.query;
b.dataset.replan=data.question;
const context=vm.createContext({
  document:{getElementById:id=>dom[id], createElement:element,
    querySelectorAll:s=>s==='[data-replan]'?[b]:[]},
  window:{innerWidth:data.width,addEventListener(){}},
  sessionStorage:{getItem:()=>null,setItem(){effects.push('write')},removeItem(){effects.push('clear')}},
  fetch:async()=>{effects.push('send');throw Error()}
});
const run=s=>vm.runInContext(s,context,{timeout:1000});
async function click(text){
  q.value=text; focused=null;
  await b.onclick();
  return [q.value,focused===q,!q.readOnly && !dom.send.disabled,!b.disabled && !b.hidden && !dom.dockExamples.hidden];
}
(async()=>{
  run(data.script);
  await new Promise(r=>setImmediate(r));
  const filled=await click(''), draft=await click(data.draft);
  run('controls(true)');
  const locked=await click('');
  process.stdout.write(JSON.stringify({filled,draft,locked,effects}));
})();
"""


@pytest.mark.parametrize("width", [320, 1280])
def test_replan_page_button(width):
    """TEST-189 / SC-189 独立试填按钮兼容可折行的双屏示例组，保留草稿，锁定后不可用。"""
    page, html = _template()
    assert "replan" in page.controls
    tag, attrs = page.controls["replan"]
    assert tag == "button" and attrs["type"] == "button" and attrs["data-replan"] == _QUESTION
    assert not set(attrs) & {"data-query", "data-dock", "data-followup", "hidden", "onclick", "disabled"}
    group = html.split('id="dockExamples"', 1)[1].split("</div>", 1)[0]
    assert re.search(r'<button[^>]+id="replan"[^>]*>跨渠道补查</button>', group)
    assert re.findall(r'data-dock="(D\d)"', group) == ["D4", "D3", "D5"]
    assert "examples" in page.controls["dockExamples"][1]["class"].split()
    assert re.search(r"\.examples\s*\{[^}]+flex-wrap:\s*wrap", html)
    script, = re.findall(r"<script>(.*?)</script>", html, re.S)
    payload = dict(ids=list(page.ids), question=attrs["data-replan"], script=script, width=width, draft=_DRAFT)
    env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "WINDIR") if k in os.environ}
    result = subprocess.run(["node", "-e", _SCRIPT], input=json.dumps(payload), env=env,
                            timeout=10, capture_output=True, check=True, encoding="utf-8")
    assert json.loads(result.stdout) == dict(
        filled=[_QUESTION, True, True, True], draft=[_DRAFT, True, True, True],
        locked=["", False, False, False], effects=[])


def test_replan_page_receipt():
    """TEST-189 / SC-189 相同双屏文字和引用数只能随实际核验事件呈现轮次，缺少复核时不展示。"""
    rows = []
    for events in ([], _EXTRA[:2], _EXTRA, _EXTRA[:-1]):
        result = _terminal(_START + events + _END)
        result.update(outcome="yes", answer="S5 和 S6 可同时连接", query=_QUESTION)
        rows.append((result, 4))
    assert _project(rows) == [_expected(0, 4), _expected(1, 4), _expected(2, 4), None]


@pytest.mark.parametrize("template,values", [
    (_DOCK, ["D1", "D2", "D3", "D4", "D5"]),
    (_MODE, ["75 Hz", "120 Hz"]),
    (_RESOLUTION, ["1080p"]),
])
def test_replan_page_missing(template, values):
    """TEST-189 / SC-189 S5 和 S6 补型号或显示参数时只提供缺项，保留手动草稿。"""
    target = dict(template, left="S5", right="S6")
    result = _exercise(dict(target=target), dict(target=template), width=320, draft=_DRAFT)
    assert result["initial"]["otherHidden"] and result["initial"]["values"] == values
    assert result["clicks"] == [["button", value, True, True] for value in values]
    assert result["draft"] == result["final"]["text"] == _DRAFT
    assert result["final"]["values"] == values


@pytest.mark.parametrize("left,right", [("S5", "S2"), ("S1", "S6"), ("S6", "S5"), ("S5", "S7")])
def test_replan_page_mixed(left, right):
    """TEST-189 / SC-189 更换为混搭、逆序或目录外组合须移除旧选项和未编辑的试填值。"""
    result = _exercise(dict(target=_MODE), dict(target=dict(_MODE, left=left, right=right)))
    assert result["draft"] == "120 Hz"
    assert not result["final"]["shown"] and not result["final"]["values"] and not result["final"]["text"]
