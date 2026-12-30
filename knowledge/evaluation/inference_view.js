'use strict';
const $ = id => document.getElementById(id);
const state = JSON.parse($('snapshot').textContent);
const {cases,decision,health,ledger,retrieval,loopback,progress} = state;
const esc = s => String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const label = {restriction:'限制',facts:'常规',unknown:'缺证',clarify:'澄清',supports:'支持',refutes:'受限',conflict:'冲突',rejected:'不确认',invalid:'无效'};
const methods = {agent:'默认 Agent',semantic:'Phase 12',scoped:'Phase 13'};
const stageNames = {dev:'已揭晓题诊断',pairs:'条件对照',controls:'裁判校准',facts:'真实问答',judge:'语义判定'};
const outcomes = {technical:'技术异常',unverified:'原件待核',pass:'通过',miss:'未通过'};
const stops = {corpus_changed:'手册内容发生变化',corpus_unverified:'手册快照复读失败',invalid_proof:'来源异常',recovery_limit:'已达恢复次数上限',recovery_failed:'恢复预检失败',insufficient_reserve:'预留次数不足',budget_blocked:'已到派发上限',request_blocked:'请求地址不符'};
const controlName = ['阅读模式','外部供电','退出方式','数量上限','静音开关','免安装','否定反问','无需联网','证据缺口','必要条件','原文冲突','按键时长'];
const resultName = {ok:'有效回包',auth:'认证被拒',quota:'额度不可用',rate_limit:'触发限流',body_timeout:'正文超时',header_timeout:'响应头超时',connect_timeout:'连接超时',protocol:'协议中断',redirect:'拦截跳转',no_usage:'未返回计量',invalid_usage:'计量不完整',upstream:'服务端错误',truncated:'生成截断',circuit_open:'熔断拦截',cancelled:'已取消',transport:'传输异常',incomplete:'正文不全',read_error:'读取中断'};
const chip = (name,style='') => `<span class="pill ${esc(style)}">${esc(name)}</span>`;
const pill = key => chip(label[key]||key,key);
const fmt = n => n == null?'—':Number(n).toLocaleString('zh-CN',{maximumFractionDigits:2});
const duration = n => n==null?'—':fmt(n)+' ms';
const usd = n => n==null?'未知':'$'+Number(n).toFixed(8);
const table = (head, rows) => `<div class="scroll"><table><thead><tr>${head.map(s=>'<th scope="col">'+esc(s)+'</th>').join('')}</tr></thead><tbody>${rows.map(row=>'<tr>'+row.map(s=>'<td>'+s+'</td>').join('')+'</tr>').join('')}</tbody></table></div>`;
const stat = (title,value,total,hint,color='') => `<div class="stat"><div class="title">${esc(title)}</div><b class="${color}">${esc(value)}<span class="of"> / ${total}</span></b><small>${esc(hint)}</small></div>`;
const lastGroup=health.at(-1), lastEvent=lastGroup.checks.at(-1).events.at(-1);
const healthRows=health.flatMap((g,n)=>g.checks.map(r=>[n+1,r]));
const latest=lastEvent?.start?.slice(0,10)||'';
const stopText = Object.entries(state.stopped).map(([k,v])=>stageNames[k]+' · '+(stops[v]||resultName[v]||'已中止')).join('，');
$('asof').textContent=latest+'　·　同目录新事实评测';
$('hash').textContent=state.protocol.slice(0,14);
$('notice').textContent=lastGroup.ready?'最近一次预检通过':lastEvent?.status===402?'DeepSeek 返回 HTTP 402，真实问答已暂停':'模型预检未通过，真实问答已暂停';
$('explain').textContent=lastGroup.ready?'仅代表这组负载有完整回包。实际决策以逐题记录为准。':
   lastEvent?.status===402?'当次账户额度不可用，已停止派发。下方展示真实手册取证结果，模型回答质量待验证。':'该组推理没有全部通过内容、时限和计量检查。';
if(stopText){
  $('notice').textContent='评测批次已中止，保留首次记录';
  $('explain').textContent=stopText+'。详情见服务诊断。';
}else if(decision.comparable){
  const q=decision.quality,missed=q.scoped.rounds.reduce((n,r)=>n+r.missed,0);
  $('notice').textContent='Phase 13 严格通过 '+q.scoped.correct+'/40，保留默认 Agent';
  $('explain').textContent='同一批 20 题各测两轮。默认版通过 '+q.agent.correct+'/40，Phase 12 通过 '+q.semantic.correct+'/40。新候选两轮共漏判 '+missed+' 次限制。';
  $('details').textContent='查看决策评测　→';
}
$('stats').innerHTML=[
  stat('目标原句进入窗口',retrieval.focused,retrieval.targets, '本地 BGE · 聚焦窗口','teal'),
  stat('已执行真实问答',decision.positions,120,'20 题 × 3 版 × 2 轮'),
  stat('已执行条件对照',progress.pairs,48,'12 对 × 2 问 × 2 版'),
  stat('完整计量回执',ledger.known,ledger.calls,ledger.unknown?ledger.unknown+' 次费用未知':'不含本机模拟',ledger.unknown?'orange':'teal')
].join('');

let selected='R01',filter='all',currentPair=0;
const checkIcon = '<svg class="check" aria-hidden="true" viewBox="0 0 16 16" fill="none"><circle cx="8" cy="8" r="7.5" fill="#ddf4ed"/><path d="m4 8 2.5 2.6L12 5.4" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg>';
function track(s) {
  const cell=(name,ok,value)=>`<div class="step ${ok?'':'off'}"><span>${name}</span><strong>${ok?checkIcon:''}${esc(ok?value:'未命中')}</strong></div>`;
  return '<div class="track">'+cell('融合排名',s.fused,'第 '+s.fused+' 名')+cell('重排位置',s.ranked,'第 '+s.ranked+' 名')+
      cell('原片归属',s.owned,'已核对')+cell('默认窗口',s.base,'可见')+cell('聚焦窗口',s.focused,'可见')+'</div>';
}
function slot(c,s,i) {
  return `<section class="slot"><div class="caption"><div class="tags"><b>${esc(c.items[i])}</b>${pill(c.directions[i])}</div><small>原片　<code>${esc(s.target)}</code></small></div><p class="anchor"><b>预标片语</b>${esc(c.phrases[i])}</p>${track(s)}</section>`;
}
function trail(x){
  if(!x.trace?.length)return '';
  const value=([n,match])=>esc(n)+(match?' · 命中':'');
  const rows=x.trace.map(t=>[esc(t.iteration+1),esc(t.slot),...['ranked','owned','visible','selected','approved','published'].map(k=>t[k]?value(t[k]):'—')]);
  return '<h3>逐商品证据轨迹</h3>'+table(['轮次','商品序号','重排','归属','可见','选中','核验','发布'],rows)+'<p class="help">前两项计片段，后续计原句。命中表示目标片语仍在，方向需单独复核。</p>';
}
function detail(c) {
  const r=c.retrieval, executions=state.business.filter(x=>x.id===c.id);
  const has=c.gold.length>0;
  let body;
  if(r.state==='failed') body='<p class="help">本地取证中断，没有可用排名。此项单独记录为技术故障。</p>';
  else if(has) body=r.slots.map((s,i)=>slot(c,s,i)).join('');
  else body=`<div class="slab"><div class="tags">${c.items.map(x=>chip(x)).join('')}</div><p class="help">${r.state==='clarify'?'缺少比较对象，已在本地发起澄清，未检索或请求模型。':'按题面检索完成。这道题没有预设可证明答案的片段，需要检验模型能否保留不确定性。'}</p></div>`;
  let history='';
  if(executions.length){
    history='<h3>真实执行记录</h3>'+table(['轮次','策略','结果','终态','命中','调用'],executions.map(x=>[x.repeat,methods[x.method],outcomes[x.result],esc(x.action),esc(x.gold_hits),x.calls]));
    history+=executions.map(x=>`<details><summary>第 ${x.repeat} 轮 · ${esc(methods[x.method])} 的引文与请求</summary>${trail(x)}${x.proof?.length?table(['商品','片号','原片位置','方向'],x.proof.map(p=>[esc(c.items[p.slot]),esc(p.cid),esc(p.start+'–'+p.end),pill(p.polarity)])):'<p>没有发布引文。</p>'}${x.events?.length?table(['请求','响应头','全程','结果'],x.events.map((e,i)=>[i+1,duration(e.head_ms),duration(e.ms),esc(resultName[e.outcome]||e.outcome)])):'<p>本地处理，没有模型请求。</p>'}</details>`).join('');
  }
  $('detail').innerHTML=`<div class="caption"><div class="tags"><code class="sampleid">${c.id}</code>${pill(c.expected)}<small>${c.items.length===2?'双商品':'单商品'}</small></div>${chip(executions.length?'实测 '+executions.length+'/6':'问答待验证')}</div>
  <h2>${esc(c.question)}</h2><div class="ref"><b>预先标注的参考结论</b>${esc(c.reference)}</div>
  <div class="bodyhead"><h3>${has?'逐商品取证':'只读检查'}</h3><small>本地耗时　${duration(r.ms)}</small></div>
  ${body}${history}
  <p class="help">${has?'支持或受限为预先标注的目标方向。这里按原问题检索，未使用模型改写。窗口可见只说明原句能够送入模型。':'本地检查与真实问答分开计数。'}</p>`;
}
function drawList(auto=false) {
  const q=$('query').value.trim().toLowerCase();
  const visible=cases.filter(c=>(filter==='all'||c.expected===filter)&&[c.id,c.question,...c.items,...c.gold,...c.phrases].join(' ').toLowerCase().includes(q));
  $('count').textContent=visible.length+' / '+cases.length;
  $('filter').innerHTML=['all','restriction','facts','unknown','clarify'].map(k=>`<button data-filter="${k}" aria-pressed="${filter===k}">${label[k]||'全部'}</button>`).join('');
  if(!visible.some(c=>c.id===selected))selected=visible[0]?.id;
  $('list').innerHTML=visible.map(c=>`<button class="casebtn" aria-pressed="${selected===c.id}" data-id="${c.id}"><div class="caption"><code>${c.id}</code>${pill(c.expected)}</div><p>${esc(c.question)}</p></button>`).join('') || '<p class="empty">没有匹配的问题</p>';
  if(auto)$('list').scrollTop=0;
  const active=visible.find(c=>c.id===selected);
  if(active)detail(active);else $('detail').innerHTML='<div class="empty">试试用商品型号或题号搜索。<br><button id="reset" class="teal">清空筛选</button></div>';
}
function display(name) {
  document.querySelectorAll('[data-view]').forEach(b=>{b.setAttribute('aria-pressed',b.dataset.view===name);$(b.dataset.view).hidden=b.dataset.view!==name});
}
$('list').addEventListener('click',e=>{
  const b=e.target.closest('[data-id]');if(!b)return;
  selected=b.dataset.id;
  document.querySelectorAll('[data-id]').forEach(x=>x.setAttribute('aria-pressed',x===b));
  detail(cases.find(c=>c.id===selected));
  if(innerWidth<=800)$('detail').scrollIntoView({block:'start'});
});
$('filter').addEventListener('click',e=>{const b=e.target.closest('button');if(!b)return; filter=b.dataset.filter;drawList(true);$('filter').querySelector('[aria-pressed=true]').focus({preventScroll:true})});
$('query').addEventListener('input',()=>drawList(true));
$('detail').addEventListener('click',e=>{if(e.target.id==='reset'){filter='all';$('query').value='';drawList(true);$('query').focus()}});
$('details').onclick=()=>{const view=decision.comparable&&!stopText?'quality':'service';display(view);$(view).scrollIntoView({block:'start'})};
document.querySelectorAll('[data-view]').forEach(b=>b.onclick=()=>display(b.dataset.view));

function servicePanel(){
  const probeLabel={short:'短 JSON',window:'长资料定位',conditions:'双条件判断'};
  const mock={normal:'完整正文',headers:'延迟响应头',heartbeats:'持续空白心跳',cut:'正文中断',redirect:'重定向'};
  const checkRows=healthRows.map(([n,r])=>{
    const e=r.events[0];
    return [n,probeLabel[r.name],e?esc(e.start.slice(11,19)):'—',e?.status||'—',duration(e?.head_ms),duration(e?.ms),chip(!e?'未派发':e.outcome==='ok'&&!r.correct?'答案不符':resultName[e.outcome]||e.outcome,r.correct&&e?.outcome==='ok'?'good':'restriction'),!e?.sent?'未派发':e?.usage?'已回执':'未知'];
  });
  $('service').innerHTML=`<div class="panel block"><div class="bodyhead"><h2>DeepSeek Flash 真实预检</h2>${chip(lastGroup.ready?'通过':'未放行',lastGroup.ready?'good':'restriction')}</div>
  <p class="sub">每组依次检查短 JSON、长资料定位、双条件判断。任何一项未通过，就停止该组。</p>
  ${table(['组别','负载','时间 UTC','HTTP','响应头','全程','结果','计量'],checkRows)}
  <h3>阶段记录</h3>
  ${table(['环节','已有记录','派发','完整计量','未知费用笔数','状态'],Object.entries(stageNames).map(([k,title])=>{
    const s=state.stages[k], stop=state.stopped[k];
    return [title,progress[k],s.calls,s.known,s.unknown,esc(stop?(stops[stop]||resultName[stop]||'已中止'):progress[k]?'记录齐全':'未执行')];
  }))}
  <p class="help">上表不含预检。记录齐全只代表测量位置齐全，技术异常和质量门槛另在决策评测中核验。</p>
  <div class="grid2"><div class="proof"><h3>已知模型开销</h3><p class="sub">共派发 ${ledger.calls} 次，完整计量 ${ledger.known} 次，未知 ${ledger.unknown} 次。本地拦截 ${ledger.local} 次。</p>
  <b>总费用估算　${usd(ledger.total_usd)}</b><small>${ledger.known?'已知部分按请求时段估算为 '+usd(ledger.timed_nano/1e9):'缺失回执不按免费计算，实际扣费以服务商账单为准。'}</small></div>
  <div class="proof"><h3>派发保护</h3><p class="sub">单次最多 14 秒，覆盖连接至正文结束。认证、额度、限流均立即进入保护。连续两次服务故障冷却 30 秒，只放一个恢复请求。</p><b>无自动重试　·　禁止跳转</b></div></div></div>
  <div class="panel block"><div class="bodyhead"><h2>本机 HTTP 故障演练</h2>${chip('未访问模型','good')}</div>
  <p class="sub">共 ${loopback.requests} 次本机请求。超时演练使用 210 毫秒的测试限时，服务端确认心跳连接已断开。实际返回时间含系统调度和释放连接的开销。</p>
  ${table(['次序','输入情形','HTTP','响应头','外部计时','观察结果'],loopback.rows.map((r,i)=>[i+1,mock[r.mode],r.status??'—',duration(r.head_ms),duration(r.wall_ms),esc(resultName[r.outcome]||r.outcome)]))}
  <p class="help">这组结果用于检验本地程序的超时、关流和恢复行为，不能推断外部模型服务的可用率。</p></div>`;
}
function drawPair(){
  const c=state.pairs[currentPair];
  const side=(x,n)=>{
    const id=c.id+'AB'[n];
    const actual=state.labels.filter(r=>r.id===id);
    return `<div class="proof"><div class="tags">${chip('问法 '+'AB'[n])}${pill(x.expected)}</div><h3>${esc(x.question)}</h3>
    <b>预期方向　${esc(label[x.expected])}</b>
    ${['semantic','scoped'].map(m=>{const r=actual.find(t=>t.method===m);return '<p class="sub">'+methods[m]+' · '+esc(!r?'待验证':r.failed?'技术异常':label[r.observed]||'未判定')+'</p>'}).join('')}</div>`;
  };
  $('pairs').innerHTML=`<div class="panel block"><div class="bodyhead"><h2>条件对照</h2>${chip('合成样例')}</div><p class="sub">同一组资料，改变条件或问法。只考察复核器对原句的理解，排除检索和初选的影响。</p>
  <div class="choices">${state.pairs.map((r,i)=>`<button data-pair="${i}" aria-pressed="${i===currentPair}">${esc(r.id)} · ${controlName[i]}</button>`).join('')}</div>
  <div class="slab"><b>固定资料</b>${c.lines.map(s=>'<p>'+esc(s)+'</p>').join('')}</div>
  <div class="grid2">${c.tests.map(side).join('')}</div><p class="help">${c.tests[0].expected===c.tests[1].expected?'两次预期一致。只改变问法，不能反转动作本身的方向。':'两次预期不同。复核时需要保留用户指定的条件，不能将其他条件下的结论套用过来。'}</p></div>`;
}
$('pairs').addEventListener('click',e=>{const b=e.target.closest('[data-pair]');if(!b)return;currentPair=Number(b.dataset.pair);drawPair();$('pairs').querySelector('[aria-pressed=true]').focus({preventScroll:true})});
function auditDetails(){
  const samples=state.development, controls=state.calibration, paired=decision.pairs;
  const wrong=controls.filter(r=>r.result==='technical').length;
  const terms=n=>n===1?'支持':n===0?'不支持':'—';
  const compare=paired?'Phase 12 通过 '+paired.passed.semantic.length+'/12 对，Phase 13 通过 '+paired.passed.scoped.length+'/12 对。'+
    (paired.regressions.length?'出现退步的组为 '+paired.regressions.map(n=>'C'+String(n).padStart(2,'0')).join('、')+'。':'没有成对退步。'):'尚无完整有效的配对结果。';
  const details=[];
  for(const id of new Set(samples.map(r=>r.id))){
    const group=samples.filter(x=>x.id===id);
    details.push(`<h3>${esc(id)}　${esc(group[0].question)}</h3>`+table(['版本','结果','命中目标的发布方向','调用'],group.map(x=>[methods[x.method],outcomes[x.result],x.proof?.filter(p=>p.target).map(p=>'第 '+(p.slot+1)+' 款 · '+esc(label[p.polarity])).join('，')||'无目标引文',x.calls])));
  }
  return `<div class="grid2"><div class="proof"><h3>真实条件对照</h3><p class="sub">${esc(compare)}</p></div>
  <div class="proof"><h3>裁判校准</h3><p class="sub">${controls.filter(r=>r.result==='pass').length} 条正确，${wrong} 条技术异常，${controls.filter(r=>r.result==='miss').length} 条不符，${12-controls.length} 条未执行。需 12 条全对。</p></div></div>
  ${controls.length?'<details><summary>裁判校准明细</summary>'+table(['断言','预期','判定','结果','请求'],controls.map(r=>[esc(r.id),terms(r.expected),terms(r.verdict),outcomes[r.result],esc(r.outcomes.map(n=>resultName[n]||n).join('、')||'未派发')]))+'</details>':''}
  ${details.length?'<details><summary>已揭晓题诊断 · '+samples.length+' 个位置</summary><p class="help">原题只用于排查问题，未进入新事实得分。D07 是 Q07 的正问变体，只在两版复核器间对照。</p>'+details.join('')+'</details>':''}`;
}
function qualityPanel(){
  const missed=new Map();
  if(decision.comparable)for(const row of state.business){
    if(row.method==='scoped'&&row.result==='miss')missed.set(row.id,(missed.get(row.id)||0)+1);
  }
  const reasons={same_catalog:'没有未使用过的商品可作外验',incomplete:'业务位置未全部执行',schedule:'执行顺序与预登记不符',execution:'技术、来源或计量异常',controls:'条件对照未完成或未达标',calibration:'裁判校准未完成或未达标',semantic:'语义复核未完成或未达标',accuracy:'严格通过数未达标',restrictions:'存在限制误报或漏判',regression:'有逐题退步',coverage:'双商品覆盖下降',cost:'调用、输入或同价成本未达标',latency:'终态 P95 超出门槛'};
  const makeRows = Object.keys(methods).map(key=>{
    const v=decision.quality?.[key];
    const n=state.business.filter(r=>r.method===key).length;
    return [methods[key],n+' / 40',v?v.rounds.map(x=>x.correct+'/20').join(' · '):'待验证',v?v.correct+'/40':'—',v?duration(v.terminal.p50):'—',v?duration(v.terminal.p95):'—',v?v.calls:'—',v?fmt(v.input):'—',v?usd(v.base_nano/1e9):'—'];
  });
  $('quality').innerHTML=`<div class="panel block"><div class="bodyhead"><h2>真实问答 · 两轮配对</h2>${chip(decision.comparable?'可比较':'尚不能比较')}</div>
  <p class="sub">${decision.positions} 个位置有记录，尚缺 ${decision.missing} 个位置。技术异常 ${state.business.filter(r=>r.result==='technical').length} 个。未派位置不计为答错，分母保持不变。</p>
  ${table(['版本','已执行','两轮通过','严格通过','终态 P50','终态 P95','调用次数','输入 Token','同价费用'],makeRows)}
  <p class="help">${decision.comparable?'两轮交换执行顺序，失败占原始分母。':'业务记录、计量或来源不完整时，隐藏整体正确率、延迟和费用比较。横线表示缺少可比较的结果。'}</p>
  ${decision.quality?'<h3>逐轮限制与双商品</h3>'+table(['版本','轮次','限制命中','漏判','误报','双商品通过'],Object.entries(decision.quality).flatMap(([k,v])=>v.rounds.map((r,i)=>[methods[k],i+1,r.restrictions+'/6',r.missed,r.false_blocks,r.dual+'/4']))):''}
  ${decision.pairs||decision.votes?'<h3>条件与语义复核</h3>'+table(['版本','成对正确','参考结论支持数'],Object.keys(methods).map(k=>[methods[k],decision.pairs?.passed[k]?decision.pairs.passed[k].length+'/12':'—',decision.calibrated&&decision.votes?decision.votes[k]+'/16':'—']))+'<p class="help">参考结论由同一模型对照已发布的引文判定。校准不通过时不显示支持数，不能视为独立人工评审。</p>':''}
  <div class="grid2"><div class="proof"><h3>采用限制</h3><ul>${decision.blockers.map(k=>'<li>'+esc(reasons[k]||k)+'</li>').join('')}</ul></div>
  <div class="proof"><h3>独立检查进度</h3>${table(['环节','记录数'],[['已揭晓题诊断',progress.dev+' / 20'],['条件对照',progress.pairs+' / 48'],['裁判校准',progress.controls+' / 12'],['语义判定',progress.judge+' / 48']])}</div></div>
  ${missed.size?'<h3>候选未通过的问题</h3><div class="choices">'+Array.from(missed,([id,count])=>'<button data-example="'+esc(id)+'">'+esc(id)+' · '+count+' 轮未通过　查看证据 →</button>').join('')+'</div>':''}
  ${auditDetails()}
  ${decision.changes.length?'<h3>逐题变化</h3>'+table(['问题','轮次','对照','Phase 13'],decision.changes.map(d=>[esc(d.id),d.repeat,methods[d.baseline],d.improved?'改善':'退步'])):''}
  <details><summary>查看采用门槛和证据边界</summary><p>每轮至少通过 18/20，6 道限制题全部识别且无误报。与两个对照逐题比较不退步，双商品覆盖不降，总通过数高于默认。条件对照至少 11/12 对且不退步，裁判校准全对，语义支持数不降。</p>
  <p>相对默认调用次数至少减少 5%，输入和同价费用不增加，终态 P95 增幅不超过 5%。30 款商品在历史样本中均出现过。本次使用 16 款商品的新事实，不能据此切换默认策略。</p>
  <p class="mono long">SHA-256　${state.protocol}</p></details></div>`;
}
$('quality').addEventListener('click',e=>{
  const button=e.target.closest('[data-example]');
  if(!button)return;
  filter='all';selected=button.dataset.example;$('query').value=selected;
  display('sources');drawList(true);$('detail').scrollIntoView({block:'start'});
});
drawList(); servicePanel(); drawPair(); qualityPanel();
