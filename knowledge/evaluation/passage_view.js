(() => {
  "use strict";
  const el = id => document.getElementById(id);
  const data = JSON.parse(el("data").textContent);
  const node = (tag, cls, text) => {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = String(text);
    return e;
  };
  const box = (cls, ...children) => {
    const e = node("div", cls);
    e.append(...children);
    return e;
  };
  const small = t => node("small", "", t);
  const pill = (t, cls="") => node("span", "pill "+cls, t);
  const button = (t, fn, on) => {
    const b = node("button", "", t);
    b.type = "button";
    b.onclick = fn;
    if (on !== undefined) b.setAttribute("aria-pressed", on);
    return b;
  };
  const groups = {original:"原题",transformed:"变换",common:"共用",unknown:"无金标"};
  const kinds = {whole:"整问",split:"分问",common:"共用"};
  const stages = ["召回","融合","重排","归属","普通","聚焦"];
  const category = r => r.arm==="common" ? (r.slots[0].input ? "common" : "unknown") :
                        r.id.includes("-") ? "transformed" : "original";
  const rescued = s => !s.base.positions[2] && !!s.protected.positions[2];
  const dropped = s => s.base.positions[2] && s.protected.positions[2] > s.base.positions[2];
  const shown = s => s.input && !s.input.phrase && s.input.extra?.phrase;
  const moved = s => s.base.positions[2] !== s.protected.positions[2];
  const matches = (rows,f) => {
    const slots = rows.flatMap(r=>r.slots);
    return !f || (f==="drop" && slots.some(dropped)) || (f==="rescue" && slots.some(rescued)) ||
      (f==="visible" && slots.some(shown)) || (f==="same" && !slots.some(moved));
  };
  let round=1, group="original", selected="U09", arm="split", slot=0, currentButton;
  const current = () => data.audit.rounds[round-1];
  const subset = () => data.rows.filter(r=>r.repeat===round);
  // 入口先定位筛选命中的商品。切换问法或商品后不抢回用户的选择。
  function highlight(records,filter) {
    const test={drop:dropped,rescue:rescued,visible:shown,same:s=>!moved(s)};
    const modes=[...records].sort((a,b)=>Number(b.arm===arm)-Number(a.arm===arm));
    for (const predicate of filter?[test[filter]]:[dropped,rescued,shown,moved]){
      for (const row of modes){
        const index=row.slots.findIndex(predicate);
        if(index>=0){arm=row.arm;slot=index;return;}
      }
    }
    slot=0;
  }
  function locate() {
    if (!currentButton) return;
    const list=el("list"), b=currentButton;
    if (b.offsetTop<list.scrollTop) list.scrollTop=b.offsetTop;
    if (b.offsetTop+b.offsetHeight>list.scrollTop+list.clientHeight)
      list.scrollTop=b.offsetTop+b.offsetHeight-list.clientHeight;
    if (b.offsetLeft<list.scrollLeft) list.scrollLeft=b.offsetLeft;
    if (b.offsetLeft+b.offsetWidth>list.scrollLeft+list.clientWidth)
      list.scrollLeft=b.offsetLeft+b.offsetWidth-list.clientWidth;
  }
  // 切换后保留键盘焦点，避免在替换内容时跳回文档开头。
  const switches=(choices,active,set,label,cls="switch")=>{
    const wrapper=box(cls);
    wrapper.setAttribute("role","group");
    wrapper.setAttribute("aria-label",label);
    for (const [key,text] of choices) {
      const b=button(text,()=>set(key),key===active);
      wrapper.append(b);
    }
    return wrapper;
  };
  function summary(){
    const stat=current(), base=stat.base.original, next=stat.protected.original;
    const kpi=(label,v,hint)=>box("kpi",small(label),node("strong","",v),small(hint));
    const count=stat.new_phrases.split.length;
    el("summary").replaceChildren(
      box("",node("div","status","Phase 21　·　内部检索验证通过"),
        node("h1","",count+" 处被截断的目标短语已补齐"),
        node("p","","双款原题，两种问法均复现。默认问答未切换。")),
      box("kpis",
        kpi("整问重排 MRR",next.whole.rank_mrr.toFixed(3),"原先 "+base.whole.rank_mrr.toFixed(3)),
        kpi("分问聚焦可见",next.split.hits[5]+" / "+next.split.targets,"原先 "+base.split.hits[5]+" / "+base.split.targets),
        kpi("新增耗时 P95",Math.round(stat.p95_ms)+" ms","上限 800 ms")));
    const matrix=el("matrix");
    matrix.replaceChildren(node("h3","","本轮对照"));
    for(const [key,title] of [["original","双款原题"],["transformed","交换变换"]]){
      for (const mode of ["whole","split"]){
        const a=stat.base[key][mode], z=stat.protected[key][mode];
        matrix.append(box("matrixrow",node("strong","",title+" · "+kinds[mode]),
          node("span","","重排 "+a.hits[2]+" → "+z.hits[2]),
          node("span","","聚焦 "+a.hits[5]+" → "+z.hits[5]),
          node("span","","MRR "+a.rank_mrr.toFixed(3)+" → "+z.rank_mrr.toFixed(3))));
      }
    }
    matrix.append(node("p","","每种问法按款计数，原题 12 个目标，变换 24 个目标。本轮新增 "+stat.calls+
      " 批、"+stat.pairs+" 对本机评分，已核验归属的保留片丢失 "+stat.lost_owned+" 个。共用路径不计入增益。"));
  }
  function meter(name,title,t,unknown){
    const block=box("measure"+(t?.phrase && t.line ? " positive" : ""));
    block.setAttribute("data-input",name);
    const caption=node("h4","",title);
    if(!t){
      block.append(caption,node("p","noinput",unknown?"无金标，不判定覆盖":group==="common"?
        "未评分，共用路径不追加原句":"未评分，目标片未送入原句重排"));
      return block;
    }
    const bar=node("progress","meter");
    bar.setAttribute("aria-label",title+"保留的 token 数");
    bar.setAttribute("max",t.tokens);
    bar.setAttribute("value",t.retained);
    block.setAttribute("data-phrase",t.phrase);
    block.setAttribute("data-line",t.line);
    const mark=(text,v)=>pill(text+(v?"可见":"未覆盖"),v?"gain":"warn");
    block.append(box("bar",caption,small(t.retained+" / "+t.tokens+" tokens")),bar,
      box("chips",mark("短语",t.phrase),mark("整行",t.line)));
    return block;
  }
  function table(s){
    const root=node("table");
    root.setAttribute("aria-label","目标位置与各阶段保留数量");
    const head=node("thead"), h=node("tr");
    for (const label of ["位置",...stages]) {
      const th=node("th","",label); th.setAttribute("scope","col");h.append(th);
    }
    head.append(h);
    root.append(head);
    const body=node("tbody");
    for(const key of ["base","protected"]){
      const row=node("tr"), th=node("th","",key==="base"?"原始":"保护后");
      th.setAttribute("scope","row");
      row.append(th);
      s[key].positions.forEach((rank,i)=>{
        const old=s.base.positions[i],changed=key==="protected" && old!==rank;
        const tone=changed?(rank && (!old || rank<old)?"gain":"warn"):"";
        const cell=node("td",tone);
        const text=!s.input?"无金标":rank===null?"未保留":rank;
        cell.setAttribute("data-view",key);
        cell.setAttribute("data-stage",i);
        cell.append(node("span","",text),small("/ "+s[key].counts[i]));
        row.append(cell);
      });
      body.append(row);
    }
    root.append(body);
    return root;
  }
  function note(s){
    const a=s.base.positions,z=s.protected.positions;
    if(!s.input) return ["仅核对各阶段数量，不判定命中。",""];
    if(rescued(s)) return ["补回原片，重排第 "+z[2]+"，聚焦第 "+z[5]+"。","gain"];
    if(dropped(s)) return ["重排后移 "+a[2]+" → "+z[2]+"，普通窗口 "+a[4]+" → "+z[4]+"，聚焦第 "+z[5]+"。","warn"];
    if(group==="common") return [s.input.phrase?"共用路径保持不变，未验证答案。":"目标短语被截断，本路径未补证。",s.input.phrase?"":"warn"];
    if(moved(s)) return ["重排从第 "+a[2]+" 提前至第 "+z[2]+"。","gain"];
    if(shown(s)) return ["补齐短语，目标排名保持第 "+a[2]+"。","gain"];
    return ["目标排名保持第 "+a[2]+"。",""];
  }
  function detail(rows,where){
    const root=el("details");
    if(!rows){
      root.replaceChildren(box("blank",node("h3","","没有匹配的题目"),button("清空筛选",reset)));
      return;
    }
    const row=rows.find(r=>r.arm===arm)||rows[0];
    arm=row.arm;
    if(!row.slots[slot])slot=0;
    const s=row.slots[slot], [insight,tone]=note(s);
    const title=box("row",node("h2","",row.id),pill(groups[group],"headpill"));
    const modes=rows.length===1?pill("共用路径"):switches([["whole","整问"],["split","分问"]],arm,
      k=>{arm=k;draw("arm");},"问法");
    const actions={common:"沿用原片",kept:"首位不变",empty:"无可用原句",restored:"补入一片",
                   promoted:"提序一片",tie:"同分保留",short:"无需补证",full:"满额保留"};
    const meta=box("meta",node("span","","执行 "+row.position+" / 132"),node("span","","取证 "+row.ms.toFixed(0)+" ms"),
      node("span","","新增 "+row.extra_ms.toFixed(1)+" ms"),node("span","","本款 "+s.pairs+" 对评分 · "+actions[s.action]));
    const choices=row.slots.length>1?switches([[0,"第 1 款"],[1,"第 2 款"]],slot,
      k=>{slot=k;draw("slot");},"选择商品","tabs"):pill("单款");
    const section=box("inspect",box("bar",choices,node("p","note "+tone,insight)),
      box("pair",meter("base","整片输入",s.input,!s.input),meter("extra","附加原句",s.input?.extra,!s.input)),
      box("bar",node("h4","","六阶段证据位置"),small("目标排名 / 本阶段总数")),table(s));
    section.setAttribute("data-position",row.position);
    section.setAttribute("data-slot",slot+1);
    root.replaceChildren(box("title",title,modes),meta,section);
    if(where==="arm")modes.children[arm==="whole"?0:1].focus({preventScroll:true});
    if(where==="slot")choices.children[slot].focus({preventScroll:true});
  }
  function reset(){
    selected=group==="original"?"U09":null;
    arm="split";slot=0;
    el("filter").value=el("search").value="";
    draw("reset");
  }
  function draw(where){
    const rows=subset(), map=new Map();
    for(const row of rows.filter(r=>category(r)===group)){
      if(!map.has(row.id))map.set(row.id,[]);
      map.get(row.id).push(row);
    }
    const text=el("search").value.trim().toLowerCase(), filter=el("filter").value;
    el("filter").disabled=group==="common"||group==="unknown";
    const ids=[...map.keys()].filter(k=>k.toLowerCase().includes(text)&&matches(map.get(k),filter));
    selected=ids.includes(selected)?selected:ids[0];
    if(selected && ["list","filter","search","group","reset"].includes(where))highlight(map.get(selected),filter);
    const list=el("list");
    currentButton=null;
    el("count").textContent=ids.length+" / "+map.size;
    list.replaceChildren();
    for(const key of ids){
      const records=map.get(key);
      const b=button("",()=>{selected=key;slot=0;draw("list");},key===selected);
      b.className="option";
      b.setAttribute("data-id",key);
      let label=group==="unknown"?"无金标":group==="common"?"共用":"排名不变",tone="";
      if(matches(records,"drop")){label="排名后移";tone="warn";}
      else if(matches(records,"rescue")){label="补回证据";tone="gain";}
      else if(matches(records,"visible")){label="补齐短语";tone="gain";}
      else if(!matches(records,"same")){label="排名提前";tone="gain";}
      b.append(node("strong","",key),pill(label,tone));
      list.append(b);
      if(key===selected)currentButton=b;
    }
    detail(map.get(selected),where);
    if(where==="list")currentButton?.focus({preventScroll:true});
    if(where==="reset")el("reset").focus();
    locate();
  }
  function renderTop(where){
    const rows=subset();
    const rounds=[1,2].map(n=>button("第 "+n+" 轮",()=>{round=n;renderTop("round");},n===round));
    el("rounds").replaceChildren(...rounds);
    const tabs=Object.keys(groups).map(k=>{
      const size=new Set(rows.filter(r=>category(r)===k).map(r=>r.id)).size;
      return button(groups[k]+" "+size,()=>{
        group=k;selected=k==="original"?"U09":null;slot=0;arm="split";
        el("search").value=el("filter").value="";
        renderTop("group");
      },k===group);
    });
    el("groups").replaceChildren(...tabs);
    summary();draw(where);
    if(where==="round")rounds[round-1].focus({preventScroll:true});
    if(where==="group")tabs[Object.keys(groups).indexOf(group)].focus({preventScroll:true});
  }
  el("reset").onclick=reset;
  el("filter").onchange=()=>draw("filter");
  el("search").oninput=()=>draw("search");
  el("seals").replaceChildren(...[["协议",data.protocol],["首批",data.seal]].map(([k,v])=>{
    const line=node("p","",k+" SHA-256　");
    line.append(node("code","",v));
    return line;
  }));
  window.addEventListener("resize",locate);
  renderTop();
})();
