"""在 Node 内回放真实正文、原片与核验摘要渲染，不连接服务。"""
import json
import os
import re
import subprocess

import pytest

from knowledge.test.query.test_decision_receipt import _END, _EXTRA, _START, _terminal
from knowledge.test.query.test_memory_preview import _template
from knowledge.test.query.test_signed_receipt import _INVALID, _VALID


_SCRIPT = r"""
const vm=require('node:vm');
const {script,results}=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
function createElement(tag){
  const children=[];
  return {tag,children,textContent:'',append(...nodes){
    for(const n of nodes){
      n.after=next=>children.splice(children.indexOf(n)+1,0,next);
      children.push(n);
    }
  },replaceChildren(n){children.length=0;this.append(n);this.firstElementChild=n}};
}
const context=vm.createContext({document:{createElement}});
vm.runInContext(script,context,{timeout:1000});
function show(result){
  const body=createElement('div');
  const proofs=()=>body.children.filter(n=>n.className?.split(' ').includes('proof'));
  body.querySelectorAll=s=>{
    if(s!=='.proof small')throw Error();
    return proofs().flatMap(p=>p.children.filter(c=>c.tag==='small'));
  };
  const before=JSON.stringify(result);
  context.render(body,result.answer);
  context.showVerification(body,result);
  if(JSON.stringify(result)!==before)throw Error('changed result');
  const summary=body.children.find(n=>n.tag==='details');
  return {lines:body.children.filter(n=>n!==summary).map(n=>n.textContent),
    summary:summary?.children[0].textContent||'',
    proof:proofs().map(n=>n.children.map(c=>[c.tag,c.className||'',c.textContent]))};
}
process.stdout.write(JSON.stringify(results.map(show)));
"""


def _render(*results):
    _, html = _template()
    make = re.search(r"^function make\(.*?^\}", html, re.S | re.M)[0]
    fragment = html[html.index("function verificationSummary"):html.index("const bottom")]
    payload = dict(script=make + "\n" + fragment, results=results)
    env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "WINDIR") if k in os.environ}
    proc = subprocess.run(["node", "-e", _SCRIPT], input=json.dumps(payload), env=env,
                          timeout=10, capture_output=True, check=True, encoding="utf-8")
    return json.loads(proc.stdout)


def _row(item, key, *hits):
    return dict(item=item, chunk_id=key, hits=[dict(channel=c, round=r) for c, r in hits])


def _result(rows, rounds=2):
    extra = (_EXTRA if rounds == 2 else _EXTRA[:2 * rounds])
    refs = [f"{r['item']} · 原片 {r['chunk_id']}" for r in rows]
    text = "\n\n".join(["结论", *(f"原句{i}〔{ref}〕" for i, ref in enumerate(refs)), "待核实"])
    return dict(_terminal(_START + extra + _END), answer=text, citation_origins=rows)


def test_citation_origin_page_match():
    """TEST-201 / SC-201 同型号相邻大整数、冲突和多条同片原句按精确标识匹配，不按位置配对。"""
    one = _row("D5", "9007199254740992", ("embedding", 1))
    two = _row("D5", "9007199254740993", ("hyde", 2))
    three = _row("S6", "-9223372036854775808", ("kg", 3))
    rows = [two, three, one, two]
    result = dict(_result(rows), outcome="conflict", citation_origins=[one, two, three])
    view, = _render(result)
    assert view["summary"] == "补查 2 轮 · 引用 4 条原片 · 核验过程"
    assert view["lines"] == ["结论", "原句0", "原句1", "原句2", "原句3", "待核实"]
    labels = ["补查 1 · HyDE 检索", "补查 2 · 图谱回查", "首轮 · 向量检索", "补查 1 · HyDE 检索"]
    for row, label, proof in zip(rows, labels, view["proof"], strict=True):
        assert proof == [["small", "", f"{row['item']} · 原片 {row['chunk_id']}"], ["span", "origin", label]]


@pytest.mark.parametrize("rounds", [0, 1, 2])
def test_citation_origin_page_limits(rounds):
    """TEST-201 / SC-201 64 片、最多九对轮次渠道、有符号整数边界，保留真实多次命中。"""
    hits = [(c, r) for r in range(1, rounds + 2) for c in ("embedding", "hyde", "kg")]
    ids = [*_VALID, *(str(i) for i in range(2, 59))]
    assert len(ids) == 64
    rows = [_row("A1", cid, *hits) for cid in ids]
    view, = _render(_result(rows, rounds))
    expected = [f"{r} · {c}" for r in ("首轮", "补查 1", "补查 2")[:rounds + 1]
                for c in ("向量检索", "HyDE 检索", "图谱回查")]
    assert "引用 64 条原片" in view["summary"]
    assert all(len(proof) == 2 and proof[1][2].split("　/　") == expected for proof in view["proof"])


def test_citation_origin_page_narrow():
    """TEST-201 / SC-201 长来源标签与编号分行，窄屏允许断行，保留原片文字样式。"""
    _, html = _template()
    style = re.search(r"\.proof \.origin\s*\{([^}]+)\}", html)
    assert style and "display:block" in style[1] and "overflow-wrap:anywhere" in style[1]


def test_citation_origin_page_invalid():
    """TEST-201 / SC-201 缺项、错项、超界、隐藏原片、未知字段或错误渠道均整组拒绝，不影响摘要。"""
    first = _row("A1", "1", ("embedding", 1))
    last = _row("B1", "2", ("kg", 3))
    valid = _result([first, last])
    plain = {k: v for k, v in valid.items() if k != "citation_origins"}
    bad = [None, False, "private", {}, [], [first], [first, last, first], [first, first],
           [first, last, _row("C1", "3", ("embedding", 1))]]
    altered = [None, [], {}, dict(last, title="private"), dict(last, item="B2"),
               dict(last, item=["B1"]), dict(last, chunk_id=2), dict(last, chunk_id=["2"]),
               dict(last, chunk_id="9223372036854775808"), dict(last, chunk_id="-9223372036854775809")]
    bad_hits = [[], None, {}, [None], [[]], [dict(channel="kg")], [dict(round=2)],
                last["hits"] * 2, last["hits"] * 10, [dict(last["hits"][0], score="private")]]
    bad_hits += [[dict(channel=c, round=1)] for c in ("web", "KG", "constructor", "__proto__", [], ["kg"], None)]
    bad_hits += [[dict(channel="kg", round=r)] for r in (None, 0, -1, 2.5, 4, "3", True, [2])]
    altered += [dict(last, hits=h) for h in bad_hits]
    bad += [[first, invalid] for invalid in altered]
    old, *rejected = _render(plain, *(dict(valid, citation_origins=value) for value in bad))
    assert "引用 2 条原片" in old["summary"] and all(len(p) == 1 for p in old["proof"])
    assert rejected == [old] * len(bad)


def test_citation_origin_page_scope():
    """TEST-201 / SC-201 同号异主、未完成轮次、无效条数和异常型号即便匹配正文也不得标注。"""
    first = _row("A1", "1", ("embedding", 1))
    groups = [[first, _row("B1", "1", ("kg", 2))], [_row("B1", "2", ("kg", 3))],
              [_row("D2", str(i), ("embedding", 1)) for i in range(65)]]
    groups.extend([first, _row(item, "2", ("hyde", 2))] for item in ("A1 ", "<tag>", "D"*65, "A1 · 原片 1"))
    groups.extend([first, _row("D1", cid, ("hyde", 2))] for cid in _INVALID)
    cases = [_result(rows, rounds=1) for rows in groups]
    plain = [{k: v for k, v in row.items() if k != "citation_origins"} for row in cases]
    assert _render(*cases) == _render(*plain)


def test_citation_origin_page_invalid_key():
    """TEST-201 / SC-201 型号和编号边界必须固定，禁止将原片分隔符混入编号冒充相同展示文字。"""
    row = _result([_row("A1 · 原片 1", "2", ("embedding", 1))])
    malformed = dict(row, citation_origins=[_row("A1", "1 · 原片 2", ("embedding", 1))])
    shown, = _render(malformed)
    assert shown["proof"] == [[["small", "", "A1 · 原片 1 · 原片 2"]]]


def test_citation_origin_page_no_receipt():
    """TEST-201 / SC-201 无完整核验流程、失败、澄清或任务未结束时不从投影恢复来源。"""
    valid = _result([_row("D2", "1", ("embedding", 1))])
    results = [dict(valid, **change) for change in (
        dict(done_list=[]), dict(done_list=_START + _END[:-1]), dict(status="failed"),
        dict(error="failed"), dict(outcome="clarify"), dict(running_list=["待查"]),
    )]
    for shown in _render(*results):
        assert not shown["summary"] and shown["proof"] == [[["small", "", "D2 · 原片 1"]]]
