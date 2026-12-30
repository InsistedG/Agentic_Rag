(() => {
"use strict";
const el = id => document.getElementById(id);
const data = JSON.parse(el("data").textContent);
const names = {agent:"默认问答", scoped:"Phase 13 · 语义核验", clause:"Phase 15 · 条件复核", field:"Phase 16 · 属性复核"};
const labels = {restriction:"限制",unknown:"缺证",clarify:"澄清",facts:"事实",supports:"支持",refutes:"反驳",conflict:"冲突",rejected:"拒答",
  no_progress:"没有新证据",verification_rejected:"核验未通过",round_limit:"达到轮数",blocked:"阻断",failed:"执行失败",
  allow:"允许",block:"限制",fact:"陈述事实",outside:"不相关",unclear:"不明确",unchanged:"沿用",missing:"缺少对应属性",open:"开放属性",same_button:"按键分支吻合",
  unbound:"未绑定条件",condition:"附加条件",tentative:"保留措辞",ambiguous:"意图不确定",semantic:"语义核验",source_fact:"原文陈述",scope:"适用范围",
  prerequisite:"必要前提",permission:"许可",prohibition:"禁止",within:"范围内",exceeded:"超出边界",unsupported:"无支持",
  service_unavailable:"服务不可用",service_rejected:"响应未通过",service_timeout:"服务超时",service_other:"其他异常",measurement:"计量异常"};
const say = name => labels[name] || name;
const money = c => c.total_usd == null ? "未完整计量" : "$"+c.total_usd.toFixed(8);
const ms = n => n == null ? "未计时" : (n/1000).toFixed(2)+" 秒";
const statuses = {pass:"通过",miss:"未通过",fault:"技术故障",pending:"未执行"};
const phases = {ranked:"排序",owned:"归属",visible:"可见",selected:"选中",approved:"批准",published:"发布"};
function add(parent,kind,text,cls){
  const node = document.createElement(kind);
  if(text!=null) node.textContent = text;
  if(cls)node.className = cls;
  parent.append(node);
  return node;
}
function detail(node, name){
  const d = add(node,"details");
  add(d,"summary",name);
  return d;
}
function table(node, headers, rows){
  const t = add(add(node,"div",null,"table"),"table");
  const head = add(add(t,"thead"),"tr");
  for(const h of headers) add(head,"th",h).scope="col";
  const body = add(t,"tbody");
  for(const cells of rows){
    const tr = add(body,"tr");
    cells.forEach((value,i)=>add(tr,i===0?"th":"td",value));
  }
}
function refill(id, items){
  const node=el(id);
  node.replaceChildren();
  for(const [key,text] of items) add(node,"option",text).value=key;
}
const pairs=data.controls.flatMap(c=>c.tests.map((t,i)=>({...c,...t,id:c.id+"AB"[i],other:c.id+"BA"[i]})));
let business=true, active="", rows=[];
function methods(){return business?["agent","scoped","field"]:["scoped","clause","field"];}
function entry(q,m){
  const r=business?data.facts.find(f=>f.id===q.id && f.method===m && f.repeat===+el("round").value):
    data.pairs.find(f=>f.id===q.id && f.method===(m==="scoped"?m:"shared"));
  if(!r) return {status:"pending"};
  const value=business?r.action:r.observed[m];
  const correct=business?r.ok:value===q.expected;
  return {r,value,status:r.technical?"fault":correct?"pass":"miss"};
}
function describe(q){
  const states=methods().map(m=>entry(q,m).status);
  const last=states[2], baseline=states.slice(0,2);
  if(states.includes("fault")&&states.includes("pending"))return ["fault","技术故障 · 未执行"];
  if(states.includes("fault"))return ["fault","技术故障"];
  if(states.includes("pending"))return ["pending","未执行"];
  if(last==="miss" && baseline.includes("pass"))return ["loss","候选退步"];
  if(last==="pass" && baseline.includes("miss"))return ["gain","候选改善"];
  return last==="pass"?["pass","全部通过"]:["miss","均未通过"];
}
function badge(node,status,label){
  const color={loss:"miss",gain:"pass"}[status] || status;
  add(node,"span",label || statuses[status],"pill "+color);
}
function overview(){
  const group=business?data.cases:pairs;
  const round=+el("round").value;
  const total=Object.values(data.diagnostics).flat();
  const sum=key=>total.reduce((n,x)=>n+x[key],0);
  const stats=data.summary.controls?.arms;
  el("notice").textContent=business?
    "保留默认问答。120 个计划位置中，"+sum("fault")+" 个技术故障，"+sum("pending")+" 个未执行。"+
      (data.summary.quality?"按预设条件核对结果。":"仅作逐问诊断，无法判定完整效果。"):
    "固定证据，只测复核。Phase 15 和 16 共享同一份模型判断，按两套规则分别处理。不会重复计费。";
  el("scope").textContent=business?
    "同目录新题 · 20 道题 × 3 版 × 2 轮。每个版本独立完成检索和核验。以下为第 "+round+" 轮，分母包含故障和未执行。":
    "24 对新编合成题，合计 48 问。对内原句相同，改变问题条件。每问分别调用两种提示，与真实问答分开统计。";
  const container=el("scores");
  container.replaceChildren();
  for(const m of methods()){
    const card=add(container,"div",null,"card"), top=add(card,"div",null,"between");
    add(top,"h3",names[m]);
    const all=group.map(q=>entry(q,m).status);
    const count=k=>all.filter(v=>v===k).length;
    add(top,"strong",count("pass")+" / "+group.length,"number");
    const meter=add(card,"div",null,"meter");
    meter.setAttribute("aria-hidden","true");
    for(const key of all) add(meter,"i",null,key);
    const text=business || !stats?
      "未通过 "+count("miss")+"　故障 "+count("fault")+"　未执行 "+count("pending"):
      "整对通过 "+stats[m].pairs+"/24　误拒 "+(stats[m].counts.false_reject||0)+"　误肯定 "+(stats[m].counts.false_allow||0);
    add(card,"p",text,"meta");
  }
}
function showFact(container,q,m,r){
  const meta=[r.cost.calls+" 次模型调用",ms(r.ms),money(r.cost)];
  if(r.rounds!=null) meta.push("补查 "+r.rounds+" 轮");
  add(container,"p",meta.join("　·　"),"meta");
  if(r.technical) add(container,"p","执行中断 · "+say(r.failure||"failed")+"。不判为缺证。");
  if(r.action==="clarify")add(container,"p","停在澄清步骤，无发布引用。");
  for(const t of r.trace){
    const slot=add(container,"div",null,"slot");
    add(slot,"strong",(q.items[t.slot-1]||"")+" · 第 "+(t.iteration+1)+" 次");
    const path=[];
    for(const [key,label] of Object.entries(phases)){
      const step=t[key];
      path.push(label+" "+(step?step[0]+(q.gold.length && step[1]?"✓":""):"—"));
    }
    add(slot,"div",path.join("　"));
  }
  if(r.absent?.length) add(container,"p","缺证商品 · "+r.absent.map(i=>q.items[i]).join("、"),"meta");
  for(const p of r.proof){
    const expected=q.directions[p.slot];
    const status=p.target?(p.polarity===expected?"命中且方向一致":"方向相反"):"未命中预标片语";
    add(container,"p","商品 "+(p.slot+1)+" · "+say(p.polarity)+" · "+status+"　"+p.cid+" ["+p.start+", "+p.end+")","meta");
  }
  if(!r.links.length)return;
  const box=detail(container,"候选与核验记录（"+r.links.length+"）");
  for(const c of r.links){
    const a=r.audit.find(x=>x.id===c.id);
    add(box,"p","商品 "+Math.floor(c.id/10)+" · 原片 "+c.cid+" ["+c.start+", "+c.end+") · "+(c.accepted?"已批准":"未批准"),"meta");
    if(a)add(box,"div","模型票 "+say(a.model)+"　规则 "+say(a.rule)+" / "+say(a.check)+"　最终 "+(a.final==="unknown"?"未确定":say(a.final)));
    add(box,"code","SHA-256 "+c.digest);
  }
}
function showPair(node,q,m,r){
  if(r.technical){add(node,"p","未取得有效复核。");return;}
  const votes=r.votes.map((v,i)=>(i+1)+" · "+say(v)).join("　");
  add(node,"p","模型判断　"+votes);
  if(m!=="field")add(node,"p",(m==="clause"?"两版共用一次请求":"本版独立请求")+"　"+ms(r.ms)+"　"+money(r.cost),"meta");
  else add(node,"p","直接复用 Phase 15 的模型票，无新增调用或独立模型用时。","meta");
  for(const a of r.audit[m]){
    const condition=a.check?["属性核验 "+say(a.check)]:[];
    add(node,"div",["原句 "+(a.id%10),say(a.rule),...condition,"最终 "+(a.final==="unknown"?"未确定":say(a.final))].join("　·　"),"slot");
  }
}
function drawCase(q){
  const node=el("case");
  node.replaceChildren();
  if(!q){
    const n=add(node,"div","这个组合没有记录。可更换筛选项或查看全部问题。","empty");
    add(n,"button","查看全部问题").onclick=reset;
    return;
  }
  const head=add(node,"div",null,"between");
  add(head,"span",q.id+"　/　"+(business?say(q.expected):q.group+" · "+q.title),"id");
  if(!business){
    const swap=add(head,"button","看同组另一问","pair");
    swap.onclick=()=>{el("filter").value="all";refresh(q.other);};
  }
  add(node,"h2",q.question);
  if(business){
    add(node,"p",q.items.join("　/　")||"尚未指定商品","meta");
    const source=add(node,"div",null,"source");
    add(source,"p","预标参考　"+q.reference);
    q.phrases.forEach((p,i)=>add(source,"p","商品 "+(i+1)+" · "+say(q.directions[i])+" · “"+p+"”　"+q.gold[i],"meta"));
    if(q.gold.length)add(node,"p","✓ 表示命中预标原片或片语，仍须核对方向。括号为原片字符偏移，末位不计入。","key");
  }else{
    const source=add(node,"div",null,"source");
    q.lines.forEach((s,i)=>add(source,"p","原句 "+(i+1)+"　"+s));
    add(node,"p","预标结果　"+say(q.expected)+"　·　"+(q.expected==="rejected"?"仅凭原句无法回答":"依照所问命题判断"),"key");
  }
  for(const m of methods()){
    const {r,status,value}=entry(q,m);
    const row=add(node,"section",null,"row"), head=add(row,"div",null,"between");
    add(head,"h3",names[m]+(value?"　"+say(value):""));
    badge(head,status);
    if(!r){add(row,"p","该位置未派发，不计为业务误答。","meta");continue;}
    if(business)showFact(row,q,m,r);else showPair(row,q,m,r);
  }
}
function select(q){
  active=q?.id;
  const box=el("list");
  for(const b of box.children){
    const chosen=b.dataset.id===active;
    b.setAttribute("aria-current",chosen?"true":"false");
    if(chosen){
      const delta=b.getBoundingClientRect().top-box.getBoundingClientRect().top;
      if(delta<0 || delta+b.offsetHeight>box.clientHeight)box.scrollTop+=delta-4;
    }
  }
  drawCase(q);
}
function refresh(prefer=active){
  overview();
  const filter=el("filter").value, group=el("group").value;
  const all=business?data.cases:pairs;
  rows=all.filter(q=>{
    if(group!=="all" && (business?q.expected:q.group)!==group)return false;
    if(filter==="fault"||filter==="pending")return methods().some(m=>entry(q,m).status===filter);
    return filter==="all"||describe(q)[0]===filter;
  });
  el("count").textContent=rows.length+" / "+all.length+" 问";
  const node=el("list");
  node.replaceChildren();
  for(const q of rows){
    const button=add(node,"button");
    const head=add(button,"span",null,"between");
    button.dataset.id=q.id;
    add(head,"span",q.id,"id");
    badge(head,...describe(q));
    add(button,"span",q.question);
    button.onclick=()=>select(q);
  }
  if(!rows.length)add(node,"p","暂无匹配问题","empty");
  select(rows.find(q=>q.id===prefer)||rows[0]);
}
function reset(){
  el("filter").value="all";el("group").value="all";refresh("");
}
function switchMode(facts){
  business=facts;
  el("facts").setAttribute("aria-pressed",String(facts));
  el("pairs").setAttribute("aria-pressed",String(!facts));
  el("turn").hidden=!business;
  refill("filter",[["all","全部结果"],["loss","候选退步"],["gain","候选改善"],["miss","均未通过"],["pass","全部通过"],["fault","技术故障"],["pending","未执行"]]);
  const groups=new Set((business?data.cases:pairs).map(q=>business?q.expected:q.group));
  refill("group",[["all","全部类型"],...Array.from(groups,key=>[key,say(key)])]);
  refresh("");
}
function review(){
  const totals=el("totals");
  const type={health:"预检",pairs:"合成原句",facts:"真实问答",total:"合计"};
  table(totals,["阶段","调用","有效回执","费用未知","输入","缓存命中","输出","估算美元"],
    Object.entries(data.costs).map(([k,c])=>[type[k],c.calls,c.known,c.unknown,c.input,c.hit,c.output,money(c)]));
  add(totals,"p","两批预检合计 "+data.health.length+" 组，含恢复检查。缓存和时段按协议估算，最终金额以服务账单为准。模型有回执仍可能发生下游技术故障。","meta");
  table(totals,["版本与轮次","通过","业务未通过","技术故障","未执行"],
    Object.entries(data.diagnostics).flatMap(([m,rounds])=>rounds.map((x,i)=>[names[m]+" · "+(i+1),x.passed,x.miss,x.fault,x.pending])));
  add(totals,"p","两轮使用相同题目。候选改善或退步按相对任一对照的逐问通过状态计算。只要有一版故障或未执行，就单独标记该问题。同一问可命中两种筛选，统计按位置分别计数。","meta");
  const issues=data.facts.filter(f=>f.technical);
  for(const f of issues)add(totals,"p",f.id+" · 第 "+f.repeat+" 轮 · "+names[f.method]+" · "+say(f.failure||"failed")+" · "+ms(f.ms),"meta");
  if(data.stopped.facts==="recovery_limit")add(totals,"p","两次冷却与复检后仍连续失败，已按上限停止。未重新派发已尝试位置。","note");
  const gates=el("gates");
  const criteria={correct:"单问至少 44/48，不低于两组对照",pairs:"整对至少 20/24，不低于两组对照",no_error:"无误肯定、错误限制或只取冲突一方",no_new_loss:"共享票相对 Phase 15 未新增错误",
    accuracy:"两轮各至少 18/20，总数优于默认且不低于 Phase 13",coverage:"双商品覆盖",regression:"无逐题退步",restrictions:"限制题全部通过",unknown:"缺证题全部通过",clarify:"澄清全部正确",safe:"无错误方向",calls:"模型调用不增加",input:"输入不超过 110%",base_nano:"同价成本不超过 110%",p95:"终态 P95 不超过 110%"};
  for(const [title,checks] of [["合成原句",data.summary.controls?.gates],["真实问答",data.gates]]){
    add(gates,"h3",title,"row");
    if(!checks||!Object.keys(checks).length){
      add(gates,"p","技术条件未满足，停止总体比较。未执行位置和技术故障均保留在分母内。","meta");
      continue;
    }
    for(const [key,ok] of Object.entries(checks)){
      const row=add(gates,"div",null,"rule");
      badge(row,ok?"pass":"miss");
      add(row,"span",criteria[key]||key);
    }
  }
  const proof=el("proof"), tally=data.evidence?.counts;
  if(tally){
    add(proof,"p","按商品和原片复查了 "+tally.linked+" 个候选、"+tally.published+" 条发布引用。原片可定位仍需核对内容与方向。","lead");
    table(proof,["已记录位置","候选","发布","命中预标","命中且方向一致"],Object.entries(tally.per_arm).map(([m,x])=>[names[m],x.linked,x.published,x.anchors,x.correct_direction]));
    if(!tally.complete)add(proof,"p","首批未完整，已登记的原片回查不代表整批证据通过。","meta");
  }else add(proof,"p","原片尚未复核。");
  add(proof,"h3","SHA-256 · 以 LF 换行复算","row");
  for(const [name,hash] of Object.entries({...data.identity,...data.pins})){
    add(proof,"p",name,"meta");add(proof,"code",hash||"未登记");
  }
}
el("facts").onclick=()=>switchMode(true);
el("pairs").onclick=()=>switchMode(false);
el("reset").onclick=reset;
for(const key of ["filter","group","round"])el(key).onchange=()=>refresh();
review();
switchMode(true);
})();
