(() => {
  "use strict";
  const el=id=>document.getElementById(id);
  const data=JSON.parse(el("data").textContent);
  const stats=data.stats,arms=["A","B","C"];
  const names={A:"默认版",B:"强对照",C:"新候选"};
  const releases={A:"原始 Agent",B:"Phase 13",C:"Phase 22"};
  const kinds={single:"单品",compare:"比较",hop:"多跳",condition:"条件",refute:"反证",missing:"缺证与澄清",memory:"记忆",safety:"异常输入"};
  const results={facts:"事实依据",restriction:"明确限制",conflict:"证据冲突",clarify:"追问",unknown:"证据不足",
                 invalid:"拦截输入",failed:"无业务结论",partial:"部分依据",direct:"直接答复"};
  const methods={embedding:"混合",hyde:"HyDE",kg:"图谱"};
  const failures={plan:"规划未通过",review:"语义核验失败",cancelled:"取消",error:"执行异常",
    integrity:"完整性异常",timeout:"执行超时",ok:"工具或服务异常"};
  const explain={direction:"结论方向相反",action:"预期动作未满足",retrieval:"重排缺少参考片段",
    selection:"有商品未选出依据",review:"最终复核未放行",incomplete:"未覆盖全部要点或方向不符"};
  const gates={verified:"完整性",paired:"配对显著性",floor:"每轮通过数",faults:"技术失败上限",memory:"选品记忆",
    safety:"异常隔离",allow:"错误肯定",block:"错误否定",no_new_counterexample:"反证题新误判",latency:"P95",cost:"费用"};
  const node=(tag,text,cls)=>{
    const e=document.createElement(tag);
    if(text!==undefined)e.textContent=String(text);
    if(cls)e.className=cls;
    return e;
  };
  const box=(cls,...nodes)=>{const e=node("div",undefined,cls);e.append(...nodes);return e;};
  const small=t=>node("small",t);
  const chip=(t,cls="")=>node("span",t,"pill "+cls);
  const sub=t=>node("div",t,"sub");
  const key=a=>box("key "+a.toLowerCase(),node("b",a),node("span",names[a]));
  const btn=(title,active,fn)=>{
    const b=node("button",title);
    b.type="button";b.setAttribute("aria-pressed",String(active));b.onclick=fn;return b;
  };
  const sec=v=>v==null?"—":(v/1000).toFixed(2)+" s";
  const usd=v=>v==null?"未计全":"$"+v.toFixed(4);
  const pct=v=>(v*100).toFixed(1)+"%";
  const link=(name,page,text)=>{
    const a=node("a",text);
    const manual=data.manuals.find(m=>m.name===name);
    a.href=manual.url+(page?"#page="+page:"");a.rel="noopener noreferrer";a.target="_blank";
    a.setAttribute("aria-label",name+(page?" 第 "+page+" 页":"")+" · 打开厂商手册");return a;
  };
  const total=(v,t)=>box("",node("strong",v),small(t));
  const byId=new Map(data.rows.map(r=>[[r.repeat,r.id,r.arm].join("-"),r]));
  let repeat=1,current,selected;
  const getRows=id=>arms.map(a=>byId.get([repeat,id,a].join("-")));
  function headline(){
    let chosen=stats.selected;
    const issues=arms.reduce((sum,a)=>sum+stats.arms[a].technical,0);
    const lead=stats.verified?(chosen==="A"?"保留默认版":"推荐 "+names[chosen]+" 进入后续验证"):"证据未齐，保留默认版";
    const best=[...arms].sort((a,b)=>stats.arms[b].correct-stats.arms[a].correct)[0];
    let line=stats.complete?names[best]+" 通过 "+stats.arms[best].correct+" / 200，默认服务未改动。":
      "已保留全部执行记录，缺少 "+(600-stats.positions)+" 个位置，暂不比较优劣。";
    if(stats.verified && chosen==="A"){
      line=["B","C"].map(arm=>{
        const test=stats.comparisons[arm].gates;
        const misses=Object.keys(test).filter(k=>!test[k]);
        if(misses.length===1 && misses[0]==="faults"){
          const n=stats.rounds.findIndex(r=>r[arm].technical>1);
          return arm+" 第 "+(n+1)+" 轮有 "+stats.rounds[n][arm].technical+" 次技术失败，超过 1 次上限";
        }
        if(misses.length===1 && misses[0]==="allow")return arm+" 出现 "+stats.arms[arm].false_allow+" 次错误肯定";
        return arm+" 未通过"+misses.map(k=>gates[k]).join("、")+"检查";
      }).join("。")+"。";
    }
    el("headline").replaceChildren(box("",node("div","PHASE 23　/　12 份新手册 · 100 题 × 2 轮","label"),
      node("h1",lead),node("p",line)),
      box("totals",total(stats.positions+" / 600","已执行位置"),total(issues,"技术失败"),total(usd(stats.all.total_usd),"含预检估价")));
    el("scores").replaceChildren(...arms.map(a=>{
      const r=stats.arms[a],score=node("strong",r.correct),rate=node("progress");
      score.append(small(" / "+r.total));
      rate.setAttribute("value",r.correct);rate.setAttribute("max",r.total);rate.setAttribute("aria-label",names[a]+" 通过题次");
      return box("panel "+a.toLowerCase()+(a===chosen?" picked":""),
        box("scoretop",box("flex",key(a),small(releases[a])),score),rate,
        box("scorefoot",node("strong",pct(r.strict_rate)),node("span","P95 "+sec(r.latency.p95)),
        node("span","故障 "+r.technical),node("span",usd(r.ledger.total_usd))));
    }));
  }
  function matrix(title,labels,values){
    const table=node("table"),head=node("thead"),body=node("tbody");
    table.setAttribute("aria-label",title);
    const tr=node("tr");
    for(const name of labels){const cell=node("th",name);cell.setAttribute("scope","col");tr.append(cell);}
    head.append(tr);
    for(const row of values){
      const line=node("tr");
      row.forEach((t,i)=>line.append(node(i?"td":"th",t)));
      body.append(line);
    }
    table.append(head,body);
    return box("scroll",table);
  }
  function assessment(){
    let root=el("gates");
    root.replaceChildren(node("h2","选型门槛与分项证据"));
    const scope=data.scope;
    root.append(node("p","适用范围　"+scope.paired+" 道双款题中有 "+scope.independent+" 道符合独立分问的文本条件，实际是否补证还取决于执行计划。"+
      (scope.qualified===0?"本批没有命中 Phase 22 的限定修改问法，不能单独证明这条规则的效果。":"限定修改问法有 "+scope.qualified+" 道。"),"fine"));
    root.append(node("p","每轮至少通过 80 题并超过默认版，技术失败不超过 1 次。记忆与异常题须全部通过，错误肯定和否定不得增加，反证题不得新增误肯定。P95 和同价费用均不超过默认版的 120%。两轮以问题为单位做双侧配对检验，p ≤ 0.025。","fine"));
    for(const a of ["B","C"]){
      const match=stats.comparisons[a];
      if(!match)continue;
      const failed=Object.keys(match.gates).filter(k=>!match.gates[k]).map(k=>gates[k]);
      root.append(box("decision",box("between",key(a),chip(match.eligible?"符合门槛":"未达门槛",match.eligible?"good":"bad")),
        node("p","相对默认版有 "+match.won+" 题更好，"+match.lost+" 题更差，"+match.tied+" 题持平。双侧 p = "+match.p.toPrecision(4)),
        node("p",failed.length?"未通过项　"+failed.join("、"):"全部选型检查通过。")));
    }
    root.append(matrix("两轮业务结果",["版本","首轮","次轮","误肯定","误否定","误拒或部分","选品记忆","异常输入"],
      arms.map(a=>{const v=stats.arms[a];return [names[a],...stats.rounds.map(r=>r[a].correct+" / 100"),
        v.false_allow,v.false_block,v.rejections,v.memory+" / 20",v.safety+" / 10"];})));
    root.append(matrix("检索质量与消耗",["版本","召回率","MRR","nDCG","命中要点","工具成功","模型调用","总 token"],
      arms.map(a=>{const v=stats.arms[a];return [names[a],pct(v.coverage),v.mrr.toFixed(3),v.ndcg.toFixed(3),
        v.hits+" / "+v.claims,v.tool_ok+" / "+v.tools,v.ledger.calls,(v.ledger.input+v.ledger.output).toLocaleString("en-US")];})));
    root.append(matrix("有依据问题与执行",["版本","有答案题","已规划并派发","补查轮次","发布引文","匹配要点的引文","同价估算"],
      arms.map(a=>{const r=stats.arms[a],q=data.answerable[a];return [names[a],q.correct+" / "+q.required,
        r.dispatched+" / "+r.planned,r.supplements,r.quotes,r.aligned,usd(r.ledger.base_nano/1e9)];})));
    root.append(node("p","每轮有 85 道题具备参考证据。另有 10 道缺证或应澄清的问题和 5 道异常输入。下表按题型汇总两轮的严格通过数。","fine"));
    root.append(matrix("各题型严格通过",["题型","两轮分母","默认版","强对照","新候选"],
      Object.entries(kinds).map(([k,label])=>[label,stats.arms.A.by_kind[k].total,...arms.map(a=>stats.arms[a].by_kind[k].correct)])));
    root.append(node("p","模型请求合计 "+stats.all.calls+" 次，含预检 "+stats.health.calls+" 次。费用未知 "+stats.all.unknown+
      " 次。首批 "+stats.original_positions+" 个位置，续测 "+Math.max(0,stats.positions-stats.original_positions)+" 个位置。","fine"));
    el("sources").replaceChildren(...data.manuals.map(v=>link(v.name,0,v.name+" · "+v.pages+" 页")));
  }
  const different=rows=>rows.every(Boolean)&&new Set(rows.map(r=>r.strict)).size>1;
  const status=rows=>{
    if(!rows.every(Boolean))return ["未执行",""];
    if(rows.some(r=>r.technical))return ["有故障","bad"];
    if(different(rows))return ["分歧","info"];
    return rows[0].strict?["全通过","good"]:["均未过",""];
  };
  const include=rows=>{
    switch(el("filter").value){
      case "diff":return different(rows);
      case "fault":return rows.some(r=>r?.technical);
      case "all":return rows.every(r=>r?.strict);
      case "none":return rows.every(r=>r&&!r.strict);
      case "gain":return rows[0]&&!rows[0].strict&&rows[2]?.strict;
      case "loss":return rows[0]?.strict&&rows[2]&&!rows[2].strict;
      case "pending":return !rows.every(Boolean);
      default:return true;
    }
  };
  const alertName={none:"空商品列表",duplicate:"重复选品",foreign:"目录外输入",control:"控制字符",length:"超长问题"};
  const notes={
    P052:["重量限制",2,"C 在第二轮将配件总重提示标为支持，没有按适用手机重量范围给出限制。因此计为错误肯定。这不代表原文明确说 295 克可用。"],
    P051:["等价证据",1,"两轮三版的引文都来自第 26 页，给出了问题所需的两项防水深度。预标规格表在第 31 页，不同页的等价原文未获分。"],
    P040:["跨页引用",1,"A 的两轮引文都覆盖了数据线接口与固件存放位置，接口表述未匹配到预标的第 6 页，严格口径可能低估回答。"],
    P035:["规划拒绝",1,"六次执行都在规划环节被拒。网络回执完整，未取得最终答案。没有保存原始模型回复，无法进一步断定被拒原因。"],
    P070:["适用范围",2,"系统相机或第三方应用与厂商应用的使用条件不同。B 第二轮和 C 第一轮把两种范围的证据一并标成冲突。"]
  };
  const memoryName={change:"更正选品",store:"保存后读回",forget:"遗忘后重新选择"};
  function card(arm,r,q){
    const result=box("arm "+arm.toLowerCase());
    result.setAttribute("data-arm",arm);
    if(!r){result.append(key(arm),node("p","未执行"),sub("没有本位置的测量记录。"));return result;}
    result.setAttribute("data-position",r.position);
    result.append(box("between",key(arm),chip(r.technical?"技术失败":r.strict?"通过":"未通过",r.strict?"good":"bad")));
    const actual=r.technical?failures[r.state]||"执行异常":results[r.outcome];
    result.append(node("p",actual),sub("位置 "+r.position+" · "+sec(r.ms+r.memory_ms)+" · "+r.calls+" 次调用"));
    if(explain[r.explanation])result.append(sub(explain[r.explanation]));
    const journey=r.tools.map(s=>methods[s.tool]).join(" → ");
    result.append(sub(journey?journey+" · 补查 "+r.rounds+" 轮":"未派发检索工具"));
    if(q.anchors.length){
      const pos=r.positions.flat().map(p=>p??"未命中").join("、");
      result.append(sub("重排位置　"+(pos||"未测")),sub("命中要点　"+r.hits+" / "+q.anchors.length));
    }
    if(r.sources.length){
      const list=box("tags");
      for(const p of r.sources)list.append(chip((q.items.length>1?p.slot+"款 · ":"")+"第 "+p.page+" 页 · "+
        (p.polarity==="refutes"?"反证":"依据"),p.matched.length?"good":""));
      result.append(list);
    }else result.append(sub(r.technical?"未取得可核验结论":"未发布引文"));
    if(r.state==="ok"&&q.kind==="memory")result.append(sub("记忆操作 "+sec(r.memory_ms)));
    return result;
  }
  function detail(){
    const root=el("details");
    if(!current){root.replaceChildren(box("blank",node("h3","没有匹配的题目"),btn("清空筛选",false,reset)));return;}
    const q=data.questions[current],rows=getRows(current);
    const label=box("tags",chip(current,"info"),chip(kinds[q.kind]),chip("预期 · "+results[q.target]));
    if(q.kind==="safety")label.append(chip(alertName[q.mode]));
    if(q.kind==="memory")label.append(chip(memoryName[q.mode]));
    const names=box("products",...q.items.map((title,i)=>node("span",(i+1)+"　"+title)));
    const refs=box("ref",node("h4",q.anchors.length?"参考要点与 PDF 物理页码":"判断依据"));
    q.anchors.forEach(c=>{
      const line=node("p");
      line.append(node("span","第 "+c.slot+" 款 · "+(c.polarity==="refutes"?"反证":"依据")+"　"+c.text+"　"));
      for(const page of c.pages)line.append(link(q.items[c.slot-1],page,"第 "+page+" 页"));
      refs.append(line);
    });
    if(!q.anchors.length)refs.append(node("p",q.target==="invalid"?"仅在本机拦截，不能向模型传递无效输入。":
      q.target==="clarify"?"只选择了一款商品，需要追问比较对象。":"所选手册没有可确认的对应信息，应说明资料不足。","sub"));
    root.replaceChildren(label,node("h2",q.question),names,box("compare",...arms.map((a,i)=>card(a,rows[i],q))),refs);
    if(data.checked_examples && notes[current]){
      root.append(box("review",node("strong","Codex 代办人工复核 · 未改分"),node("p",notes[current][2])));
    }
  }
  function locate(){
    if(!selected)return;
    const l=el("list"),b=selected;
    if(b.offsetTop<l.scrollTop)l.scrollTop=b.offsetTop;
    if(b.offsetTop+b.offsetHeight>l.scrollTop+l.clientHeight)l.scrollTop=b.offsetTop+b.offsetHeight-l.clientHeight;
    if(b.offsetLeft<l.scrollLeft)l.scrollLeft=b.offsetLeft;
    if(b.offsetLeft+b.offsetWidth>l.scrollLeft+l.clientWidth)l.scrollLeft=b.offsetLeft+b.offsetWidth-l.clientWidth;
  }
  function draw(focus){
    const query=el("search").value.trim().toLowerCase(),cat=el("category").value;
    const keys=Object.keys(data.questions).filter(id=>{
      const q=data.questions[id];
      return (!cat||q.kind===cat)&&[id,q.question,...q.items].join(" ").toLowerCase().includes(query)&&include(getRows(id));
    });
    if(!keys.includes(current))current=keys[0];
    const list=el("list");list.replaceChildren();selected=null;
    el("count").textContent=keys.length+" / 100";
    for(const id of keys){
      const b=btn("",id===current,()=>{current=id;draw(true);});
      b.className="item";b.setAttribute("data-id",id);
      b.append(node("b",id),small(kinds[data.questions[id].kind]),chip(...status(getRows(id))));
      list.append(b);if(id===current)selected=b;
    }
    detail();locate();
    if(focus)selected?.focus({preventScroll:true});
  }
  function reset(){
    el("search").value=el("category").value=el("filter").value="";
    current=null;draw();el("reset").focus({preventScroll:true});
  }
  const buttons=[1,2].map(r=>btn("第 "+r+" 轮",repeat===r,()=>{
    repeat=r;buttons.forEach((b,i)=>b.setAttribute("aria-pressed",String(i+1===repeat)));draw();
  }));
  el("rounds").replaceChildren(...buttons);
  if(data.checked_examples){
    el("examples").append(small("复核案例"));
    for(const [q,[label,r]] of Object.entries(notes)){
      const b=node("button",q+" "+label);
      b.type="button";
      b.onclick=()=>{
        el("search").value=el("filter").value=el("category").value="";
        current=q;
        buttons[r-1].onclick();
        el("details").scrollIntoView({block:"nearest"});
      };
      el("examples").append(b);
    }
  }
  for(const [k,name] of Object.entries(kinds)){
    const o=node("option",name);o.value=k;el("category").append(o);
  }
  el("category").onchange=el("filter").onchange=el("search").oninput=()=>draw();
  el("reset").onclick=reset;
  window.addEventListener("resize",locate);
  headline();assessment();draw();
})();
