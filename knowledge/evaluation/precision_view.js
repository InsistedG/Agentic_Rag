"use strict";
(() => {
  const el = id => document.getElementById(id);
  const data = JSON.parse(el("data").textContent);
  const decisions = {supports:"有依据", refutes:"明确限制", conflict:"原文冲突", rejected:"证据不足"};
  const effects = {allow:"允许", block:"限制", fact:"事实", outside:"不适用", unclear:"不确定"};
  const states = {all:"全部", gain:"改对", miss:"未解决", same:"未改变"};
  const labels = {base:"关闭全部新增规则", full:"完整候选", no_scope:"去掉范围与先决条件",
    no_duration:"去掉时长核对", no_conflict:"去掉正反核对", no_motion:"去掉动作方向"};
  const explanations = {
    within:"把问题和原文的时长换成同一单位，数值符合界限。这里只确认时长，不保证操作结果。",
    beyond:"换算到同一单位后，数值未达到下限或已超过上限。原来的事实标签不足以判为符合。",
    inconsistent_limit:"1.25 分钟等于 75 秒，恰好符合“不能超过”的要求。模型明确判为超限，复核只能退回，不能翻成支持。此题仍算错。",
    certainty:"建议、可能性或必要条件，无法证明结果必然发生，也不能据此认定结果一定不会发生。",
    action:"原文描述的动作和提问不同。即使两句原文互相矛盾，也无法回答另一项操作。",
    part_total:"原文只限定单个部件。缺少部件总数与组合规则，无法推出整机总量。",
    semantic:"本次沿用原语义复核结论。规则没有为这条证据增加新的推断。"
  };
  const node = (tag, text, cls) => {
    const elem = document.createElement(tag);
    if (text !== undefined) elem.textContent = text;
    if (cls) elem.className = cls;
    return elem;
  };
  function button(text, action, pressed, cls, key) {
    const b = node("button", text, cls);
    b.type = "button";
    if (pressed !== undefined) b.setAttribute("aria-pressed", String(pressed));
    if (key) b.id="control-"+key;
    b.onclick = () => {
      const keep = document.activeElement===b && key;
      action();
      if (keep) {
        const replacement=el(b.id);
        const focus = replacement && !replacement.disabled ? replacement : el("control-peer") || el("reset");
        focus.focus({preventScroll:true});
      }
    };
    return b;
  }
  const format = n => n.toLocaleString("zh-CN");
  const mode = r => r.after !== r.target ? "miss" : r.before !== r.after ? "gain" : "same";
  const badge = r => node("span",states[mode(r)],"pill "+mode(r));
  function collect(batch) {
    const group = data.groups[batch];
    return group.full.rows.map((row,i) => {
      const c = group.cases[Math.floor(i/2)];
      return {...row, group:c.group, title:c.title, question:c.tests[i%2].question, lines:c.lines,
        peer:group.full.rows[i%2 ? i-1 : i+1].id};
    });
  }
  function filter(rows, state, group, text) {
    const q = text.trim().toLowerCase();
    return rows.filter(r => (state==="all" || state===mode(r)) && (!group || group===r.group)
      && [r.id,r.title,r.question,...r.lines].some(line => line.toLowerCase().includes(q)));
  }
  let batch, rows, outcome, current;
  function batchStats() {
    const g = data.groups[batch].full, b = g.before, a = g.after;
    el("summary").replaceChildren();
    for (const [label, value] of [
      ["答对 / 48 问", b.correct+" → "+a.correct], ["整对 / 24 对", b.pairs+" → "+a.pairs],
      ["误肯定",b.false_allow+" → "+a.false_allow],["错误限制",b.false_block+" → "+a.false_block],
      ["原对变错",String(g.losses.length)]
    ]) {
      const box=node("div",undefined,"metric");
      box.append(node("small",label),node("b",value));
      el("summary").append(box);
    }
    const counter = name => rows.filter(r => mode(r)===name).length;
    el("legend").replaceChildren(...["gain","miss","same"].map(k => node("span",states[k]+" "+counter(k),k)));
    el("method").textContent = batch==="15"
      ? "Phase 15 没有保存历史消息摘要。两版在本次复演中重建的 48 份消息完全相同。"
      : "Phase 17 的 48 份消息均与当时的摘要一致，两版收到相同原句和有序标签。";
  }
  function switchBatch(value) {
    batch = value;
    rows = collect(batch);
    const picks = [...new Set(rows.map(r => r.group))];
    el("group").replaceChildren(...["",...picks].map(s => {
      const option = node("option",s || "全部主题");
      option.value = s;
      return option;
    }));
    el("batches").replaceChildren(...["15","17"].map(b =>
      button("Phase "+b,()=>switchBatch(b),b===batch,"","batch-"+b)));
    batchStats();
    reset(rows.find(r => mode(r)==="gain")?.id);
  }
  function reset(id) {
    outcome = "all";
    el("search").value = "";
    el("group").value = "";
    current = id;
    refresh(true);
  }
  function detail(row, index, visible) {
    const area = el("details");
    area.replaceChildren();
    if (!row) {
      area.append(node("p","没有匹配的问题。可以清空搜索或更换主题。","empty"),
        button("显示全部题目",()=>reset(),undefined,"link","restore"));
      return;
    }
    const head=node("div",undefined,"row");
    head.append(node("span",row.id+"   /   "+row.group+"   ·   "+row.title,"tag"),badge(row));
    const flow=node("div",undefined,"flow");
    for (const [label,key] of [["原复核","before"],["加入规则","after"],["参考答案","target"]]) {
      const card=node("div");
      card.append(node("small",label),node("b",decisions[row[key]]));
      flow.append(card);
    }
    area.append(head,node("h2",row.question),flow,node("h3","原文与模型标签"));
    row.lines.forEach((text,j)=>{
      const audit=row.audit[j];
      const source=node("div",undefined,"quote");
      const final = audit.final==="unknown" ? "不采纳" : decisions[audit.final];
      source.append(node("p",text),node("small","原句 "+(j+1)+"　·　模型判为"+effects[audit.model]+
        " ("+audit.model+")　→　复核后"+final));
      area.append(source);
    });
    const note=node("div",undefined,"note "+mode(row));
    note.append(node("b",mode(row)==="miss" ? "为什么仍未解决" : mode(row)==="gain" ? "为什么改判" : "判定依据"));
    for (const rule of new Set(row.audit.map(a=>a.check))) note.append(node("p",explanations[rule] || rule));
    const nav=node("div",undefined,"row nav");
    const group=node("div",undefined,"row");
    for (const [text,offset] of [["上一题",-1],["下一题",1]]) {
      const adjacent=visible[index+offset];
      const b=button(text,()=>{current=adjacent.id;refresh(true);},undefined,"","nav-"+offset);
      b.disabled=!adjacent;
      group.append(b);
    }
    nav.append(button("看同一原文的另一问 "+row.peer+" ↗",()=>reset(row.peer),undefined,"link","peer"),group);
    area.append(note,nav);
  }
  function refresh(reveal) {
    const visible=filter(rows,outcome,el("group").value,el("search").value);
    const item=visible.find(r=>r.id===current) || visible[0];
    current=item?.id;
    el("count").textContent=visible.length+" / "+rows.length+" 问";
    el("outcomes").replaceChildren(...Object.keys(states).map(k=>{
      const n=filter(rows,k,"","").length;
      return button(states[k]+" "+n,()=>{outcome=k;current=undefined;refresh(true);},k===outcome,"","outcome-"+k);
    }));
    const order = [0,1].flatMap(i=>rows.filter((_,j)=>j%2===i));
    el("tiles").replaceChildren(...order.map(r=>{
      const b=button("",()=>reset(r.id),r.id===current,"tile "+mode(r),"tile-"+r.id);
      b.title=r.id+" · "+states[mode(r)]+" · "+r.question;
      b.setAttribute("aria-label",b.title);
      return b;
    }));
    const list=el("list");
    const previous=list.scrollTop;
    list.replaceChildren();
    let picked;
    for (const r of visible) {
      const b=button("",()=>{current=r.id;refresh(false);},r.id===current,"","row-"+r.id);
      const info=node("div",undefined,"row");
      info.append(node("span",r.id,"id"),node("strong",r.title),badge(r));
      b.append(info,node("p",r.question));
      b.title=r.question;
      list.append(b);
      if (r.id===current) picked=b;
    }
    if (!picked) list.append(node("p","暂无结果","empty"));
    list.scrollTop=previous;
    if (picked && reveal) {
      const delta=picked.getBoundingClientRect().top-list.getBoundingClientRect().top;
      if (delta<0 || delta+picked.offsetHeight>list.clientHeight)
        list.scrollTop+=delta-8;
    }
    detail(item, visible.indexOf(item), visible);
  }
  function matrix() {
    const table=node("table");
    const h=node("tr");
    const titles=["规则组合","第 15 期 / 48","第 17 期 / 48","变换通过数","变换多错"];
    for (const key of titles) h.append(node("th",key));
    table.append(h);
    for (const [key,name] of Object.entries(labels)) {
      const tr=node("tr",undefined,key==="full"?"strong":"");
      const score=data.matrix[key].correct;
      const wrong=data.matrix.full.correct-score;
      const counts=["15","17"].map(b=>data.groups[b].ablation[key].correct);
      [name,...counts,format(score),wrong?"+"+wrong:"—"].forEach((value,i)=>{
        const cell=node("td",String(value));
        cell.setAttribute("data-label",titles[i]);
        tr.append(cell);
      });
      table.append(tr);
    }
    const total=Object.values(data.categories).reduce((a,b)=>a+b,0);
    el("matrix").append(node("p",format(total)+" 组独立变换 · 各组合使用相同输入。下表分列显示答对数量。","muted"),table);
    el("checksum").textContent="封存摘要  "+data.seal;
  }
  el("search").oninput=el("group").onchange=()=>{current=undefined;refresh(true);};
  el("reset").onclick=()=>reset();
  matrix();
  switchBatch("17");
})();
