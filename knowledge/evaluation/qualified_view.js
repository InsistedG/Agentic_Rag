(() => {
  "use strict";
  const el=id=>document.getElementById(id);
  const data=JSON.parse(el("data").textContent);
  const node=(tag,t,cls)=>{
    const e=document.createElement(tag);
    if(t!==undefined)e.textContent=String(t);
    if(cls)e.className=cls;
    return e;
  };
  const box=(cls,...parts)=>{
    const e=node("div",undefined,cls);
    e.append(...parts);
    return e;
  };
  const chip=(s,cls="")=>node("span",s,"tag "+cls);
  const result={refutes:"限定反证",supports:"肯定",conflict:"保留冲突",rejected:"拒答"};
  const votes={allow:"允许",fact:"事实",outside:"不适用",block:"限制",unclear:"不确定"};
  const reasons={
    direct:["限定一致","问句和原句的字段、范围与操作完全对应。可以引用原句说明通常的限制，不能推成绝对禁止。"],
    range:["附有数值范围","后面的取值区间没有改变前一句的条件。展示完整原行，保留限定和数值。"],
    section:["设置页不同","原句来自其他设置页，无法用它证明当前页面的限制。"],
    object:["字段不同","两个字段的名称相近，限制只适用于原句中明确写出的那一个。"],
    qualifier:["限定词不同","不自行把两种频率或范围表达视为等价。"],
    mode:["操作方式不同","手动、直接和自行操作分别核实，不能相互替代。"],
    action:["修改动作不同","不把表述相近的动词直接合并为同一个动作。"],
    condition:["多了前置条件","原文只有在锁定期间才成立。问句缺少这个条件。"],
    double:["双重否定","原句有双重否定，单独截取其中的“不能”会颠倒含义。"],
    outside:["模型判为不适用","语义判断明确排除了这条证据，规则不强制通过。"],
    unclear:["模型无法确认","语义判断没有确认相关性，不单靠字面匹配改判。"],
    prior:["初选已有反证","初选与后续事实票方向不一致。原有反证必须经过相应的语义复核。"],
    opposite:["相反的肯定票","模型给出了允许，但原文明确限制这一动作。拦截肯定，保留不确定性。"],
    conflict:["同条件正反冲突","两条原文方向相反，语义判断分别确认了双方，必须一并保留。"],
    dispute:["冲突尚未核清","初选有相反方向，后续仅有两张事实票。不能丢弃其中一条。"],
    block:["模型已确认限制","本来就有明确的限制票，原结论保留，不计为新改对。"]
  };
  function options(id,values){
    const control=el(id);
    for(const [k,label] of values){
      const option=node("option",label);
      option.value=k;
      control.append(option);
    }
    control.value=values[0][0];
    control.onchange=showExample;
  }
  function buttons(id,labels,onSelect){
    const root=el(id);
    const controls=labels.map((name,i)=>{
      const b=node("button",name);
      b.type="button";
      b.setAttribute("aria-pressed",String(i===0));
      b.onclick=()=>{
        controls.forEach((c,n)=>c.setAttribute("aria-pressed",String(i===n)));
        onSelect(i);
      };
      return b;
    });
    root.replaceChildren(...controls);
    return controls;
  }
  function showExample(){
    const row=data.examples.find(v=>v.device===el("device").value&&v.group===el("group").value);
    const {test,group,before,after}=row;
    const counts=data.matrix.groups[group];
    const left=box("question",node("small","合成提问"),node("h2",test.question));
    left.append(box("quote",node("small",test.heading.replace(/^## /,"")+" · 手册原句"),
      ...test.lines.map(t=>node("p",t))));
    left.append(box("tags",chip("初选　"+test.prior.map(s=>s==="supports"?"正向":"反向").join(" / ")),
      chip("模型票　"+test.votes.map(k=>votes[k]).join(" / "))));
    const outcome=(label,key,cls)=>box("",node("small",label),node("strong",result[key],cls));
    const right=box("verdict",box("bar",node("h3","判读对照"),chip(before===after?"保持原判":"判读改变","green")),
      box("outcomes",outcome("原判读",before),node("span","→","arrow"),outcome("本次判读",after,"final")),
      node("p",reasons[group][1],"explain"),
      node("p","同组符合预期　"+counts.before+" / "+counts.total+" → "+counts.correct+" / "+counts.total,"sub"));
    const target=el("example");
    target.setAttribute("data-before",before);
    target.setAttribute("data-after",after);
    target.setAttribute("data-number",row.number);
    target.replaceChildren(left,right);
  }
  let round=1,option=0;
  const assumed=data.assumptions.filter(r=>r.method==="field");
  const names={field:"字段版",scoped:"强对照",agent:"默认版"};
  function history(){
    const rows=data.assumptions.filter(r=>r.repeat===round);
    el("sources").replaceChildren(...rows.map(row=>box("source",node("strong",names[row.method]),
      node("span",row.matched+" 条同源"),node("span",row.votes?"2 张事实票":"模型票未知"))));
    const item=assumed.find(r=>r.repeat===round).scenarios[option];
    const answer=el("decision");
    answer.setAttribute("data-verdict",item.after);
    answer.replaceChildren(node("strong","假设 "+(option+1)+"　"+result[item.before]+" → "+result[item.after]),
      node("p",item.after==="refutes"?"两条初选均正向时，只有第一条能作为限定反证。没有记录证明真实初选满足这个假设。":
        "假设中存在反向初选，事实票不足以覆盖原有反证。维持拒答。"));
  }
  const m=data.matrix;
  const stat=(v,t)=>box("stat",node("strong",v),node("span",t));
  el("stats").replaceChildren(stat(m.total.toLocaleString("en-US"),"合成对照"),stat(m.converted,"纠正漏判"),stat(m.veto,"拦截肯定"));
  el("totals").textContent=data.history.map(r=>r.correct+" / 48").join(" 和 ")+
    "，两批均与上一版持平。"+data.remaining.join("、")+" 的时长问题仍误拒。";
  options("device",[...new Set(data.examples.map(e=>e.device))].map(t=>[t,t]));
  options("group",Object.entries(reasons).map(([id,[label]])=>[id,label]));
  function setView(i){
    el("demo").hidden=!!i;el("history").hidden=!i;
  }
  buttons("tabs",["合成对照","历史 U06"],setView);
  setView(0);
  buttons("rounds",["第 1 轮","第 2 轮"],i=>{round=i+1;history();});
  const buttonsByCase=buttons("assume",assumed[0].scenarios.map((_,i)=>"假设 "+(i+1)),i=>{option=i;history();});
  buttonsByCase.forEach((b,i)=>{
    b.append(node("small",assumed[0].scenarios[i].assume.map(s=>s==="supports"?"正向":"反向").join(" / ")));
  });
  showExample();
  history();
})();
