(() => {
"use strict";
const el = id => document.getElementById(id);
const {record:d,cases,simulations,checksum} = JSON.parse(el("data").textContent);
const outcomes = {supports:"支持",refutes:"反驳",conflict:"证据冲突",rejected:"拒答",unknown:"未采信"};
const votes = {allow:"明确许可",block:"限制或禁止",fact:"事实陈述",outside:"无关",unclear:"不确定"};
const why = {
  missing:"原文没有给出所问属性的值，不能把其他事实当成答案。",
  exact_limit:"核对档位与单位后，时长超过该档上限。模型也给出了限制。",
  same_family:"所有型号都具备同一能力，原句足以回答全称问题。",
  same_button:"键名、按压方式与操作一致，只取匹配分句。",
  scope_mismatch:"范围或能力不同，不能据此作肯定回答。",
  card:"提问所指的介质与原文一致。",
  open:"开放式事实沿用原文，保留条件与语气。",
  unchanged:"沿用原复核决定。"
};
const rules = {
  within:"数值在界内",beyond:"超出限定",ambiguous:"问法待消歧",unbound:"档位不匹配",
  subset:"仅限部分",exists:"存在性成立",scope:"具体范围未知",permission:"正向描述",
  topic:"对象或动作不同",prohibition:"明确禁止",condition:"条件不同",source_fact:"手册事实",
  tentative:"原文包含弱限定",waived:"免除前提",required:"必要条件",blocked_step:"前提未完成"
};
const notes = {
  K01A:"1.25 分钟恰好是 75 秒。模型却给出限制标签。规则保留分歧并拒答，这一问仍未解决。",
  K04A:"0.25 A 与 250 mA 是同一档位。9 秒超过 8 秒，原文和模型标签都支持判定超限。",
  K08A:"原文明确覆盖所有型号，日程提醒也与问题一致，事实陈述足以支持这项能力。",
  K12B:"短按和长按有不同结果。只有短按导航键的分句与提问一致。",
  K20B:"原文只要求安装客户端，没有给出安装盘符。复核器撤回了原先的肯定结论。"
};
const make = (tag,text,cls="") => {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = cls;
  return node;
};
const set = (id,text) => {el(id).textContent = text;};
const rows = d.rows.map((r,i) => {
  const item = cases[Math.floor(i/2)];
  const status = r.after!==r.target ? "error" : r.before!==r.target ? "gain" : "steady";
  return {...r,item,i,status,q:item.tests[i%2].question};
});
const statusText = {gain:"改对",error:"未解决",steady:"一直正确"};
const tone = {gain:"good",error:"negative",steady:""};
let active;
function overview(){
  const p=d.before,n=d.after;
  for(const [label,value,note] of [
    ["离线答对",n.correct+" / 48","历史 "+p.correct+" / 48"],
    ["整对通过",n.pairs+" / 24","历史 "+p.pairs+" / 24"],
    ["错误肯定",n.false_allow+" 问","历史 "+p.false_allow+" 问"],
    ["误拒",n.false_reject+" 问","历史 "+p.false_reject+" 问"],
    ["逐问变化",d.gains.length+" 问改对",d.losses.length+" 问退步"]
  ]){
    const box=make("div","","stat");
    box.append(make("small",label),make("strong",value),make("small",note));
    el("metric").append(box);
  }
  for(const group of new Set(cases.map(c=>c.group)))el("group").add(new Option(group,group));
  for(const [id,text] of Object.entries(votes))el("vote").add(new Option(text,id));
  const criteria = {
    correct:"至少 44 问正确且不低于历史",pairs:"至少 20 对通过且不低于历史",
    false_allow:"错误肯定为零",split_conflict:"冲突单边采信为零",false_block:"错误拦截不增加",
    false_reject:"误拒减少",no_regression:"没有新增错题",same_payload:"48 问请求内容相同"
  };
  for(const [name,ok] of Object.entries(d.gates)){
    const line=make("div","","row");
    line.append(make("span",criteria[name]),make("strong",ok?"达到":"未达到",ok?"good":"negative"));
    el("gates").append(line);
  }
  set("conclusion","外验条件与复算依据 · "+(d.advance?"回放达标，待新题验证":"回放未达标"));
  set("hash",checksum);
  set("original",d.identity.rows);
}
function simulate(){
  const idx=Number(el("focusLine").value);
  const label=el("vote").value,prior=el("prior").value;
  const [a,b,check]=simulations[active.id][idx][prior][label];
  const exact=prior==="supports" && label===active.audit[idx].model;
  set("result",(exact?"记录条件":"模拟条件")+"　15 · "+outcomes[a]+"　→　16 · "+outcomes[b]);
  const extra=prior==="refutes"?"初选为反证时，不可直接翻为支持。":"";
  set("hint",extra+(why[check]||check));
  el("reset").disabled=exact && idx===0;
}
function restore(){
  el("focusLine").value="0";
  el("prior").value="supports";
  el("vote").value=active.audit[0].model;
  simulate();
}
function choose(r,reveal=false){
  active=r;
  for(const b of el("rowList").querySelectorAll("button")){
    b.setAttribute("aria-pressed",String(b.value===r.id));
    if(b.value===r.id && reveal){
      const list=el("rowList");
      list.scrollTop+=b.getBoundingClientRect().top-list.getBoundingClientRect().top-6;
    }
  }
  set("badge",statusText[r.status]);
  el("badge").className="tag "+tone[r.status];
  set("ref",r.id+" · "+r.item.group+" / "+r.item.title);
  set("question",r.q);
  el("lines").replaceChildren(make("small","合成手册原文"));
  el("focusLine").replaceChildren();
  el("checks").replaceChildren();
  r.item.lines.forEach((line,i)=>{
    const a=r.audit[i];
    el("lines").append(make("div",(i+1)+". "+line));
    el("focusLine").add(new Option("第 "+(i+1)+" 句",String(i)));
    const text="句 "+(i+1)+"　模型 · "+votes[a.model]+"　规则 · "+(rules[a.rule]||a.rule)+"　采信 · "+outcomes[a.before]+" → "+outcomes[a.final];
    el("checks").append(make("div",text,"line"));
  });
  el("focusLine").disabled=r.audit.length===1;
  for(const k of ["before","after","target"]){
    set(k,outcomes[r[k]]);
    el(k).className=k==="target"?"":r[k]===r.target?"good":"negative";
  }
  set("explain",notes[r.id] || (r.after==="conflict"?"同一条件有正反两条原文，同时保留，不能只选一方。":why[r.audit[0].check]));
  restore();
}
function refresh(wanted){
  const issue=el("issue").value,group=el("group").value;
  const filtered=rows.filter(r=>(group==="all"||r.item.group===group) &&
    (issue==="all"||issue===r.status||(issue==="focus"&&r.status!=="steady")));
  const list=el("rowList");
  list.replaceChildren();
  set("count",filtered.length+" / 48 问");
  el("detail").hidden=!filtered.length;
  if(!filtered.length){
    list.append(make("p","该类型没有符合条件的问题。试试“全部结果”。"));
    return;
  }
  for(const r of filtered){
    const b=make("button","","entry");
    b.type="button";
    b.value=r.id;
    const top=make("span","","row");
    top.append(make("span",r.id+"　"+r.item.title,"ref"),make("span",statusText[r.status],"tag "+tone[r.status]));
    b.append(top,make("span",r.q));
    b.addEventListener("click",()=>choose(r));
    list.append(b);
  }
  choose(filtered.find(r=>r.id===wanted)||filtered[0],true);
}
for(const id of ["issue","group"])el(id).addEventListener("change",()=>refresh());
el("pair").addEventListener("click",()=>{
  const paired=rows[active.i%2===0?active.i+1:active.i-1];
  el("issue").value="all";
  refresh(paired.id);
});
el("focusLine").addEventListener("change",()=>{
  el("vote").value=active.audit[Number(el("focusLine").value)].model;
  simulate();
});
for(const id of ["vote","prior"])el(id).addEventListener("change",simulate);
el("reset").addEventListener("click",restore);
overview();
refresh("K20B");
})();
