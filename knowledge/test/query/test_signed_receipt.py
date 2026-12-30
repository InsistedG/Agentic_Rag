"""在 Node 沙箱中执行两个独立页面实际使用的原片渲染脚本。"""
import json
import os
from pathlib import Path
import re
import subprocess

import pytest

from knowledge.test.query.decision_samples import DecisionLab


_VALID = ("-9223372036854775808", "-9007199254740993", "-1", "0", "1",
          "9007199254740993", "9223372036854775807")
_INVALID = ("-9223372036854775809", "9223372036854775808", "10000000000000000000",
            "-0", "0002", "-01", "+1", "1e3", "1.0", "１", "−5", " 5", "5 ", "-", "")


def test_signed_receipt_lookup():
    """TEST-172 / SC-172 图谱回填保留符号与精度。同绝对值的另一原片不得混入。"""
    lab = DecisionLab()
    lab.originals.update({key: {"chunk_id": key} for key in _VALID})
    ids = ["-9007199254740993", "0", "-9223372036854775808", "9223372036854775807", "1"]
    docs = lab.query(filter="chunk_id in [" + ", ".join(ids) + "]")
    assert [d["chunk_id"] for d in docs] == ids


_HARNESS = r"""
const {script,result} = JSON.parse(require('fs').readFileSync(0,'utf8'));
function createElement(tag) {
  const children=[];
  return {tag,children,textContent:'',append(...items){children.push(...items)}};
}
const body=createElement('div');
let summary=null;
body.replaceChildren = title=>{
  body.children.length=0;
  body.append(title);
  body.firstElementChild=title;
  title.after=part=>{summary=part.children[0].textContent};
};
body.querySelectorAll = sel=>{
  if(sel!=='.proof small') throw Error();
  return body.children.filter(n=>n.className?.split(' ').includes('proof'))
    .flatMap(n=>n.children.filter(c=>c.tag==='small'));
};
require('node:vm').runInNewContext(script+'\nrender(body,result.answer);'+
  'if(typeof showVerification==="function") showVerification(body,result);',
  {body,result,document:{createElement}},{timeout:1000});
const lines=body.children.map(n=>n.textContent);
const refs=body.querySelectorAll('.proof small').map(n=>n.textContent);
process.stdout.write(JSON.stringify({lines,refs,summary}));
"""


def _render(template, lines):
    html = Path(__file__).with_name(template).read_text(encoding="utf-8")
    make = re.search(r"^(?:function make\(|const make = ).*?^};?", html, re.S | re.M)[0]
    if template == "memory_lab.html":
        fragment = html[html.index("function verificationSummary"):html.index("const bottom")]
    else:
        fragment = html[html.index("function render("):html.index("function subscribe(")]
    result = dict(status="completed", error="", outcome="facts", running_list=[],
                  answer="\n".join(["结论", *lines]),
                  done_list=["确认会话范围", "路径与取证", "核对必要条件", "整理可见证据", "核验陈述和来源", "答案已核验"])
    env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "WINDIR") if k in os.environ}
    proc = subprocess.run(["node", "-e", _HARNESS], input=json.dumps(dict(script=make+"\n"+fragment, result=result)),
                          check=True, env=env, capture_output=True, timeout=10, encoding="utf-8")
    return json.loads(proc.stdout)


@pytest.mark.parametrize("template", ["memory_lab.html", "agent_lab.html"])
@pytest.mark.parametrize("ids", [_VALID, ("-9143688974839309",), ()])
def test_signed_receipt_render(template, ids):
    """TEST-172 / SC-172 合法来源保留原字符串。伪编号和残缺引用保留原文且不计入回执。"""
    valid = [f"A1 · 原片 {key}" for key in ids]
    rejected = [f"原文〔A1 · 原片 {key}〕" for key in _INVALID] + ["原文〔A1 · 原片 7", "没有原片 8"]
    result = _render(template, [*(f"原文〔{ref}〕" for ref in valid), *rejected])
    assert result["refs"] == valid
    assert result["lines"] == ["结论", *(["原文"] * len(ids)), *rejected]
    if template == "memory_lab.html":
        expected = f"引用 {len(ids)} 条原片" if ids else "无可引用原片"
        assert expected in result["summary"]
