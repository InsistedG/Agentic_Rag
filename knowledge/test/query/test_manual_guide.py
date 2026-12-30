"""SC-379 / TEST-379 实际宿主的内联页面，逐项补齐并核对交付原文。"""
import json
from types import SimpleNamespace

import pytest

from knowledge.test.query import test_workbench_form as form
from knowledge.test.query.bge_markdown import questions
from knowledge.test.query.bge_markdown_delivery import _expected
from knowledge.test.query.test_manual_conditions import client, lab, manifest
from knowledge.test.query.test_qwen_page import _catalog


@pytest.fixture
def page(client):
    response = client.get("/front/guide.html")
    assert response.status_code == 200
    assert "no-store" in response.headers["cache-control"]
    assert "connect-src 'self'" in response.headers["content-security-policy"]
    assert _catalog(response.text) == {key: q.question for key, q in questions().items()}
    return response.text


def test_scope(page):
    body = page.split("<body>")[1].split("<script")[0]
    assert body.count("<textarea") == 1 and body.count("<select") == 3
    assert all(v in body for v in ("请勿输入个人信息", "1080p", "75 Hz", "60 Hz", "识别", "确认", "固定规划",
                                   "模拟 HyDE", "合成", "BGE", "Milvus Lite"))


@pytest.fixture
def script(page, monkeypatch):
    monkeypatch.setattr(form, "PAGE", SimpleNamespace(exists=lambda: True, read_text=lambda encoding: page))
    setup = "const rows=" + json.dumps({k: _expected(k, q) for k, q in questions().items()}) + ";" + """
const original=context.fetch, checks=[];
let reply;
context.fetch=async (url,opts)=>{
  if(url!=='/query/conditions') return original(url,opts);
  assert.equal(opts.method,'POST');
  assert.equal(opts.credentials,'omit');
  assert.equal(opts.redirect,'error');
  assert.ok(opts.signal && opts.headers['Content-Type'].startsWith('text/plain'));
  checks.push(opts.body);
  return reply();
};
const identify=()=>nodes.review.emit('click');
const edit=text=>change('draft',text,'input');
const ok=value=>({ok:true,status:200,json:async()=>value});
const values={dock:'D1',resolution:'1080',rate:'75'};
"""
    return lambda js: form.replay(setup + js, _catalog(page))


@pytest.mark.parametrize("stream", [False, True])
def test_all_subsets(script, stream):
    data = script("const stream="+json.dumps(stream)+";" + r"""
result=(async()=>{
  const session_id='c'.repeat(48);
  for(const [key,row] of Object.entries(rows)){
    const target={...values,dock:key.split('-')[0],rate:key.endsWith('-60')?'60':'75'};
    for(let mask=0;mask<8;mask++){
      const partial={...target}, missing=[];
      Object.keys(target).forEach((k,i)=>{if(mask & (1<<i)){partial[k]=null;missing.push(k)}});
      edit('typed '+key+mask);
      const before=calls.length;
      await submit();
      assert.ok(nodes.run.disabled);
      assert.equal(nodes.evidence.textContent+nodes.summary.textContent,'');
      reply=()=>ok(partial);
      await identify();
      for(const name of Object.keys(values)){
        assert.equal(nodes[name+'Field'].hidden, !missing.includes(name));
      }
      for(const name of missing.reverse()){
        assert.ok(nodes.run.disabled);
        assert.equal(nodes[name].value,'');
        await submit();
        change(name,target[name]);
      }
      assert.equal(calls.length,before);
      assert.equal(nodes.question.textContent,catalog[key]);
      assert.ok(!nodes.run.disabled);
    }
    nodes.stream.checked=stream;
    response=stream?{session_id,task_id:'q_'+'a'.repeat(32)}:{session_id,...row};
    await submit();
    if(stream){
      assert.ok(nodes.draft.disabled && nodes.rate.disabled && nodes.review.disabled);
      streams.at(-1).frame('final',row);
    }
    assert.equal(nodes.summary.textContent,row.answer.split('\n')[0]);
    const articles=nodes.evidence.children;
    const details=articles.filter(a=>a.children.length).map(a=>a.children[2]);
    assert.equal(details.length,key==='D3'?3:key==='D5'?5:4);
    for(const detail of details)assert.ok(detail.children[1].children[1].textContent.includes(target.rate+'Hz'));
    change('rate',target.rate==='60'?'75':'60');
    assert.equal(nodes.evidence.textContent+nodes.summary.textContent+nodes.asked.textContent,'');
    assert.notEqual(nodes.question.textContent,catalog[key]);
  }
  return {checks,calls};
})();
""")
    assert len(data["checks"]) == 64
    assert [v["query"] for url, v in data["calls"] if url == "/query"] == [q.question for q in questions().values()]


def test_stale_and_faults(script):
    result = script("""
result=(async()=>{
  edit('first');
  let finish;
  reply=()=>new Promise(resolve=>finish=resolve);
  const late=identify();
  edit('second');
  reply=()=>ok({...values,rate:null});
  await identify();
  finish(ok(values)); await late;
  assert.ok(nodes.run.disabled && !nodes.rateField.hidden);
  change('rate','60');
  assert.equal(nodes.question.textContent,catalog['D1-60']);
  nodes.draft.value='different';
  await submit();
  for(const bad of [null,{}, {...values,dock:'D4'}, {...values,rate:75}, {...values,resolution:'720'},
                    {...values,rate:['60']}, {...values,extra:'PRIVATE'}]){
    edit('t'); reply=()=>ok(bad); await identify(); await submit();
    assert.ok(nodes.run.disabled && !nodes.notice.textContent.includes('PRIVATE'));
  }
  for(const response of [()=>({status:422}),()=>{throw Error('PRIVATE')}]){
    edit('t'); reply=response; await identify(); await submit();
    assert.ok(nodes.run.disabled && !nodes.notice.textContent.includes('PRIVATE'));
  }
  edit('x'.repeat(201)); await identify();
  assert.ok(!checks.includes('x'.repeat(201)));
  edit('ok'); reply=()=>ok(values); await identify();
  assert.equal(nodes.question.textContent,catalog.D1);
  nodes.question.textContent=catalog.D2; await submit();
  return calls;
})();
""")
    assert not result
