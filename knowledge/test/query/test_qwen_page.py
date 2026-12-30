"""TEST-335 / SC-335 五题固定页面。Node 运行真实内联脚本，不启动浏览器或推理进程。"""
import json
from pathlib import Path
import re
import subprocess
import sys
from types import SimpleNamespace

import pytest

from knowledge.test.query import test_workbench_form as form
from knowledge.test.query.bge_cases import cases
from knowledge.test.query.bge_terminal import _expected


_ROOT = Path(__file__).resolve().parents[3]
_TEMPLATE = Path("knowledge/api/agent_workbench.html")
_QUESTIONS = {key: intent.question for key, intent in cases().items()}


def _page():
    from knowledge.test.query.qwen_page import expected_qwen_page

    return expected_qwen_page(_ROOT).decode("utf-8")


def _catalog(page):
    return json.loads(page.split('<script id="catalog" type="application/json">')[1].split('</script>')[0])


def test_fixed_catalog_and_limits():
    page = _page()
    visible = page.split("<body>")[1].split("<script")[0]
    assert all(word in visible for word in ("Qwen", "规划", "Milvus Lite", "BGE-M3", "预编码", "重排",
                                              "模拟", "HyDE", "合成手册", "实时进度", "接口对比"))
    assert not re.search(r"<(?:textarea|select)|contenteditable|可直接编辑|单品接口|资料不足|冲突|不可行", visible)
    assert re.findall(r'<input type="([^"]+)"', visible) == ["radio"] * 5 + ["checkbox"]
    assert visible.count('type="submit"') == 1
    assert _catalog(page) == _QUESTIONS
    assert _page() == page and "__WORKBENCH_DATA__" not in page
    assert "规划与 HyDE 生成采用模拟结果" not in page
    assert "输入 1 至 2000 个字符" not in page


def test_standalone_page_with_standard_library():
    script = """import sys
from pathlib import Path
root = Path.cwd()
sys.path.insert(0, str(root / 'knowledge/test/query'))
from qwen_page import expected_qwen_page
sys.stdout.buffer.write(expected_qwen_page(root))
"""
    result = subprocess.run([sys.executable, "-I", "-B", "-S", "-c", script],
                            cwd=_ROOT, capture_output=True, timeout=8, check=True)
    assert result.stdout == _page().encode("utf-8")


@pytest.fixture
def script(monkeypatch):
    """直接运行出厂页面，沿用单轮工作台的 Node DOM、fetch、SSE 与定时器。"""
    page = _page()
    monkeypatch.setattr(form, "PAGE", SimpleNamespace(exists=lambda: True, read_text=lambda encoding: page))
    return lambda steps: form.replay(steps, _catalog(page))


def test_choose_without_dispatch(script):
    visible, calls = script(r"""
const preview=[nodes.question.textContent];
for(const id of Object.keys(catalog)){
  change(id,'on');
  preview.push(nodes.question.textContent);
}
result=[preview,calls];
""")
    assert visible == [_QUESTIONS["D1"], *_QUESTIONS.values()]
    assert not calls


@pytest.mark.parametrize("stream", [False, True])
def test_canonical_requests_and_verified_origins(script, stream):
    rows = {key: _expected(key, intent) for key, intent in cases().items()}
    calls = script("const rows=" + json.dumps(rows) + ",stream=" + json.dumps(stream) + ";" + r"""
result=(async()=>{
  const session_id='a'.repeat(48);
  for(const [id,row] of Object.entries(rows)){
    change(id,'on');
    assert.equal(nodes.question.textContent,catalog[id]);
    assert.equal(nodes.evidence.children.length,0);
    assert.equal(nodes.summary.textContent,'');
    nodes.stream.checked=stream;
    nodes.question.value='A1 有哪些接口？';
    response=stream?{session_id,task_id:'q_'+'b'.repeat(32)}:{session_id,...row};
    await submit();
    if(stream){
      assert.ok(nodes.run.disabled && nodes.stream.disabled && nodes.compare.disabled);
      const events=streams.at(-1);
      const sent=calls.length;
      await submit();
      assert.equal(calls.length,sent);
      events.frame('progress',{done_list:[],running_list:['路径与取证'],answer:'PRIVATE'});
      assert.equal(nodes.process.hidden,false);
      assert.equal(nodes.summary.textContent,'');
      assert.equal(nodes.evidence.children.length,0);
      events.frame('final',row);
      assert.ok(events.closed && !timers.size);
    }
    assert.ok(!nodes.run.disabled && !nodes.stream.disabled && !nodes.compare.disabled);
    assert.equal(nodes.asked.textContent,catalog[id]);
    assert.equal(nodes.summary.textContent,row.answer.split('\n')[0]);
    for(const origin of row.citation_origins){
      assert.ok(nodes.evidence.textContent.includes(origin.item+' · 原片 '+origin.chunk_id));
    }
    assert.ok(nodes.evidence.textContent.includes('首轮 · 向量检索'));
  }
  return calls;
})();
""")
    assert [url for url, _ in calls] == ["/query"] * 5
    assert [item["query"] for _, item in calls] == list(_QUESTIONS.values())
    assert all(item["is_stream"] is stream for _, item in calls)


def test_modified_display_cannot_change_request(script):
    assert script(r"""
result=(async()=>{
  nodes.question.value=nodes.question.textContent='A1 有哪些接口？';
  await submit();
  return calls;
})();
""") == []


@pytest.mark.parametrize("failure", ["expired", "server", "invalid", "missing", "interrupted", "timeout"])
def test_failure_discards_prior_result_and_allows_one_manual_retry(script, failure):
    data = _expected("D1", cases()["D1"])
    assert script("const row=" + json.dumps(data) + ",failure=" + json.dumps(failure) + ";" + r"""
result=(async()=>{
  const sid='a'.repeat(48), original=context.fetch;
  nodes.stream.checked=false;
  response={...row,session_id:sid};
  await submit();
  assert.ok(nodes.evidence.textContent.includes('原片'));
  if(['expired','server','invalid'].includes(failure)){
    context.fetch=async (url,opts)=>{
      await original(url,opts);
      return {ok:false,status:{expired:401,server:503,invalid:422}[failure]};
    };
    await submit();
    if(failure==='invalid') assert.match(nodes.summary.textContent,/重新选择/);
  }else{
    nodes.stream.checked=true;
    response={session_id:sid,task_id:'q_'+'b'.repeat(32)};
    await submit();
    const events=streams.at(-1);
    if(failure==='missing') events.frame('final',{...row,done_list:['路径与取证']});
    if(failure==='interrupted') events.frame('error',{});
    if(failure==='timeout') [...timers.values()][0].fn();
    assert.ok(events.closed && !timers.size);
    events.frame('final',row);
  }
  assert.equal(calls.length,2);
  assert.equal(nodes.state.textContent,'未完成');
  assert.equal(nodes.evidence.textContent,'');
  assert.ok(!nodes.run.disabled && !nodes.stream.disabled && !nodes.D1.disabled);
  assert.equal(nodes.question.textContent,catalog.D1);
  context.fetch=original;
  nodes.stream.checked=false;
  response={...row,session_id:failure==='expired'?'c'.repeat(48):sid};
  await submit();
  assert.equal(calls.length,3);
  assert.equal(calls[2][1].session_id,failure==='expired'?undefined:sid);
  return nodes.evidence.textContent.includes('原片');
})();
""")


@pytest.mark.parametrize(("old", "new"), [
    ('id="form"', 'id="changed"'),
    ('<div class="actions">', '<div class="actions"><div class="actions">'),
    ('__WORKBENCH_DATA__', '{}'),
    ("el('run').disabled = false;", ""),
    ("  const stream =", "  const stream = 0; const stream ="),
    ("if(!publish(data))", "if(false)"),
    ('</form>', '<textarea></textarea></form>'),
])
def test_template_drift_is_rejected(tmp_path, old, new):
    from knowledge.test.query.qwen_page import expected_qwen_page

    text = (_ROOT / _TEMPLATE).read_text(encoding="utf-8")
    assert text.count(old) == 1
    target = tmp_path / _TEMPLATE
    target.parent.mkdir(parents=True)
    target.write_text(text.replace(old, new), encoding="utf-8")
    with pytest.raises(ValueError, match="invalid_workbench_template"):
        expected_qwen_page(tmp_path)
