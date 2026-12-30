(() => {
"use strict";
const $ = id => document.getElementById(id);
const d = JSON.parse($("data").textContent);
const methods = ["scoped","bound","clause"];
const names = {scoped:"Phase 13",bound:"Phase 14",clause:"Phase 15"};
const effects = {allow:"允许",block:"限制",fact:"事实",outside:"不适用",unclear:"不确定"};
const verdict = {supports:"支持",refutes:"限制",rejected:"证据不足",conflict:"冲突",unknown:"未采纳",invalid:"技术失败",missing:"未派发"};
const labels = {correct:"正确",false_allow:"错误肯定",false_reject:"误拒",false_block:"误拦",false_conflict:"误判冲突",technical:"技术失败",missing:"未派发"};
const ruleNames = {semantic:"按语义复核",scope:"适用范围不明",subset:"部分型号",condition:"条件不同",topic:"主题不同",
  prohibition:"明确禁止",permission:"明确许可",required:"必要条件",prerequisite:"依赖前提",waived:"免除条件",exists:"存在性",
  within:"满足边界",beyond:"超出边界",unbound:"无法绑定数值",unsafe:"风险提示",ambiguous:"意图不明",blocked_step:"缺少必要步骤",
  source_fact:"原句事实",tentative:"限定语气",opposed:"方向相反",exclusive:"互斥状态"};
const intents = {action:"操作",fact:"事实",ambiguous:"意图不明"};
const comments = {
  K01A:"1.25 分钟等于 75 秒，正好在上限内。候选规则已算对，模型却判为限制，最终没有采纳原句。",
  K04A:"0.25 A 与 250 mA 是同一档。9 秒超过 8 秒，模型识别了限制，但候选未识别出明确意图。",
  K08A:"原句直接覆盖每款型号。模型标为事实，候选将问题视为操作，未接受这条依据。",
  K12B:"问的是短按。模型标为事实，候选要求明确许可，未接受短按分支。",
  K20B:"原句只规定必须安装客户端，未给出安装盘符。模型和候选都接受了主题相关的句子，缺少对所问属性的检查。"
};
const rows = new Map(d.rows.map(r=>[r.method+r.id,r]));
const pairs = d.cases;
const categories = [...new Set(pairs.map(c=>c.group))];
const latest = d.methods.clause;
const fmt = n => n.toLocaleString("zh-CN");
const dollars = n => n===null?"未知":"$"+n.toFixed(9);
const ms = n => n===null?"—":Math.round(n)+" ms";
const ratio = (a,b) => b?(a*100/b).toFixed(1)+"%":"—";
const joint = (a,b) => a+" / "+b;
const el = (tag,txt,css) => {
  const node=document.createElement(tag);
  if (txt!==undefined) node.textContent=txt;
  if (css) node.className=css;
  return node;
};
const add = (parent,tag,txt,css) => parent.appendChild(el(tag,txt,css));
const button = (txt,css,fn) => {
  const b=el("button",txt,css);
  b.type="button";
  b.addEventListener("click",fn);
  return b;
};
const chip = (txt,css="") => el("span",txt,"chip "+css);
const pressed = (node,active) => node.setAttribute("aria-pressed",String(active));
const tone = kind => kind==="correct"?"good":kind==="false_allow"?"risk":kind==="missing"?"":"bad";
const testId = (c,i) => c.id+"AB"[i];
const get = (c,i,m) => rows.get(m+testId(c,i));
function result(c,i,m){
  const r=get(c,i,m);
  if (!r) return "missing";
  if (r.issue) return "technical";
  if (r.ok) return "correct";
  return {supports:"false_allow",refutes:"false_block",rejected:"false_reject",conflict:"false_conflict"}[r.observed];
}
function stat(container,title,n,unit,hint){
  const box=add(container,"div",undefined,"stat");
  add(box,"p",title);
  add(box,"b",n);
  if (unit) add(box,"span",unit);
  add(box,"small",hint);
}
function table(where,headers,body){
  const t=add(where,"table"),head=t.createTHead().insertRow();
  headers.forEach(h=>add(head,"th",h).scope="col");
  const area=t.createTBody();
  body.forEach(data=>{
    const row=area.insertRow();
    data.forEach(v=>{
      const td=row.insertCell();
      if(v instanceof Node) td.append(v); else td.textContent=v;
    });
  });
}
let active=pairs[0],side=0,subset=[];
function show(page){
  for(const id of ["overview","inspect","ledger"]) $(id).hidden=id!==page;
  for(const btn of document.querySelectorAll("[data-page]")) pressed(btn,btn.dataset.page===page);
  if(page==="inspect") refresh(false);
  window.scrollTo(0,0);
}
for (const b of document.querySelectorAll("[data-page]")) b.addEventListener("click",()=>show(b.dataset.page));
function openInspect({method="clause",group="",type="",pair=null,index=null}={}){
  $("variant").value=method;
  $("group").value=group;
  $("failure").value=type;
  active=pair||pairs.find(c=>(!group||c.group===group) && matching(c).length)||pairs[0];
  side=index===null?(matching(active)[0]??0):index;
  show("inspect");
  $("side"+"AB"[side]).focus({preventScroll:true});
}
function overview(){
  const s=$("summary");
  stat(s,"候选答对",latest.correct,"/ 48",d.scoreable?"准确率 "+ratio(latest.correct,48):"有效 "+latest.valid+" 问");
  stat(s,"整对通过",latest.pairs,"/ 24","两种问法均正确");
  stat(s,"误拒",latest.failures.false_reject,"问","Phase 14 有 "+d.methods.bound.failures.false_reject+" 问");
  stat(s,"错误肯定",latest.failures.false_allow,"问","含未知误判为支持");
  const card=$("callout"),summary=add(card,"div");
  const risks=pairs.flatMap(c=>[0,1].map(i=>({pair:c,index:i,type:result(c,i,"clause")}))).filter(r=>r.type!=="correct");
  const focus=risks.find(r=>r.type==="false_allow")||risks[0];
  const title=d.scoreable?(d.qualified?"本次复核门槛通过，仍需验证真实问答":"候选未达到采用门槛"):"本次记录不完整，暂不判定";
  add(summary,"h3",title);
  add(summary,"p",!d.scoreable?"技术异常与未派发位置已单列，保留首次记录。":focus?
    (comments[testId(focus.pair,focus.index)]||"请查看逐题复核与用量差异。"):"结果仅适用于固定原句下的复核。");
  if (focus && d.scoreable) card.append(button("查看 "+testId(focus.pair,focus.index)+"  →","action",()=>openInspect(focus)));
  else card.append(button("查看验收明细  →","action",()=>show("ledger")));
  for(const [id,label] of Object.entries(labels)){
    if (id!=="correct" && methods.every(m=>!d.methods[m].failures[id])) continue;
    const s=add($("legend"),"span");
    add(s,"i",undefined,"dot "+id);
    s.append(label);
  }
  const axis=add($("matrix"),"div",undefined,"track axis");
  add(axis,"span","题号","muted");
  for (const c of pairs) add(axis,"span",c.id.slice(1),"tick");
  add(axis,"span","答对","num");
  for (const m of methods){
    const line=add($("matrix"),"div",undefined,"track");
    add(line,"strong",names[m],m==="clause"?"emph":"");
    for (const c of pairs){
      const kinds=[result(c,0,m),result(c,1,m)];
      const index=kinds[0]==="correct"&&kinds[1]!=="correct"?1:0;
      const b=button(undefined,"cell",()=>openInspect({method:m,pair:c,index}));
      b.title=names[m]+" · "+c.id+" "+c.title+"　A "+labels[kinds[0]]+"，B "+labels[kinds[1]];
      b.setAttribute("aria-label",b.title);
      for (const kind of kinds) add(b,"i",undefined,kind);
      line.append(b);
    }
    add(line,"span",joint(d.methods[m].correct,48),"num");
  }
  table($("groups"),["类别",...methods.map(m=>names[m])],categories.map(group=>[
    button(group,"link",()=>openInspect({group})),...methods.map(m=>el("span",joint(d.methods[m].groups[group].correct,8),m==="clause"?"emph":""))
  ]));
  for(const r of risks.slice(0,5)){
    const b=button(undefined,"issue",()=>openInspect(r));
    add(b,"strong",testId(r.pair,r.index)+"　"+r.pair.title);
    b.append(chip(labels[r.type],tone(r.type)));
    $("issues").append(b);
  }
  if(!risks.length) add($("issues"),"p","本批未发现错误。");
  $("allErrors").textContent="查看全部 "+risks.length+" 问";
  $("allErrors").addEventListener("click",()=>openInspect({type:"errors"}));
}
function matching(c){
  const mode=$("variant").value, filter=$("failure").value;
  return [0,1].filter(i=>{
    const r=result(c,i,mode);
    return !filter||(filter==="errors"?r!=="correct":r===filter);
  });
}
function refresh(reset){
  const group=$("group").value;
  subset=pairs.filter(c=>(!group||group===c.group)&&matching(c).length);
  $("count").textContent=subset.length+" 对 · "+subset.reduce((n,c)=>n+matching(c).length,0)+" 问匹配";
  $("workspace").hidden=!subset.length;
  $("empty").hidden=!!subset.length;
  if(!subset.length) return;
  if(reset||!subset.includes(active)){
    active=subset[0];
    side=matching(active)[0];
  }
  const list=$("pairList");
  list.replaceChildren();
  for (const c of subset){
    const btn=button(undefined,"choice",()=>select(c,matching(c)[0]));
    const div=add(btn,"div");
    add(div,"strong",c.id+" "+c.title);
    const hit=matching(c);
    add(div,"small",c.group+" · "+hit.map(i=>"AB"[i]).join(" / "));
    const kinds=hit.map(i=>result(c,i,$("variant").value));
    const key=kinds.find(k=>k!=="correct")||"correct";
    btn.append(chip(key==="correct"&&hit.length===2?"全对":labels[key],tone(key)));
    list.append(btn);
  }
  select(active,side);
}
function select(pair,i){
  active=pair;
  side=i;
  const pos=subset.indexOf(active);
  const list=$("pairList");
  [...list.children].forEach((node,j)=>pressed(node,j===pos));
  const btn=list.children[pos];
  const rect=list.getBoundingClientRect(),target=btn.getBoundingClientRect();
  if(target.top<rect.top||target.bottom>rect.bottom) list.scrollTop+=target.top-rect.top-4;
  if(target.left<rect.left||target.right>rect.right) list.scrollLeft+=target.left-rect.left-4;
  $("prev").disabled=pos===0;
  $("next").disabled=pos===subset.length-1;
  $("index").textContent="第 "+(pos+1)+" 对，共 "+subset.length+" 对";
  $("kind").textContent=active.id+"  /  "+active.group;
  $("topic").textContent=active.title;
  $("clips").replaceChildren();
  active.lines.forEach((s,k)=>{
    const row=add($("clips"),"blockquote");
    add(row,"span","#"+(k+11),"code");
    row.append(s);
  });
  pressed($("sideA"),!i);
  pressed($("sideB"),!!i);
  const t=pair.tests[i];
  $("question").textContent=t.question;
  $("expected").replaceChildren(chip("预期 · "+verdict[t.expected]));
  if (!matching(active).includes(i)) $("expected").append(chip("同对另一问，未命中筛选","bad"));
  $("compare").replaceChildren();
  for(const m of methods){
    const r=get(pair,i,m),key=result(pair,i,m);
    const panel=add($("compare"),"section",undefined,"method"+(m===$("variant").value?" focus":""));
    const h=add(panel,"div",undefined,"line");
    add(h,"h3",names[m]);
    if (r) add(h,"small",ms(r.ms));
    const ans=add(panel,"div",undefined,"answer");
    add(ans,"b",verdict[r?r.observed:"missing"]);
    ans.append(chip(labels[key],tone(key)));
    if(!r) continue;
    if(r.issue){add(panel,"p","技术状态 · "+r.issue);continue;}
    r.votes.forEach((v,j)=>{
      const a=r.audit[j];
      const line=add(panel,"div",undefined,"audit");
      add(line,"strong","#"+(11+j)+"　模型 · "+effects[v]);
      if(a){
        add(line,"p","规则 · "+(ruleNames[a.rule]||a.rule));
        if(a.intent) add(line,"p","意图 · "+(intents[a.intent]||a.intent));
        add(line,"p","采纳 · "+verdict[a.final]);
      } else add(line,"p","语义复核，无逐句规则记录");
    });
  }
  const note=comments[testId(pair,i)];
  $("diagnosis").textContent=d.scoreable&&note?"候选复盘　"+note:
    "对照口径　支持表示原句直接支持所问事实或操作。限制表示明确有反证。否定问句按实际动作判断，证据不足不能推断为禁止。";
}
function costs(){
  const cost=d.cost, meta=d.meta;
  stat($("bill"),"推理调用",cost.calls,"次","含 "+d.preflight.calls+" 次预检");
  stat($("bill"),"有效回执",cost.known,"/ "+cost.calls,"费用未知 "+cost.unknown+" 次");
  stat($("bill"),"按时段估算 · 美元",dollars(cost.total_usd),"","依据回执计算，非账单扣款");
  $("judgment").append(chip(!d.scoreable?"无法判定":d.qualified?"通过":"未通过",d.qualified?"good":"bad"));
  const base=d.methods.bound, prev=d.methods.scoped;
  const checks=[
    ["correct","单问答对","≥ "+Math.max(44,base.correct,prev.correct),joint(latest.correct,48)],
    ["pairs","整对通过","≥ "+Math.max(20,base.pairs,prev.pairs),joint(latest.pairs,24)],
    ["false_allow","错误肯定","0",latest.failures.false_allow],
    ["blocked_permits","限制判为允许","0",latest.blocked_permits],
    ["split_conflict","冲突单边采纳","0",latest.split_conflict],
    ["false_block","误拦","≤ "+Math.min(base.failures.false_block,prev.failures.false_block),latest.failures.false_block],
    ["false_reject","误拒","≤ "+Math.min(base.failures.false_reject,prev.failures.false_reject),latest.failures.false_reject],
    ["input","相对输入量","≤ 125%",ratio(latest.cost.input,base.cost.input)],
    ["base_nano","相对同价费用","≤ 125%",ratio(latest.cost.base_nano,base.cost.base_nano)]
  ];
  table($("checks"),["检查项","门槛","本期","结论"],checks.map(([id,label,target,value])=>{
    const flag=d.gates?d.gates[id]:null;
    return [label,target,d.scoreable?value:"—",chip(flag===null?"待验证":flag?"通过":"未通过",flag===null?"":flag?"good":"bad")];
  }));
  table($("charges"),["版本","输入","缓存命中","输出","同价美元"],methods.map(m=>{
    const c=d.methods[m].cost;
    return [names[m],fmt(c.input),ratio(c.hit,c.input),fmt(c.output),c.unknown?"未知":dollars(c.base_nano/1e9)];
  }));
  table($("times"),["版本","回执","P50","P95"],methods.map(m=>{
    const t=d.methods[m];
    return [names[m],joint(t.cost.known,t.cost.calls),ms(t.latency.p50),ms(t.latency.p95)];
  }));
  $("costNote").textContent="相对值以 Phase 14 为基准。输入和输出以 token 计，延迟取请求耗时的最近秩。缓存命中、未命中和输出每百万 token 同价各 0.003、0.15 和 0.60 美元。按时段估算包含预检，预检费用 "+dollars(d.preflight.total_usd)+"。";
  $("dispatch").append(chip(meta&&meta.complete?"批次已完成":"保护停派",meta&&meta.complete?"good":"bad"));
  if(meta){
    add($("health"),"p","已记录 "+meta.positions+" / "+meta.expected+" 个位置，实际派发 "+meta.sent+" 次。"+(meta.stop?"停派原因 "+meta.stop:""));
    add($("health"),"small",meta.start.slice(0,19).replace("T"," ")+" 至 "+meta.end.slice(0,19).replace("T"," ")+" UTC");
  }
  d.health.forEach((h,i)=>add($("health"),"p","预检 "+(i+1)+"　"+(h.ready?"通过":"未通过")+"　"+h.checks.map(c=>({short:"短问",window:"长文本",conditions:"条件判断"}[c.name])+" "+(c.correct&&c.outcome==="ok"?"✓":c.outcome==="ok"?"回答异常":c.outcome)).join("　")));
  for(const [name,digest] of Object.entries({...d.identity,...d.pins})){
    const box=add($("seals"),"div",undefined,"hash");
    add(box,"b",name);
    box.append(digest);
  }
}
function options(id,values){
  for(const [name,label] of Object.entries(values)) add($(id),"option",label).value=name;
  $(id).addEventListener("change",()=>refresh(true));
}
options("variant",names);
$("variant").value="clause";
options("group",{"":"全部类别",...Object.fromEntries(categories.map(n=>[n,n]))});
options("failure",{"":"所有结果",errors:"全部非正确",...labels});
for (const id of ["resetEmpty","clear"]) $(id).addEventListener("click",()=>openInspect());
for(const [i,id] of ["sideA","sideB"].entries()) $(id).addEventListener("click",()=>select(active,i));
for(const [id,offset] of [["prev",-1],["next",1]]) $(id).addEventListener("click",()=>{
  const c=subset[subset.indexOf(active)+offset];
  if (c) select(c,matching(c)[0]);
});
overview();
costs();
})();
