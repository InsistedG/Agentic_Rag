"""SC-372 / TEST-372 对真实内联脚本检查当前模式、全文和高亮。"""
import json
from types import SimpleNamespace

import pytest

from knowledge.test.query import bge_markdown as lab, test_workbench_form as form
from knowledge.test.query.bge_markdown_delivery import _expected
from knowledge.test.query.test_qwen_page import _ROOT, _catalog


def _page():
    from knowledge.test.query.markdown_page import expected_manual_page
    return expected_manual_page(_ROOT).decode("utf8")


def test_reader_scope(isolated):
    page = _page()
    assert _catalog(page) == {key: q.question for key, q in lab.questions().items()}
    visible = page.split("<body>")[1].split("<script")[0]
    assert all(s in visible for s in ("原文", "合成", "35", "固定规划", "模拟 HyDE", "BGE", "Milvus Lite"))
    from bs4 import BeautifulSoup
    markup = BeautifulSoup(visible, "html.parser")
    assert markup.find("textarea") is None
    assert not any(s in markup.get_text() for s in ("接口对比", "Qwen", "资料冲突", "不可行", "135"))
    assert page.count('name="case"') == 4 and page.count('name="rate"') == 2


@pytest.fixture
def run(isolated, monkeypatch):
    page = _page()
    monkeypatch.setattr(form, "PAGE", SimpleNamespace(exists=lambda: True, read_text=lambda encoding: page))
    rows = {k: _expected(k, q) for k, q in lab.questions().items()}
    docs = {d["chunk_id"]: d["content"] for d in lab.corpus()}
    data = "const rows=" + json.dumps(rows) + ",docs=" + json.dumps(docs) + ";"
    return lambda js: form.replay(data + js, _catalog(page))


@pytest.mark.parametrize("stream", [False, True])
def test_intact_paragraph_and_highlight(run, stream):
    calls = run("const stream=" + json.dumps(stream) + ";" + r"""
result=(async()=>{
  const session_id='d'.repeat(48);
  let count=0;
  for(const [key,row] of Object.entries(rows)){
    change(key.split('-')[0],'on');
    change(key.endsWith('-60')?'hz60':'hz75','on');
    assert.equal(nodes.question.textContent,catalog[key]);
    assert.equal(nodes.summary.textContent+nodes.evidence.textContent+nodes.steps.textContent,'');
    nodes.stream.checked=stream;
    response=stream?{session_id,task_id:'q_'+'a'.repeat(32)}:{session_id,...row};
    await submit();
    if(stream){
      assert.ok(nodes.hz60.disabled && nodes.D5.disabled && nodes.run.disabled);
      streams.at(-1).frame('progress',{done_list:[],running_list:['路径与取证'],answer:'PRIVATE'});
      assert.equal(nodes.summary.textContent+nodes.evidence.textContent,'');
      streams.at(-1).frame('final',row);
    }
    assert.equal(nodes.summary.textContent,row.answer.split('\n')[0]);
    const articles=nodes.evidence.children;
    const lines=row.answer.split('\n\n').slice(1);
    assert.equal(articles.length,lines.length);
    for(const [i,article] of articles.entries()){
      const match=lines[i].match(/^(.+)〔(.+) · 原片 (\d+)〕$/);
      if(!match){
        assert.equal(key,'D3');
        assert.equal(article.children.length,0);
        continue;
      }
      const [,text,item,id]=match;
      const [source,origin,detail]=article.children;
      assert.ok(source.textContent.includes(item+' · 原片 '+id));
      assert.ok(origin.textContent.includes('向量检索'));
      const [label,body]=detail.children;
      assert.ok(label.textContent.includes('原文'));
      assert.equal(body.textContent,docs[id]);
      assert.equal(body.children[1].textContent,text);
      assert.equal(body.children[1].className,'quoted');
      assert.ok(text.includes(key.endsWith('-60')?'60Hz':'75Hz'));
      count++;
    }
    assert.ok(!nodes.run.disabled);
  }
  assert.equal(count,32);
  return calls;
})();
""")
    assert [body["query"] for url, body in calls if url == "/query"] == [q.question for q in lab.questions().values()]


@pytest.mark.parametrize("fault", ["other", "mode", "other_id", "foreign", "short", "duplicate", "unsafe",
                                   "origin", "missing", "source", "extra", "no_clips"])
def test_bad_evidence_fails_closed_then_recovers(run, fault):
    run("const fault=" + json.dumps(fault) + ";" + r"""
result=(async()=>{
  const session_id='c'.repeat(48);
  change('D5','on');
  const row=JSON.parse(JSON.stringify(rows.D5));
  let lines=row.answer.split('\n\n');
  if(fault==='other') lines[1]=lines[1].replace('〔D5','〔D2');
  if(fault==='mode') lines[1]=lines[1].replace('75Hz','60Hz');
  if(fault==='other_id') lines[1]=lines[1].replace('9300000000000042','9300000000000043');
  if(fault==='foreign') lines[2]=lines[2].replace('9300000000000042','9300000000000012');
  if(fault==='short') lines.splice(2,1);
  if(fault==='duplicate') lines[2]=lines[1];
  if(fault==='unsafe') lines[1]='<b>PRIVATE</b>'+lines[1];
  if(fault==='origin') delete row.citation_origins;
  if(fault==='missing') lines.pop();
  if(fault==='source') row.citation_origins[0].hits[0].channel='kg';
  if(fault==='extra') lines.push('D1 的双路输出未找到适用依据。');
  if(fault==='no_clips') lines=[lines[0]];
  row.answer=lines.join('\n\n');
  nodes.stream.checked=false;
  response={session_id,...row};
  await submit();
  assert.equal(nodes.evidence.children.length,0);
  assert.ok(!nodes.summary.textContent.includes('PRIVATE'));
  assert.equal(nodes.state.textContent,'未完成');
  response={session_id,...rows.D5};
  await submit();
  assert.equal(nodes.evidence.children.length,5);
  return calls;
})();
""")
