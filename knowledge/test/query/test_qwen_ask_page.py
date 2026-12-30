"""TEST-343 / SC-343 使用独立宿主实际响应中的内联脚本。"""
import json
from types import SimpleNamespace

import pytest

from knowledge.test.query import test_workbench_form as form
from knowledge.test.query.bge_cases import cases
from knowledge.test.query.bge_terminal import _expected
from knowledge.test.query.test_qwen_delivery import lab
from knowledge.test.query.test_qwen_host import workbench
from knowledge.test.query.test_qwen_page import _catalog, _QUESTIONS, _page
from knowledge.test.query.test_qwen_questions import VARIANTS


@pytest.fixture
def page(workbench):
    response = workbench.client.get("/front/ask.html")
    assert response.status_code == 200
    assert "no-store" in response.headers["cache-control"]
    assert "connect-src 'self'" in response.headers["content-security-policy"]
    return response.text


def test_ask_page(page, workbench):
    assert _catalog(page) == _QUESTIONS
    assert workbench.client.get("/front/chat.html").text == _page()
    assert not workbench.client.cookies and not workbench.planner.requests
    body = page.split("<body>")[1].split("<script")[0]
    assert body.count("<textarea") == 1 and "maxlength" not in body
    assert all(word in body for word in ("合成手册", "模拟", "HyDE", "Qwen", "Milvus Lite", "BGE",
                                         "VGA", "HDMI", "75Hz", "识别", "确认", "请勿输入个人信息"))
    assert all(key in body for key in ("D1", "D2", "D3", "D5", "A1", "B2"))


@pytest.fixture
def script(page, monkeypatch):
    monkeypatch.setattr(form, "PAGE", SimpleNamespace(exists=lambda: True, read_text=lambda encoding: page))
    setup = """
const original=context.fetch, checks=[];
let resolveResponse;
context.fetch=async (url, opts)=>{
  if(url!=='/query/resolve') return original(url,opts);
  assert.equal(opts.method,'POST');
  assert.ok(opts.signal);
  assert.ok(opts.headers['Content-Type'].startsWith('text/plain'));
  checks.push(opts.body);
  return resolveResponse();
};
const match=key=>({ok:true,json:async()=>({case:key})});
const identify=()=>nodes.review.emit('click');
const edit=text=>change('draft',text,'input');
"""
    return lambda steps: form.replay(setup + steps, _catalog(page))


@pytest.mark.parametrize("stream", [False, True])
def test_preview_then_confirm(script, stream):
    rows = {key: _expected(key, intent) for key, intent in cases().items()}
    calls, checks = script("const [rows,texts,stream]=" + json.dumps([rows, VARIANTS, stream]) + ";" + r"""
result=(async()=>{
  assert.ok(nodes.run.disabled);
  nodes.display.emit('click');
  assert.ok(nodes.draft.value.includes('75Hz'));
  nodes.ports.emit('click');
  assert.ok(nodes.draft.value.includes('A1'));
  await submit();
  assert.equal(checks.length+calls.length,0);
  for(const [key,row] of Object.entries(rows)){
    edit(texts[key][Number(stream)]);
    assert.ok(nodes.run.disabled && !nodes.review.disabled);
    assert.equal(nodes.question.textContent+nodes.summary.textContent+nodes.evidence.textContent,'');
    resolveResponse=()=>match(key);
    await identify();
    assert.equal(calls.length,checks.length-1);
    assert.equal(nodes.question.textContent,catalog[key]);
    assert.ok(!nodes.run.disabled);
    const session_id='a'.repeat(48);
    nodes.stream.checked=stream;
    response=stream?{session_id,task_id:'q_'+'b'.repeat(32)}:{session_id,...row};
    await submit();
    if(stream){
      assert.ok(nodes.run.disabled && nodes.draft.disabled && nodes.review.disabled && nodes.display.disabled);
      await submit();
      await identify();
      assert.equal(nodes.summary.textContent,'');
      streams.at(-1).frame('final',row);
    }
    assert.ok(!nodes.draft.disabled && !nodes.review.disabled && !nodes.run.disabled);
    assert.equal(nodes.summary.textContent,row.answer.split('\n')[0]);
    assert.ok(nodes.evidence.textContent.includes('原片'));
  }
  return [calls,checks];
})();
""")
    assert [url for url, _ in calls] == ["/query"] * 5
    assert [item["query"] for _, item in calls] == list(_QUESTIONS.values())
    assert checks == [pair[int(stream)] for pair in VARIANTS.values()]


def test_invalid_late_or_modified(script):
    assert script(r"""
result=(async()=>{
  edit('x'.repeat(201));
  await identify();
  assert.ok(!checks.length && nodes.run.disabled);
  edit('PRIVATE');
  let finish;
  resolveResponse=()=>new Promise(r=>{finish=r});
  const pending=identify();
  edit('new');
  edit('PRIVATE');
  finish(match('D1'));
  await pending;
  await submit();
  assert.ok(nodes.run.disabled && !nodes.question.textContent);
  for(const bad of [()=>match('__proto__'),()=>match(['D1']),()=>match('D4'),
      ()=>({ok:true,json:async()=>({case:'D1',other:'PRIVATE'})}),
      ()=>{throw Error('PRIVATE')},()=>({ok:false,status:422}),()=>({ok:false,status:503})]){
    resolveResponse=bad;
    await identify();
    await submit();
    assert.ok(!nodes.question.textContent && nodes.run.disabled && !nodes.review.disabled);
    assert.ok(nodes.notice.textContent && !nodes.notice.textContent.includes('PRIVATE'));
  }
  resolveResponse=()=>match('D2');
  await identify();
  nodes.question.textContent=catalog.D3;
  await submit();
  await identify();
  nodes.draft.value='NEW';
  await submit();
  return calls;
})();
""") == []
