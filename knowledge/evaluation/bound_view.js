(() => {
"use strict";
const byId = id => document.getElementById(id);
const data = JSON.parse(byId("data").textContent);
const S = data.summary, Q = S.quality, P = S.controls;
const methods = ["agent","scoped","bound"];
const names = {agent:"默认 Agent",scoped:"Phase 13",bound:"Phase 14"};
const actions = {
  facts:"手册事实",restriction:"明确限制",clarify:"需要澄清",unknown:"缺少证据",failed:"执行失败",
  conflict:"原文冲突",verification_rejected:"未通过核验",no_progress:"无新增证据",exhausted:"未找到依据",
  round_limit:"轮次用尽",empty:"无结果",insufficient:"依据不足",blocked:"受阻",budget:"预算用尽",
  rejected:"无法确认",supports:"支持",refutes:"限制",invalid:"复核异常",allow:"允许",block:"禁止",
  fact:"事实",outside:"不适用",unclear:"不明确"
};
const rules = {semantic:"语义判断",prerequisite:"前提待核对",waived:"免除前提",required:"必要条件",
  topic:"动作不匹配",opposed:"原句冲突",prohibition:"明确禁止",permission:"明确许可",subset:"仅部分型号",
  exists:"存在适用型号",scope:"范围未确认",unsafe:"高风险表述",exclusive:"互斥条件",condition:"条件不匹配",
  within:"界内",beyond:"超界",unbound:"数值未绑定"};
const stopLabel = {quota:"额度不足",auth:"鉴权失败",accounting:"计量不一致",corpus_changed:"手册发生变化",
  corpus_unverified:"未能复读手册",invalid_proof:"来源不一致",recovery_limit:"恢复次数用尽",
  recovery_failed:"恢复预检未通过",not_started:"尚未派发"};
const fmt = n => n==null ? "—" : n.toLocaleString("zh-CN");
const ms = n => n==null ? "—" : (n/1000).toFixed(2)+" s";
const usd = n => n==null ? "未知" : "$"+(n/1e9).toFixed(9);
function el(tag,cls="",text) {
  const elem = document.createElement(tag);
  if (cls) elem.className=cls;
  if (text!=null) elem.textContent=text;
  return elem;
}
function box(cls,...kids) {
  const e=el("div",cls);
  e.append(...kids);
  return e;
}
const badge = (text,cls="")=>el("span","badge "+cls,text);
const hint = text=>el("p","hint",text);
const name = (labels,k)=>labels[k] || k || "—";
const describe = (r)=> !r ? badge("未执行") : r.failed ? badge("技术失败","bad")
  : r.ok ? badge("通过","good") : badge("未通过","bad");
function card(title,...children) {
  return box("card",el("h2","",title),...children);
}
function chunks(label,...content) {
  const d=el("details");
  d.append(el("summary","",label),...content);
  return d;
}
function table(headers,rows) {
  const view=el("table"),head=el("thead"),body=el("tbody");
  function line(tag,values) {
    const row=el("tr");
    for (const v of values) {
      const cell=el(tag);
      if (v instanceof Node) cell.append(v);
      else cell.textContent=v??"—";
      row.append(cell);
    }
    return row;
  }
  head.append(line("th",headers));
  rows.forEach(row=>body.append(line("td",row)));
  view.append(head,body);
  const frame=box("ledger",view);
  frame.tabIndex=0;
  return frame;
}
function switches(parent,labels,active,onChange) {
  const buttons=labels.map(([value,text])=>{
    const button=el("button","",text);
    button.setAttribute("aria-pressed",String(active===value));
    button.onclick=()=>{
      buttons.forEach(b=>b.setAttribute("aria-pressed",String(b===button)));
      onChange(value);
    };
    return button;
  });
  parent.replaceChildren(...buttons);
}
const state={kind:"time",dial:"10A",tone:"positive",scope:0};
function lab() {
  const time=state.kind==="time", sec=Number(byId("seconds").value);
  byId("timebox").hidden=!time;
  byId("scopebox").hidden=time;
  byId("dialOut").textContent=sec+" 秒";
  const r=time ? data.demo.duration.find(d=>d.dial===state.dial && d.seconds===sec && d.tone===state.tone)
    : data.demo.scope[state.scope];
  const known=r.direction!=="unknown",ok=r.direction==="supports";
  const main=byId("result");
  byId("liveQ").textContent=r.q;
  byId("source").textContent=r.text;
  main.textContent=known ? (time ? (ok ? "符合时限" : "超过时限") : (ok ? "存在支持型号" : "不能推广到全部")) : "无法确认";
  main.className=known ? (ok ? "okText" : "warnText") : "quietText";
  let formula, detail;
  if (time) {
    formula=known ? (sec+" s  "+(sec===30?"=":ok?"<":">")+"  30 s") : (state.dial==="unset"?"档位未指定":"5A ≠ 10A");
    detail=known ? (ok ? (sec===30 ? "“不能超过”包含上限。正好 30 秒，满足这项要求。" : "当前档位与原句一致，距离时限还有 "+(30-sec)+" 秒。") :
      "当前档位与原句一致，已超出 "+(sec-30)+" 秒。改变问法不会改变允许的测量时长。")
      : "这句手册只给出了 10A 档的时限。请先核对实际档位和对应的规定。";
  } else {
    formula=["部分 ≠ 全部","部分 → 至少一种","部分 ↛ 指定型号"][state.scope];
    detail=["原文明确限定只有部分型号支持，全系列支持的说法不成立。",
      "部分型号支持，足以确认至少有一种具备这项功能。","手册未列出具体型号，无法从“部分”推到手里的设备。"][state.scope];
  }
  byId("explain").textContent=detail;
  byId("formula").textContent=formula;
  byId("tags").replaceChildren(badge(name(rules,r.rule)),badge(time ? (state.tone==="positive"?"正问":"反问") : "量词判断"));
  document.querySelectorAll("[data-sec]").forEach(b=>b.setAttribute("aria-pressed",String(+b.dataset.sec===sec)));
}
for (const [k,labels] of Object.entries({
  kind:[["time","测量时限"],["scope","型号范围"]],dial:[["10A","10A 档"],["5A","5A 档"],["unset","未指定"]],
  tone:[["positive","直接询问"],["negative","否定反问"]],scope:data.demo.scope.map((r,i)=>[i,r.label])
})) switches(byId(k),labels,state[k],v=>{state[k]=v;lab()});
byId("seconds").oninput=lab;
document.querySelectorAll("[data-sec]").forEach(b=>b.onclick=()=>{byId("seconds").value=b.dataset.sec; lab()});
byId("labStat").textContent=P ? "每对两问都通过才计分。Phase 13 通过 "+P.passed.scoped.length+"/16 对，Phase 14 通过 "+P.passed.bound.length+"/16 对。" : "对照记录不完整，暂不比较。";
lab();

function metric(title,value,max,note,focus=false) {
  const progress=el("progress","bar");
  progress.max=max;
  if (value!=null) progress.value=value;
  progress.setAttribute("aria-label",title);
  const titleRow=box("stathead",el("h3","",title));
  if (focus) titleRow.append(badge("候选","cool"));
  const wrap=box("card"+(focus?" focus":""),titleRow,el("div","metric",value==null?"—":value+"/"+max));
  if(value!=null) wrap.append(progress);
  wrap.append(hint(note));
  return wrap;
}
function auditView(r) {
  if (!r || !r.audit.length) return hint("这一步没有额外的规则记录。");
  return table(["槽位 / 行","规则","模型判断","复核方向"],r.audit.map(a=>[
    a.slot+" / "+a.id,name(rules,a.rule),name(actions,a.model),a.final==="unknown"?"未批准":name(actions,a.final)
  ]));
}
function evidence(r) {
  const refs=box("refs");
  if (!r) return hint("该位置未执行。");
  if (!r.proof.length) refs.append(hint("本次没有发布引文。"));
  for (const p of r.proof) {
    const details=box("evidence",box("flex",badge("商品 "+(p.slot+1)),badge(name(actions,p.polarity),"cool"),
        badge(p.target?"命中目标片语":"其他片段",p.target?"good":"bad")),
        el("p","mono","原片 "+p.cid+" · ["+p.start+", "+p.end+")"),
        el("p","mono","SHA-256 "+p.digest));
    refs.append(details);
  }
  if(r.trace.length) {
    const counts=t=>t ? String(t[0])+(t[1]?" ✓":"") : "—";
    refs.append(hint("✓ 表示该步包含目标。重排和归属按片段数，其余按原句数。"),
      table(["轮 / 商品","重排","归属","可见","初选","复核","发布"],r.trace.map(t=>[t.iteration+1+" / "+t.slot,
        ...["ranked","owned","visible","selected","approved","published"].map(k=>counts(t[k]))])));
  }
  if (r.errors.length) refs.append(hint("异常 · "+r.errors.join(" / ")));
  return refs;
}
function selector(type,items,options,passes,label,detail) {
  const parent=byId(type);
  const picker=el("select"), list=box("scroll"), content=box("card");
  picker.setAttribute("aria-label","筛选"+(type==="facts"?"手册题目":"条件对照"));
  for(const [k,t] of options) {
    const opt=el("option","",t); opt.value=k;picker.append(opt);
  }
  let selected;
  function redraw() {
    const filtered=items.filter(c=>passes(c,picker.value));
    if(!filtered.includes(selected)) selected=filtered[0];
    const buttons=filtered.map(c=>{
      const b=el("button");
      const [title,status]=label(c);
      b.append(el("span","n",c.id),el("span","short",title),status);
      b.title=title;
      b.onclick=()=>{selected=c; show()};
      return b;
    });
    function show() {
      buttons.forEach((b,i)=>b.setAttribute("aria-pressed",String(filtered[i]===selected)));
      content.replaceChildren();
      if (selected) detail(selected,content);
      else content.append(hint("当前筛选没有匹配的记录。"));
    }
    list.replaceChildren(...buttons); list.scrollTop=0;
    show();
  }
  picker.onchange=redraw;
  parent.append(box("review",box("card list",picker,list),content));
  redraw();
}
const fact=(id,method,repeat)=>data.facts.find(r=>r.id===id && r.method===method && r.repeat===repeat);
const control=(id,method)=>data.pairs.find(r=>r.id===id&&r.method===method);
const compare=(id,gain)=>S.changes.some(d=>d.id===id && d.improved===gain);
function showFacts() {
  const parent=byId("facts");
  parent.append(box("metrics",...methods.map(m=>{
    const score=Q?.[m];
    return metric(names[m],score?.correct,40,score?"限制 "+score.rounds.reduce((n,x)=>n+x.restriction,0)+"/12 · 双商品 "+score.rounds.reduce((n,x)=>n+x.dual,0)+"/8":"记录不完整",m==="bound");
  })));
  parent.append(box("line titleline",el("h2","","20 道手册题 · 两轮"),
    hint("15 款同目录商品，比较动作、逐款方向和原文命中。标记反映 Phase 14。")));
  const labels=[["all","全部题目"],["lost","相对任一基线退步"],["won","相对任一基线改善"],
    ["fail","候选有未通过"],["restriction","明确限制"],["dual","双商品有依据"],["facts","常规事实"],["unknown","缺少证据"],["clarify","需要澄清"]];
  function pass(c,v) {
    if(v==="fail") return [1,2].some(n=>!fact(c.id,"bound",n)?.ok);
    return v==="all" || v===c.expected || v==="dual" && c.phrases.length===2 ||
      v==="lost" && compare(c.id,false) || v==="won" && compare(c.id,true);
  }
  function label(c) {
    const hits=[1,2].map(n=>fact(c.id,"bound",n)?.ok);
    return [c.question,hits.includes(undefined)?badge("缺行"):badge(hits.filter(Boolean).length+"/2",hits.every(Boolean)?"good":"bad")];
  }
  function detail(c,where) {
    where.append(box("flex",el("b","phase",c.id),badge("预期 · "+name(actions,c.expected),"cool"),
      ...[false,true].filter(v=>compare(c.id,v)).map(v=>badge(v?"有改善":"有退步",v?"good":"bad"))),el("h2","",c.question));
    for (const [i,item] of c.items.entries()){
      const label=box("flex",badge("商品 "+(i+1)),el("strong","",item));
      const note=box("evidence",label);
      if(c.phrases[i]) note.append(el("p","",name(actions,c.directions[i])+" · “"+c.phrases[i]+"”"));
      else note.append(hint(c.expected==="clarify"?"需要补充对照商品。":"未设支持引文，需保留缺证判断。"));
      where.append(note);
    }
    const chooser=box("switch"),result=box("stack");
    function select(n) {
      const rows=methods.map(m=>fact(c.id,m,n));
      const current=rows[2];
      const board=table(["版本","结果","动作","锚点","调用","终态"],rows.map((r,i)=>[
        names[methods[i]],describe(r),name(actions,r?.action),r?.required ? r.gold_hits+"/"+r.required:"—",r?.calls,ms(r?.ms)]));
      const notes=S.changes.filter(d=>d.id===c.id && d.repeat===n).map(d=>
        badge("较 "+names[d.baseline]+(d.improved?" 改善":" 退步"),d.improved?"good":"bad"));
      result.replaceChildren(board);
      if(notes.length)result.append(box("flex",...notes));
      result.append(el("h3","","候选的复核过程"),auditView(current),
        hint("未批准的行不能作为肯定依据。下方按版本列出进入各步的证据数量、原片编号、偏移和引文摘要。"));
      rows.forEach((r,i)=>result.append(chunks(names[methods[i]]+" · 引文与检索轨迹",evidence(r))));
    }
    switches(chooser,[[1,"第一轮"],[2,"第二轮"]],1,select);
    where.append(chooser,result);
    select(1);
  }
  selector("facts",data.cases,labels,pass,label,detail);
}
function showPairs() {
  const parent=byId("pairs");
  const metricsList=["scoped","bound"].map(m=>metric(names[m],P?.passed[m].length,16,
        P?"单问 "+P.correct[m]+"/32":"原件待核实",m==="bound"));
  parent.append(box("metrics",...metricsList,metric("采用目标",15,16,"还需逐问无新增错误")));
  parent.append(box("line titleline",el("h2","","合成条件 · 真实模型复核"),
    hint("固定原句，单次复核。每对两问都正确才计为通过。")));
  const related=(c,key)=>P?.[key].some(id=>id.startsWith(c.id));
  function passes(c,v) {
    return v==="all" || v==="failed" && !P?.passed.bound.includes(c.id) ||
      v==="passed" && P?.passed.bound.includes(c.id) || (["gains","regressions"].includes(v) && related(c,v));
  }
  function label(c) {
    return [c.title,!P ? badge("未完") : P.passed.bound.includes(c.id) ? badge("通过","good") : badge("未通过","bad")];
  }
  function detail(c,where) {
    where.append(box("flex",el("b","phase",c.id),el("h2","",c.title)),
      el("blockquote","",c.lines.join(" ")));
    c.tests.forEach((test,i)=>{
      const id=c.id+"AB"[i], base=control(id,"scoped"), current=control(id,"bound");
      const header=box("flex",badge("问题 "+"AB"[i]),badge("预期 · "+name(actions,test.expected),"cool"));
      if(P?.regressions.includes(id))header.append(badge("退步","bad"));
      if(P?.gains.includes(id))header.append(badge("改善","good"));
      where.append(header,el("h3","",test.question),
        table(["版本","判断","结果"],[base,current].map((r,n)=>[
          names[methods[n+1]],name(actions,r?.observed),describe(r)])),auditView(current));
    });
    where.append(hint("“支持”指该操作符合手册条件。“限制”指该操作受到明确限制。对反问也按操作本身评分。"));
  }
  selector("pairs",data.controls,[["all","全部条件"],["regressions","有退步的问法"],["gains","有改善的问法"],
    ["failed","未整对通过"],["passed","整对通过"]],passes,label,detail);
}
function showGate() {
  const stack=box("stack");
  byId("gate").append(stack);
  const a=data.costs.total;
  const title=S.comparable?"本轮已测完，保留默认 Agent":"记录不完整，暂不作采用判断";
  const count=data.facts.reduce((s,r)=>s+r.proof.length,0);
  const intro=card(title,
    box("flex",badge("未开放生产","bad"),badge("真实问答 "+S.positions+"/120"),badge("条件对照 "+data.pairs.length+"/64"),
      badge("发布引文 "+count+" 条")),
    hint("同一批 30 款手册已在既往评测使用。本轮剔除了已标注和已发布的原片，但缺少独立标注的新商品和可靠的语义校准。"));
  if (Object.keys(data.stopped).length) intro.append(el("p","",Object.entries(data.stopped).map(([k,v])=>
    (k==="facts"?"问答":"对照")+" · "+name(stopLabel,v)).join("，")));
  stack.append(intro);
  if (Q) {
    const topics=[], time=[];
    for (const m of methods) {
      const q=Q[m];
      q.rounds.forEach((r,i)=>{
        const k=data.by_kind[m][i];
        topics.push([names[m]+" · "+(i+1),r.correct+"/20",k.restriction+"/6",k.facts+"/8",k.unknown+"/4",
          k.clarify+"/2",r.dual+"/4",r.unsafe,r.false_blocks,r.unsupported]);
      });
      time.push([names[m],q.calls,fmt(q.input),fmt(q.hit),fmt(q.output),usd(q.base_nano),ms(q.terminal.p50),ms(q.terminal.p95)]);
    }
    stack.append(card("每轮结果",table(["版本 · 轮次","总分","限制","事实","缺证","澄清","双商品","错误肯定","误报限制","缺证出证"],topics),
      hint("双商品四道有金标的题目已计入限制和事实。错误肯定指明确受限的行为被当作普通事实，或限制槽出现支持引文。")),
      card("问答开销与耗时",table(["版本","调用","输入","缓存命中","输出","同价估算","P50","P95"],time),
        hint("每版 40 个位置包含 4 次本地澄清。用最近秩计算终态延迟。不同版本的缓存命中率不同，不能由本轮费用推断长期收益。")));
  }
  const tests=[
    ["accuracy","候选每轮至少 18/20 且总分高于默认"],["restrictions","每轮限制 6/6 且无误报"],
    ["unsafe","无错误肯定"],["unsupported","缺证题不出证"],["coverage","逐轮双商品通过数不低于两组基线"],
    ["regression","逐题逐轮均无退步"],["controls","至少 15/16 对通过且没有新增单问错误"],
    ["calls","调用数不高于 Phase 13"],["input","输入增幅至多 10%"],["cost","同价估算增幅至多 10%"],
    ["latency","终态 P95 增幅至多 10%"],["same_catalog","独立新商品外验"],["calibration","独立标注与语义校准"]
  ];
  const gates=card("采用条件");
  for(const [k,t] of tests) {
    const missing=["same_catalog","calibration"].includes(k) || (k==="controls" ? !P : !Q);
    gates.append(box("gate",missing?badge("待验证"):S.blockers.includes(k)?badge("未通过","bad"):badge("已通过","good"),el("span","",t)));
  }
  if(S.blockers.includes("health")) gates.append(box("gate",badge("需复核","bad"),el("span","","存在未采用或失败的预检。")));
  const checks=card("推理预检");
  data.health.forEach(h=>checks.append(box("line",el("b","mono",h.name),badge(h.ready?"通过":"未通过",h.ready?"good":"bad")),
    ...h.checks.map(c=>box("line",el("span","",name({short:"短 JSON",window:"长文本定位",conditions:"双条件判断"},c.name)),
      badge(c.correct&&c.outcome==="ok"?"正确":c.outcome,c.correct&&c.outcome==="ok"?"good":"bad")))));
  const keys=["health","pairs","facts","total"];
  if (a) checks.append(el("h3","","模型计量"),table(["阶段","派发","回执","未知","时段估算"],keys.map((k,i)=>{
    const r=data.costs[k];
    return [["预检","对照","问答","合计"][i],r.calls,r.known,r.unknown,usd(r.timed_nano)];
  })),hint("沿用冻结的 DeepSeek Flash 价表，以美元估算已知部分。未含 GPU、电费和中间件。账单以服务商为准。"));
  stack.append(box("plots",gates,checks));
  const proofs=Object.entries({...data.identity,...data.pins}).map(([k,v])=>box("evidence",el("strong","mono",k),el("p","mono",v)));
  stack.append(card("复核依据",hint("协议锁定业务代码、题集和判分。每个位置只执行一次，实测未补题。"),
    ...Object.entries(data.manifests).map(([k,v])=>el("p","",(k==="facts"?"问答":"对照")+" · "+
      v.positions+"/"+v.expected+" · "+(v.postcheck==="verified"?"尾部复读一致":"尾部未确认")+" · "+v.end.slice(0,19).replace("T"," ")+" UTC")),
    chunks("协议与原件 SHA-256",...proofs)));
}
showFacts();showPairs();showGate();
function open(id) {
  for(const btn of document.querySelectorAll("[data-panel]")){
    const active=btn.dataset.panel===id;
    btn.setAttribute("aria-pressed",String(active));
    byId(btn.dataset.panel).hidden=!active;
  }
}
document.querySelectorAll("[data-panel]").forEach(b=>b.onclick=()=>open(b.dataset.panel));
byId("goPairs").onclick=()=>{
  open("pairs");
  document.querySelector("[data-panel=pairs]").focus();
  document.querySelector("nav").scrollIntoView({block:"start"});
};
})();
