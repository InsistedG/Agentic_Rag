"""HTTP 错误的用户提示、手动重试与原会话绑定。"""
import pytest

from knowledge.test.query.test_workbench_form import replay


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("status,expected", [
    (401, "会话已失效"), (404, "会话已失效"), (409, "等待"),
    (422, "检查问题"), (503, "暂时不可用"), (500, "稍后重试"),
    (403, "稍后重试"), (0, "稍后重试"),
])
def test_workbench_retry(status, expected, stream):
    """TEST-233 / SC-233 鉴权失败清除旧号，其余失败不切换，绝不自动重试。"""
    text = replay(f"const code={status}, stream={str(stream).lower()};" + r"""
result=(async()=>{
  const sid='a'.repeat(48), nextSid='b'.repeat(48);
  const direct={status:'completed',outcome:'direct',error:'',answer:'你好，可以问我设备接口和双屏接法。',
                running_list:[],done_list:['路径与取证']};
  const original=context.fetch;
  nodes.stream.checked=false;
  response={...direct,session_id:sid};
  await submit();
  assert.equal(nodes.state.textContent,'已回复');
  let reads=0;
  context.fetch=async(url,opts)=>{
    await original(url,opts);
    if(code===0) throw Error('PRIVATE');
    return {ok:false,status:code,json:async()=>{reads++;return {detail:'PRIVATE'}}};
  };
  nodes.stream.checked=stream;
  change('question','A1 有哪些接口？','input');
  await submit();
  assert.equal(reads,0);
  assert.equal(calls.length,2);
  assert.equal(streams.length,0);
  assert.equal(calls[1][1].session_id,sid);
  assert.equal(nodes.state.textContent,'未完成');
  assert.equal(nodes.question.value,'A1 有哪些接口？');
  assert.ok(!nodes.run.disabled && !nodes.question.disabled);
  const message=nodes.summary.textContent;
  assert.doesNotMatch(message,/PRIVATE|你好|已回复/);
  const expired=code===401||code===404;
  context.fetch=original;
  change('question','你好','input');
  response={session_id:expired?nextSid:sid,...(stream?{task_id:'q_'+'a'.repeat(32)}:direct)};
  await submit();
  assert.equal(calls.length,3);
  assert.equal(calls[2][1].session_id,expired?undefined:sid);
  if(stream) streams[0].frame('final',direct);
  assert.equal(nodes.state.textContent,'已回复');
  return message;
})();
""")
    assert expected in text
    if status in (401, 404):
        assert "重新提交" in text
