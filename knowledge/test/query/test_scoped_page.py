"""SC-354 / TEST-354 双频页实际脚本与页面所见的条件一致。"""
import json
from types import SimpleNamespace

import pytest

from knowledge.test.query import test_workbench_form as form
from knowledge.test.query.bge_modes import mode_cases
from knowledge.test.query.bge_terminal import _expected
from knowledge.test.query.test_qwen_page import _ROOT, _catalog


def _page():
    from knowledge.test.query.scoped_page import expected_scoped_page

    return expected_scoped_page(_ROOT).decode("utf-8")


def test_catalog_and_boundaries():
    page = _page()
    assert _catalog(page) == {key: intent.question for key, intent in mode_cases().items()}
    visible = page.split("<body>")[1].split("<script")[0]
    assert all(word in visible for word in ("60 Hz", "75 Hz", "1080p", "Milvus Lite", "BGE-M3",
                                              "合成手册", "固定规划", "模拟", "HyDE", "接口对比"))
    assert not any(word in visible for word in ("Qwen", "五个问题", "冲突", "不可行", "资料不足",
                                                 "textarea", "contenteditable", "120 Hz"))
    assert page.count('name="rate"') == 2 and page.count('name="case"') == 5


@pytest.fixture
def run(monkeypatch):
    page = _page()
    monkeypatch.setattr(form, "PAGE", SimpleNamespace(exists=lambda: True, read_text=lambda encoding: page))
    return lambda js: form.replay(js, _catalog(page))


@pytest.mark.parametrize("stream", [False, True])
def test_current_question_and_citations_only(run, stream):
    rows = {key: _expected(key, intent) for key, intent in mode_cases().items()}
    calls = run("const rows=" + json.dumps(rows) + ",stream=" + json.dumps(stream) + ";" + r"""
result=(async()=>{
  const session_id='d'.repeat(48);
  assert.equal(nodes.question.textContent,catalog.D1);
  for(const [id,row] of Object.entries(rows)){
    change(id.split('-')[0],'on');
    if(id!=='compare') change(id.endsWith('-60')?'hz60':'hz75','on');
    for(const rate of ['hz60','hz75']) assert.equal(nodes[rate].disabled,id==='compare');
    assert.equal(nodes.question.textContent,catalog[id]);
    assert.equal(nodes.summary.textContent+nodes.evidence.textContent+nodes.steps.textContent,'');
    nodes.stream.checked=stream;
    response=stream?{session_id,task_id:'q_'+'a'.repeat(32)}:{session_id,...row};
    await submit();
    if(stream){
      assert.ok(nodes.run.disabled && nodes.D5.disabled && nodes.hz75.disabled && nodes.hz60.disabled);
      await submit();
      streams.at(-1).frame('progress',{done_list:[],running_list:['路径与取证'],answer:'PRIVATE'});
      assert.equal(nodes.summary.textContent+nodes.evidence.textContent,'');
      streams.at(-1).frame('final',row);
    }
    assert.equal(nodes.hz60.disabled,id==='compare');
    assert.equal(nodes.summary.textContent,row.answer.split('\n')[0]);
    const articles=nodes.evidence.children;
    assert.equal(articles.length,row.citation_origins.length+(id==='D3'?1:0));
    assert.equal(articles.filter(a=>a.children.length===2).length,row.citation_origins.length);
    if(id==='D3'){
      const missing=articles.filter(a=>!a.children.length);
      assert.equal(missing.length,1);
      assert.equal(missing[0].textContent,'D3 的HDMI 与 VGA 同时输出（1080p 75Hz）未找到适用依据。');
    }
    for(const ref of row.citation_origins)
      assert.ok(nodes.evidence.textContent.includes(ref.item+' · 原片 '+ref.chunk_id));
  }
  return calls;
})();
""")
    assert [url for url, _ in calls] == ["/query"] * 9
    for i, ((_, body), intent) in enumerate(zip(calls, mode_cases().values(), strict=True)):
        assert body == dict(query=intent.question, is_stream=stream, **({"session_id": "d" * 48} if i else {}))


@pytest.mark.parametrize("alter", [
    "nodes.hz60.checked=true", "nodes.hz75.checked=false", "nodes.D2.checked=true",
    "nodes.D1.checked=false", "nodes.question.textContent=catalog['D1-60']",
])
def test_invalid_selection_no_dispatch(run, alter):
    assert run(alter + ";result=submit().then(()=>calls);") == []


def test_switch_and_interrupt(run):
    row = json.dumps(_expected("D1", mode_cases()["D1"]))
    assert run("const row=" + row + ";" + r"""
result=(async()=>{
  const session_id='a'.repeat(48);
  response={...row,session_id};
  await submit();
  assert.ok(nodes.evidence.textContent.includes('75Hz'));
  change('hz60','on');
  assert.equal(nodes.evidence.textContent,'');
  assert.equal(nodes.question.textContent,catalog['D1-60']);
  response={session_id,task_id:'q_'+'a'.repeat(32)};
  nodes.stream.checked=true;
  await submit();
  streams[0].frame('error',{});
  assert.ok(!nodes.run.disabled && !nodes.hz75.disabled && streams[0].closed);
  change('hz75','on');
  streams[0].frame('final',row);
  assert.equal(nodes.evidence.textContent+nodes.summary.textContent,'');
  assert.equal(nodes.question.textContent,catalog.D1);
  return calls.length;
})();
""") == 2
