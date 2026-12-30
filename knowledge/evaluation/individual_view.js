(() => {
  "use strict";
  const el = k => document.getElementById(k);
  const data = JSON.parse(el("data").textContent);
  const stages = ["混合召回","融合","重排","核对归属","普通窗口","聚焦窗口"];
  const names = {whole:"整问",split:"分问",common:"共用路径"};
  const groups = {original:"原题",transformed:"变换",common:"共用",unknown:"无金标"};
  const seconds = ms => (ms/1000).toFixed(3);
  const order = ["whole","split","common"];
  let round = 1, group = "original", key = "U09";
  const node = (tag, cls="", text="") => {
    const element = document.createElement(tag);
    if (cls) element.className=cls;
    element.textContent=String(text);
    return element;
  };
  const box = (cls,...children) => {
    const element = node("div",cls);
    element.append(...children);
    return element;
  };
  function button(label,action,pressed,cls="") {
    const b=node("button",cls,label);
    b.type="button";
    b.onclick=action;
    if (pressed!==undefined) b.setAttribute("aria-pressed",String(pressed));
    return b;
  }
  const metrics = () => data.audit.rounds[round-1];
  function stat(title,scope) {
    const {whole,split}=metrics()[scope];
    const line=box("score",node("strong","",whole.hits[5]+"/"+whole.targets),
                   node("span","","→"),node("b","",split.hits[5]+"/"+split.targets));
    return box("stat",node("small","",title),line);
  }
  function summary() {
    const m=metrics(), slow=m.p95_ms;
    const intro=box("",node("div","pin","分问未采用　·　两轮结果一致"),
      node("h1","","证据在哪一步消失？"),
      node("p","","分问提高了原题的重排 MRR，但 U09 的一款商品在重排后丢失了目标原句。交换语序或调换选品也会复现。"));
    const time=box("timing",node("strong","","检索 P95　"),
      node("span","","整问 "+seconds(slow.whole)+" 秒　分问 "+seconds(slow.split)+" 秒"));
    el("summary").replaceChildren(intro,box("stats",stat("原题可见 · 整问 → 分问","original"),
      stat("变换可见 · 整问 → 分问","transformed"),time));
  }
  function describe(id,arms) {
    const category=arms.common ? (Number(id.slice(1))>=15?"unknown":"common") :
      (id.length===3?"original":"transformed");
    const a=arms.whole,b=arms.split;
    let status="",lost=[],gains=[];
    if (a && b) {
      a.slots.forEach((s,i)=>{
        const t=b.slots[i];
        if (s.positions[5] && !t.positions[5]) lost.push(i);
        if (!s.positions[5] && t.positions[5]) gains.push(i);
      });
      if (lost.length) status="lost";
      else if (a.slots.some((s,i)=>s.positions.some((v,j)=>v!==b.slots[i].positions[j]))) status="changed";
      else status="same";
    }
    return {id,arms,category,status,lost,gains};
  }
  function cases() {
    const map = new Map();
    for (const row of data.rows) {
      if (row.repeat!==round) continue;
      if (!map.has(row.id)) map.set(row.id,{});
      map.get(row.id)[row.arm]=row;
    }
    return Array.from(map,([k,v])=>describe(k,v)).filter(c=>c.category===group)
      .sort((a,b)=>a.id.localeCompare(b.id));
  }
  const label = c => ({lost:"丢证",changed:"位置变化",same:"位置不变"}[c.status]
    ||(c.category==="unknown"?"无金标":"同一路径"));
  const tone = c => c.status==="lost"?"loss":c.gains.length?"gain":"";
  function note(c) {
    if (c.category==="unknown") return "这道题没有预标事实。只显示每个阶段的数量，不计算命中、拒答或问答正确率。";
    if (c.id==="U06") return "目标原句在聚焦窗口排第 1。历史问答在选证后仍未通过复核，本次未测试该环节。";
    if (c.arms.common) return "该题沿用共用路径，只检索一次。它不参与分问与整问的收益比较。";
    if (c.lost.length) {
      const i=c.lost[0],a=c.arms.whole.slots[i].positions,b=c.arms.split.slots[i].positions;
      const missing=[0,1,2,3,5].find(j=>!b[j]);
      const before=missing>0 ? "，此前在"+stages[missing===5?3:missing-1]+"排第 "+b[missing===5?3:missing-1]+" 位" : "";
      return "第 "+(i+1)+" 款 · 整问在聚焦窗口排第 "+a[5]+" 位。分问在"+stages[missing]+"阶段未保留目标片段"+before+"。";
    }
    if (c.status==="same") return "两种检索的目标位置一致。命中位置相同，候选数量和其余内容仍可能有差异。";
    return "两种检索的目标位置有变化，聚焦窗口都保住了两款商品的目标原句。";
  }
  function path(row,unknown) {
    const head=box("between",node("h3","",names[row.arm]),node("small","timing",
      "执行位置 "+row.position+"　·　"+seconds(row.ms)+" 秒"));
    const grid=box("phase",node("span","item","商品"),...stages.map(s=>node("span","",s)));
    grid.children[0].className="head";
    row.slots.forEach((slot,i)=>{
      grid.append(node("span","item","第 "+(i+1)+" 款"));
      slot.positions.forEach((pos,j)=>{
        const title=unknown?"无金标":pos===null?"未命中":String(pos);
        const style=unknown?"none":pos===null?"miss":"";
        const cell=box("cell "+style,node("span","mobile-label",stages[j]),node("b","",title),
                       node("small",""," / "+slot.counts[j]));
        cell.setAttribute("data-stage",j);
        cell.setAttribute("data-slot",i+1);
        cell.setAttribute("aria-label","第 "+(i+1)+" 款，"+stages[j]+"，"+(pos?"第 "+pos+" 位":title)+"，共 "+slot.counts[j]+" 条");
        grid.append(cell);
      });
    });
    const section=box("path",head,grid);
    section.setAttribute("data-position",row.position);
    return section;
  }
  function details(c,index,kept) {
    if (!c) {
      el("details").replaceChildren(box("empty",node("span","","没有匹配的题目"),button("清空筛选",reset)));
      return;
    }
    const jump=(delta,caption)=>{
      const target=kept[index+delta];
      const b=button(caption,()=>{
        if (target) {key=target.id;draw("nav",delta);}
      });
      b.disabled=!target;
      return b;
    };
    const nav=box("nav",jump(-1,"上一题"),jump(1,"下一题"));
    const title=box("spot",node("h2","",c.id),node("span","badge "+tone(c),label(c)));
    if (c.id.endsWith("-order")) title.append(node("small","","语序反转"));
    if (c.id.endsWith("-swap")) title.append(node("small","","商品对调"));
    const paths=order.filter(k=>c.arms[k]).map(k=>path(c.arms[k],c.category==="unknown"));
    const hint=box("hint",node("b","","位置 / 数量"),
      node("span","","前四列按片段计，后两列按完整原句计。普通窗口与聚焦窗口独立生成。"));
    el("details").replaceChildren(box("between",title,nav),node("p","note "+tone(c),note(c)),...paths,hint);
    return nav;
  }
  function matrix() {
    const m=metrics(),table=node("table"),head=node("thead"),body=node("tbody");
    const labels=["样本与方式",...stages,"重排 MRR"];
    const tr=node("tr");
    for (const name of labels) tr.append(node("th","",name));
    head.append(tr);
    for (const kind of ["original","transformed","common"]) {
      for (const arm of (kind==="common"?["common"]:["whole","split"])) {
        const stats=kind==="common"?m.common:m[kind][arm];
        const row=node("tr");
        row.append(node("td","",kind==="common"?"共用路径":groups[kind]+" · "+names[arm]));
        for (let i=0;i<7;i++) {
          const cls=i===6?"":stats.hits[i]<stats.targets?"lower":"";
          const td=node("td",cls,i===6?stats.rank_mrr.toFixed(4):stats.hits[i]+" / "+stats.targets);
          td.setAttribute("data-title",labels[i+1]);
          if (i<6) td.title="整题覆盖 "+stats.complete[i]+" / "+stats.questions;
          row.append(td);
        }
        body.append(row);
      }
    }
    table.append(head,body);
    el("matrix").replaceChildren(node("h2","","第 "+round+" 轮 · 目标覆盖"),table,
      node("p","sub","MRR 是目标重排位置的倒数均值，未命中按 0 计。原题完整覆盖由 6/6 降至 5/6，等价变换由 12/12 降至 10/12。8 道无金标的题目不计分。"));
  }
  function reset() {
    el("search").value=el("filter").value="";
    key=group==="original"?"U09":"";
    draw();
  }
  let active;
  function reveal() {
    const holder=el("list");
    if (!active || !active.getBoundingClientRect) return;
    const frame=holder.getBoundingClientRect(),rect=active.getBoundingClientRect();
    holder.scrollTop+=Math.max(0,rect.bottom-frame.bottom)+Math.min(0,rect.top-frame.top);
    holder.scrollLeft+=Math.max(0,rect.right-frame.right)+Math.min(0,rect.left-frame.left);
  }
  window.addEventListener("resize",reveal);
  function draw(focus,delta) {
    const paired=group==="original"||group==="transformed";
    el("filter").disabled=!paired;
    const list=cases(),term=el("search").value.trim().toLowerCase(),status=el("filter").value;
    const kept=list.filter(c=>c.id.toLowerCase().includes(term)&&(!status||c.status===status));
    if (!kept.some(c=>c.id===key)) key=kept.length?kept[0].id:"";
    el("count").textContent=kept.length+" / "+list.length+" 问";
    const index=kept.findIndex(c=>c.id===key);
    const buttons=kept.map(c=>{
      const b=button("",()=>{key=c.id;draw("list");},c.id===key,"pick "+tone(c));
      b.append(node("strong","",c.id),node("span","",label(c)));
      return b;
    });
    const holder=el("list");
    holder.replaceChildren(...buttons);
    active=buttons[index];
    const nav=details(kept[index],index,kept);
    if (index>=0) {
      const target=buttons[index];
      if(focus==="list") target.focus({preventScroll:true});
      if(focus==="nav") {
        const b=nav.children[delta>0?1:0];
        (b.disabled?nav.children[delta>0?0:1]:b).focus({preventScroll:true});
      }
      reveal();
    } else if (focus==="list") el("search").focus();
  }
  function setGroup(next,move=true) {
    group=next;
    const tabs=Object.entries(groups).map(([k,title])=>button(title,()=>setGroup(k),group===k));
    el("groups").replaceChildren(...tabs);
    if(move) tabs[Object.keys(groups).indexOf(group)].focus({preventScroll:true});
    reset();
  }
  function setRound(next,move=true) {
    round=next;
    const switches=[1,2].map(n=>button("第 "+n+" 轮",()=>setRound(n),round===n));
    el("rounds").replaceChildren(...switches);
    if (move) switches[round-1].focus({preventScroll:true});
    summary();matrix();draw();
  }
  for (const [title,value] of [["协议",data.protocol],["首批",data.seal]]) {
    el("seals").append(box("",node("small","",title+" SHA-256　"),node("code","",value)));
  }
  el("search").oninput=()=>draw();
  el("filter").onchange=()=>draw();
  el("reset").onclick=reset;
  setGroup("original",false);
  setRound(1,false);
})();
