"""独立手册页。只嵌入由本次实验的 Markdown 切片器生成的公开合成资料。"""
import json
from pathlib import Path

from . import bge_markdown as lab, scoped_page


_INTRO = """<span id="environment">本机实验</span></nav></header>
<main>
<h1>对照手册核验双屏接法</h1>
<p class="subtitle" id="hint">选择扩展坞和刷新率。核验后展开手册原文，查看高亮句和相邻条件。
  <span>35 条合成手册原片 · BGE-M3 预编码 · Milvus Lite 混合检索 · BGE 重排 · 固定规划与模拟 HyDE</span>
</p>
<div class="grid">
<form class="panel" id="form" autocomplete="off">
  <fieldset>
    <legend>扩展坞型号</legend>
    <small>主机 H1 → 扩展坞 → S1（VGA）与 S2（HDMI）</small>
    <div class="choices">
      <label><input type="radio" name="case" id="D1" checked>D1</label>
      <label><input type="radio" name="case" id="D2">D2</label>
      <label><input type="radio" name="case" id="D3">D3</label>
      <label><input type="radio" name="case" id="D5">D5</label>
    </div>
  </fieldset>
""" + scoped_page._INTRO[scoped_page._INTRO.index('  <fieldset id="rates">'):]


_STYLE = """
.choices label:last-child{grid-column:auto}
#evidence details{margin:9px 0 0;border:none;padding:0}
#evidence summary{color:var(--green);font-weight:600;width:fit-content;padding:4px 0}
#evidence summary:hover{text-decoration:underline}
.original{white-space:pre-wrap;border-left:3px solid #81bdad;background:#f3f8f6;margin:6px 0;
  padding:12px 14px;color:#435f5e;border-radius:0 8px 8px 0;line-height:1.85}
.quoted{background:#ffe69b;color:#432d00;padding:2px 0;font-weight:600}
"""
_READER = r"""
// 仅适用于这套公开合成资料。先核对本轮全组引文，再创建任何可见卡片。
function matchesManuals(lines,refs,labels){
  const query=current(), dock=selected(options);
  if(!query || !labels || el('asked').textContent!==query || el('question').textContent!==query) return false;
  const mode=selected(rates)==='hz60'?'1080p 60Hz':'1080p 75Hz';
  const targets=new Map([['H1','双路输出'],[dock,'HDMI 与 VGA 同时输出'],['S1','VGA 输入'],['S2','HDMI 输入']]);
  const expected=new Set();
  for(const [item,attribute] of targets){
    let found=false;
    for(const [id,doc] of manuals){
      if(doc.item!==item) continue;
      for(const text of doc.content.split('\n')){
        if(!text.startsWith(item+' 在 '+mode+' 下')) continue;
        expected.add(text+'〔'+item+' · 原片 '+id+'〕');
        found=true;
      }
    }
    if(!found) expected.add(item+' 的'+attribute+'（'+mode+'）未找到适用依据。');
  }
  for(const [i,line] of lines.entries()){
    const ref=refs[i];
    if(!expected.delete(line) || (ref && labels.get(ref[3])!=='首轮 · 向量检索')) return false;
  }
  return expected.size===0;
}

function excerpt(ref){
  const [,text,item,id]=ref;
  const doc=manuals.get(id);
  const start=doc.content.indexOf(text);
  const details=document.createElement('details');
  const label=document.createElement('summary');
  label.textContent='查看 '+item+' 手册原文';
  const body=document.createElement('div');
  body.className='original';
  const mark=document.createElement('mark');
  mark.className='quoted';
  mark.textContent=text;
  body.append(doc.content.slice(0,start),mark,doc.content.slice(start+text.length));
  details.append(label,body);
  return details;
}
"""


def expected_manual_page(root: Path) -> bytes:
    page = scoped_page.expected_scoped_page(root).decode("utf8")
    questions = {k: q.question for k, q in lab.questions().items()}
    old = {k: v for k, v in questions.items() if not k.endswith("-60")}
    old["compare"] = "对比 A1 和 B2 的接口"
    old.update({k: v for k, v in questions.items() if k.endswith("-60")})
    docs = [[d["chunk_id"], {"item": d["item_name"], "content": d["content"]}] for d in lab.corpus()]
    serialized = json.dumps(docs, ensure_ascii=False).replace("<", "\\u003c")
    for before, after in (
        ("<title>核对双屏刷新率", "<title>对照手册核验双屏接法"),
        (scoped_page._INTRO, _INTRO),
        (json.dumps(old, ensure_ascii=False), json.dumps(questions, ensure_ascii=False)),
        ("'D5','compare'", "'D5'"),
        ("  if(dock==='compare') return questions.compare;\n", ""),
        ("  const compare=el('compare').checked;\n  el('rates').hidden=compare;\n", ""),
        ("disabled=busy || compare;", "disabled=busy;"),
        ("</style>", _STYLE + "</style>"),
        ("function publish(data){", f"const manuals=new Map({serialized});\n" + _READER + "function publish(data){"),
        ("  progress(data.done_list,[]);",
         "  if(!matchesManuals(lines,refs,labels)) return false;\n  progress(data.done_list,[]);"),
        ("        row.append(origin);", "        row.append(origin,excerpt(ref));"),
    ):
        if page.count(before) != 1:
            raise ValueError("invalid_manual_template")
        page = page.replace(before, after)
    return page.encode("utf8")
