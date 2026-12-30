"""双屏条件引导。复用手册页的查询、核验、SSE 和原片显示。"""
from pathlib import Path

from . import markdown_page, qwen_page


_INTRO = """<span id="environment">本机实验</span></nav></header>
<main>
<h1>这套接法能同时带两台屏幕吗？</h1>
<p class="subtitle" id="hint">写下已知条件，补齐缺项后再查手册。只支持合成设备，请勿输入个人信息。
  <span>35 片合成手册 · BGE-M3 预编码 · Milvus Lite 混合检索 · BGE 重排 · 固定规划与模拟 HyDE</span>
</p>
<div class="grid">
<form class="panel" id="form" autocomplete="off">
  <label>你的双屏接法
    <textarea id="draft" rows="3" aria-describedby="scope" spellcheck="false"
      placeholder="例如，H1 经扩展坞同时接 S1 和 S2，1080p 能用吗？"></textarea>
  </label>
  <div class="examples"><small>填入示例</small>
    <button id="partial" type="button">待补条件</button>
    <button id="complete" type="button">完整接法</button>
    <button id="reversed" type="button">指定端口</button>
  </div>
  <p class="port-tip" id="scope">H1 经 D1、D2、D3 或 D5 同时接 S1（VGA）和 S2（HDMI），限 1080p，60 Hz 或 75 Hz。型号不清楚时可写“扩展坞”。</p>
  <button id="review" type="button">识别条件</button>
  <p id="notice" role="status"></p>
  <div class="supplements">
    <label id="dockField" hidden>扩展坞型号
      <select id="dock"><option value="">请选择</option>
        <option>D1</option><option>D2</option><option>D3</option><option>D5</option></select>
    </label>
    <label id="resolutionField" hidden>分辨率
      <select id="resolution"><option value="">请选择</option><option value="1080">1080p</option></select>
    </label>
    <label id="rateField" hidden>刷新率
      <select id="rate"><option value="">请选择</option>
        <option value="60">60 Hz</option><option value="75">75 Hz</option></select>
    </label>
  </div>
  <p id="question" aria-live="polite"></p>
"""

_STYLE = """
.supplements{display:flex;flex-wrap:wrap;gap:12px}
.supplements label{flex:1 1 104px;margin-top:12px}
.supplements label[hidden]{display:none}
#notice{overflow-wrap:anywhere}
#notice[data-tone="warn"]{padding-left:10px;border-left:3px solid #d39a51}
#question:not(:empty){margin-top:12px}
"""

_SCRIPT = """const questions=Object.freeze(JSON.parse(el('catalog').textContent));
const fields={dock:['D1','D2','D3','D5'],resolution:['1080'],rate:['60','75']};
const names={dock:'扩展坞型号',resolution:'分辨率',rate:'刷新率'};
const examples={partial:'H1 经扩展坞同时接 S1 和 S2，1080p 能用吗？',
  complete:'H1 经 D1 同时接 S1 和 S2，1080p@60Hz 能用吗？',
  reversed:'H1 通过 D5 同时连接 S2（HDMI）和 S1（VGA），1080p 75Hz 可行吗？'};
let revision=0, recognized;
function notice(message,tone=''){
  el('notice').textContent=message;
  el('notice').dataset.tone=tone;
}
function lockOptions(busy){
  for(const id of ['draft','review','stream',...Object.keys(examples),...Object.keys(fields)])
    el(id).disabled=busy;
}
function clearResult(){
  el('empty').hidden=false;
  el('asked').hidden=el('process').hidden=true;
  el('asked').textContent=el('summary').textContent=el('question').textContent='';
  el('steps').replaceChildren();
  el('evidence').replaceChildren();
  el('run').disabled=true;
}
function resetDraft(){
  revision++;
  recognized=undefined;
  clearResult();
  el('review').disabled=!el('draft').value.trim();
  for(const id of Object.keys(fields)){
    el(id+'Field').hidden=true;
    el(id).value='';
  }
  notice('识别后只需补充还不确定的条件。');
  showState('待识别');
}
function value(id){return recognized?.data[id] ?? el(id).value;}
function current(){
  if(!recognized || recognized.text!==el('draft').value ||
     !Object.keys(fields).every(id=>fields[id].includes(value(id)))) return null;
  return questions[value('dock')+(value('rate')==='60'?'-60':'')];
}
function refresh(){
  clearResult();
  if(!recognized || recognized.text!==el('draft').value) return resetDraft();
  const query=current();
  if(!query){
    const missing=Object.keys(fields).filter(id=>!fields[id].includes(value(id)));
    const known=[value('dock'),value('resolution') && '1080p',value('rate') && value('rate')+' Hz'].filter(Boolean);
    notice((known.length?'已确认 '+known.join('、')+'。':'')+'请补充'+missing.map(id=>names[id]).join('、')+'。','warn');
    return showState('待补充','warn');
  }
  el('question').textContent=query;
  el('run').disabled=false;
  notice('请确认 S1 接 VGA、S2 接 HDMI，以及下方的完整条件。');
  showState('待确认');
}
for(const [id,text] of Object.entries(examples)){
  el(id).addEventListener('click',()=>{
    if(el(id).disabled) return;
    el('draft').value=text;
    resetDraft();
    el('draft').focus();
  });
}
for(const id of Object.keys(fields)) el(id).addEventListener('change',refresh);
el('draft').addEventListener('input',resetDraft);
resetDraft();
el('review').addEventListener('click',async()=>{
  if(el('review').disabled) return;
  resetDraft();
  const ticket=revision, text=el('draft').value;
  if(!text.trim() || text.length>200) return notice('请输入 1 至 200 个字符。','warn');
  const fresh=()=>ticket===revision && text===el('draft').value;
  el('review').disabled=true;
  notice('正在识别条件…');
  try{
    const res=await fetch('/query/conditions',{
      method:'POST',headers:{'Content-Type':'text/plain;charset=UTF-8'},body:text,
      credentials:'omit',redirect:'error',signal:AbortSignal.timeout(8000)
    });
    if(!fresh()) return;
    if(res.status===422){
      showState('请修改','warn');
      return notice('暂时无法识别。请检查型号、接法和模式，或试试上方示例。','warn');
    }
    if(!res.ok) throw Error();
    const data=await res.json();
    if(!fresh()) return;
    if(!data || Object.keys(data).length!==3 ||
       !Object.entries(fields).every(([id,values])=>data[id]===null || values.includes(data[id]))) throw Error();
    recognized={text,data};
    for(const id of Object.keys(fields)) el(id+'Field').hidden=data[id]!==null;
    refresh();
  }catch(_){
    if(fresh()) notice('识别未完成，请稍后重试。','warn');
  }finally{
    if(ticket===revision) el('review').disabled=false;
  }
});

"""


def guide_page(root: Path, *, simulated=False) -> bytes:
    page = markdown_page.expected_manual_page(root).decode("utf8")
    page = qwen_page._section(page, "const questions =", "const stages =", _SCRIPT)
    for before, after in (
        (markdown_page._INTRO, _INTRO),
        ("<title>对照手册核验双屏接法", "<title>手写双屏接法"),
        ("</style>", qwen_page._ASK_STYLE + _STYLE + "</style>"),
        ('id="run" type="submit"', 'id="run" type="submit" disabled'),
        ("dock=selected(options)", "dock=value('dock')"),
        ("selected(rates)==='hz60'", "value('rate')==='60'"),
    ):
        if page.count(before) != 1:
            raise ValueError("invalid_guide_template")
        page = page.replace(before, after)
    page = page.replace("开始核验　→", "确认并核验　→")
    if simulated:
        page = page.replace("本机实验", "模拟检索").replace(
            "BGE-M3 预编码 · Milvus Lite 混合检索 · BGE 重排", "模拟向量、检索和重排 · 本机候选图")
    return page.encode("utf8")
