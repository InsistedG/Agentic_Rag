"""双频核验只替换工作台的选题部分，沿用原发布、来源与会话处理。"""
import json
from pathlib import Path

if __package__:
    from . import qwen_page as base
else:
    import qwen_page as base


_INTRO = """<span id="environment">本机实验</span></nav></header>
<main>
<h1>核对双屏刷新率</h1>
<p class="subtitle" id="hint">选定扩展坞后，试试切换刷新率，查看同一套设备在不同条件下的手册依据。
  <span>135 条合成手册原片 · BGE-M3 预编码 · Milvus Lite 混合检索 · BGE 实时重排 · 固定规划与模拟 HyDE</span>
</p>
<div class="grid">
<form class="panel" id="form" autocomplete="off">
  <fieldset>
    <legend>选择扩展坞或接口对比</legend>
    <small>主机 H1 → 扩展坞 → S1（VGA）与 S2（HDMI）</small>
    <div class="choices">
      <label><input type="radio" name="case" id="D1" checked>D1</label>
      <label><input type="radio" name="case" id="D2">D2</label>
      <label><input type="radio" name="case" id="D3">D3</label>
      <label><input type="radio" name="case" id="D5">D5</label>
      <label><input type="radio" name="case" id="compare">接口对比　A1 与 B2</label>
    </div>
  </fieldset>
  <fieldset id="rates">
    <legend>双屏刷新率 · 1080p</legend>
    <div class="choices">
      <label><input type="radio" name="rate" id="hz60">60 Hz</label>
      <label><input type="radio" name="rate" id="hz75" checked>75 Hz</label>
    </div>
  </fieldset>
  <small>本次问题</small>
  <p id="question" aria-live="polite"></p>
"""
_CHOICES = """const questions = Object.freeze(JSON.parse(el('catalog').textContent));
const options = ['D1','D2','D3','D5','compare'], rates = ['hz60','hz75'];
function selected(group){
  const ids=group.filter(id=>el(id).checked);
  return ids.length===1 ? ids[0] : null;
}
function current(){
  const dock=selected(options), rate=selected(rates);
  if(dock==='compare') return questions.compare;
  if(!dock || !rate) return null;
  return questions[dock+(rate==='hz60'?'-60':'')];
}
function lockOptions(busy){
  for(const id of options) el(id).disabled=busy;
  const compare=el('compare').checked;
  el('rates').hidden=compare;
  for(const id of rates) el(id).disabled=busy || compare;
  el('stream').disabled=busy;
}
function choose(group,id){
  if(el('run').disabled || el(id).disabled) return;
  for(const key of group) el(key).checked=key===id;
  lockOptions(false);
  el('question').textContent=current() || '';
  el('empty').hidden=false;
  el('asked').hidden=el('process').hidden=true;
  el('asked').textContent=el('summary').textContent='';
  el('steps').replaceChildren();
  el('evidence').replaceChildren();
  showState('待核验');
}
for(const group of [options,rates]){
  for(const id of group) el(id).addEventListener('change',()=>choose(group,id));
}
el('hz60').checked=false;
el('hz75').checked=true;
choose(options,'D1');

"""
_SUBMIT = """  const query=current();
  if(!query || el('run').disabled || el('question').textContent!==query) return;
  lockOptions(true);
"""


def expected_scoped_page(root: Path) -> bytes:
    page = base.expected_qwen_page(root).decode("utf-8")
    # 只读归属检查不应加载候选服务。TEST-354 逐题比对实际 mode_cases。
    questions = dict(base._QUESTIONS)
    for key in ("D1", "D2", "D3", "D5"):
        questions[f"{key}-60"] = questions[key].replace("75Hz", "60Hz")
    for before, after in (
        ("<title>本机 Qwen 设备核验", "<title>核对双屏刷新率"),
        (base._INTRO, _INTRO),
        (json.dumps(base._QUESTIONS, ensure_ascii=False), json.dumps(questions, ensure_ascii=False)),
        (base._CHOICES, _CHOICES),
        (base._SUBMIT, _SUBMIT),
        ("</style>", "#rates .choices{grid-template-columns:1fr 1fr}"
                     "#rates label:last-child{grid-column:auto}</style>"),
    ):
        if page.count(before) != 1:
            raise ValueError("invalid_scoped_template")
        page = page.replace(before, after)
    return page.encode("utf-8")
