"""单轮工作台的发布屏障、原片与可重试状态。"""
import json

import pytest

from knowledge.test.query.test_workbench_form import replay


_ACTIONS = r"""
result=(async()=>{
 const sid='a'.repeat(48), tid='q_'+'c'.repeat(32);
 const verified=['路径与取证','定向补查 1','核验陈述和来源','答案已核验'];
 const chunk='9103463245941075';
 const answer='已核实的接口规格\n\nA1 有 USB-A。〔A1 · 原片 '+chunk+'〕';
 const ok={status:'completed',outcome:'facts',answer,done_list:verified,error:''};
 let payload={...ok};
 switch(scenario){
 case 'unknown':payload={...ok,outcome:'unknown',answer:'资料不足，尚无法确认。',done_list:['保守退出']};break;
 case 'clarify':payload={...ok,outcome:'clarify',answer:'请补充或确认刷新率。',done_list:['路径与取证']};break;
 case 'missing_grade':payload.done_list=['路径与取证'];break;
 case 'unsupported':payload.outcome='unknown';payload.done_list=['保守退出'];break;
 case 'contradiction':payload.outcome='yes';payload.done_list=[...verified,'保守退出'];break;
 case 'unverified':payload.outcome='clarify';payload.done_list=['路径与取证'];break;
 case 'bare_exit':payload={...ok,outcome:'unknown',answer:'PRIVATE',done_list:['保守退出']};break;
 case 'bare_clarify':payload={...ok,outcome:'clarify',answer:'请补充或确认PRIVATE。',done_list:[]};break;
 case 'bare_direct':payload={...ok,outcome:'direct',answer:'PRIVATE',done_list:[]};break;
 case 'no_grade_body':payload={...ok,outcome:'unknown',answer:'资料未通过核验，尚无法确认。',done_list:['保守退出']};break;
 case 'running':payload.running_list=['核验陈述和来源'];break;
 case 'wrong_title':payload.outcome='no';break;
 case 'extra_text':payload.answer+='\n\nPRIVATE';break;
 case 'failed':payload.status='failed';break;
 case 'partial':payload.error='PRIVATE';break;
 case 'bad_type':payload.answer={};break;
 case 'empty':payload.answer=' ';break;
 case 'bad_code':payload.outcome='invalid';break;
 case 'no_refs':payload.answer='没有依据的肯定';break;
 case 'transport':unreadable=true;break;
 }
 nodes.stream.checked=stream;
 response={session_id:sid,generation:1,...(stream?{task_id:tid}:payload)};
 change('question','  A1 有哪些接口？  ','input');
 await submit();
 assert.equal(calls.length,1);
 assert.equal(calls[0][0],'/query');
 assert.deepEqual(JSON.parse(JSON.stringify(calls[0][1])),{query:'A1 有哪些接口？',is_stream:stream});
 const text=()=>nodes.summary.textContent+nodes.evidence.textContent;
 if(stream && !unreadable){
  const s=streams[0];
  assert.equal(s.url,'/stream/'+tid);
  s.frame('progress',{done_list:['路径与取证'],running_list:['定向补查 1','PRIVATE'],status:'completed'});
  s.frame('delta',{delta:'PRIVATE'});
  assert.ok(nodes.run.disabled && !text().includes('PRIVATE'));
  assert.match(nodes.steps.textContent,/定向补查 1/);
  assert.doesNotMatch(nodes.steps.textContent,/PRIVATE/);
  await submit();
  assert.equal(calls.length,1);
  if(scenario==='disconnect')s.emit('error');
  else if(scenario==='bad_json')s.emit('final',{data:'PRIVATE'});
  else if(scenario==='idle') Array.from(timers.values()).forEach(t=>t.fn());
  else s.frame('final',payload);
  assert.ok(s.closed);
 }
 assert.ok(!nodes.run.disabled);
 assert.doesNotMatch(text(),/PRIVATE/);
 if(scenario==='ok'){
  assert.match(text(),/已核实的接口规格/);
  assert.ok(text().includes(chunk) && text().includes('USB-A'));
  assert.match(nodes.steps.textContent,/答案已核验/);
 }else if(['unknown','clarify','no_grade_body'].includes(scenario)){
  assert.ok(text().includes(payload.answer));
 }else{
  assert.doesNotMatch(text(),/A1 有 USB|已核实|没有依据的肯定/);
  assert.match(nodes.state.textContent,/未完成/);
 }
 const old=streams[0];
 unreadable=false;nodes.stream.checked=true;response={session_id:sid,generation:1,task_id:tid};
 change('question','你好','input');await submit();
 assert.equal(calls.length,2);
 assert.equal(calls[1][1].query,'你好');
 const latest=streams.at(-1);
 if(old){
  old.frame('final',ok);old.emit('error');
  assert.ok(nodes.run.disabled && !latest.closed && !text().includes(chunk));
 }
 latest.frame('final',{status:'completed',answer:'您好',outcome:'direct',done_list:[]});
 assert.equal(text(),'您好');
 assert.ok(!nodes.run.disabled && latest.closed && timers.size===0);
 return calls.length;
})();
"""


@pytest.mark.parametrize("stream,scenario", [
    *((mode, case) for mode in [False, True] for case in (
        "ok", "unknown", "clarify", "missing_grade", "failed", "partial", "bad_type",
        "empty", "bad_code", "no_refs", "transport", "unsupported", "contradiction", "unverified",
        "bare_exit", "bare_clarify", "bare_direct", "no_grade_body", "running", "wrong_title", "extra_text")),
    (True, "disconnect"), (True, "bad_json"), (True, "idle"),
])
def test_workbench_delivery(stream, scenario):
    """TEST-225 / SC-225 只有合法交付可见，进度不泄漏正文，失效后的新请求独立。"""
    assert replay(f"const stream={str(stream).lower()},scenario='{scenario}';" + _ACTIONS) == 2


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("ids,valid", [
    (("-9223372036854775808",), True), (("-9007199254740993",), True),
    (("0",), True), (("-1", "9223372036854775807"), True),
    (("00",), False), (("-0",), False), (("+1",), False),
    (("9223372036854775808",), False), (("-9223372036854775809",), False),
    (("1", "9007199254740993.0"), False), (("5", "0002"), False),
    (("5", "１"), False), (("5", "1e3"), False), (("5", "-"), False),
])
def test_workbench_signed_refs(stream, ids, valid):
    """TEST-225 / SC-225 编号须是规范有符号 INT64。混入损坏引用时不能发布部分结果。"""
    result = replay("const ids=" + json.dumps(ids) + ",stream=" + json.dumps(stream) + ";" + r"""
result=(async()=>{
 const data={session_id:'a'.repeat(48),status:'completed',outcome:'facts',error:'',
    done_list:['路径与取证','核验陈述和来源','答案已核验'],
    answer:['已核实的接口规格',...ids.map(id=>'A1 有 USB-A。〔A1 · 原片 '+id+'〕')].join('\n\n')};
 nodes.stream.checked=stream;
 response=stream?{session_id:data.session_id,task_id:'q_'+'c'.repeat(32)}:data;
 await submit();
 if(stream) streams[0].frame('final',data);
 assert.ok(!nodes.run.disabled);
 return [nodes.state.textContent,nodes.evidence.children.map(e=>e.children[0]?.textContent),nodes.summary.textContent];
})();
""")
    state, refs, summary = result
    if valid:
        assert state == "已核实" and refs == ["A1 · 原片 " + key for key in ids]
    else:
        assert state == "未完成" and refs == [] and "已核实" not in summary
