"""独立工作台页面。检查进程只需标准库，题目与 bge_cases.cases 的一致性由 TEST-335 核对。"""
from hashlib import sha256
import json
from pathlib import Path


# 锁定已审查的原模板，避免新增提交入口或改动发布规则后仍套用旧的局部替换。
# 使用 read_text 统一换行，跨 Windows 检出方式复用。变更模板时需重审替换位置并复跑 TEST-335。
_TEMPLATE_SHA256 = "c4328d4e867f9465b7175a7de71f99651ec58748bbdcde69f583a625e954649c"
_QUESTIONS = {
    **{d: f"H1 通过 {d} 同时连接 S1 和 S2，1080p 75Hz 可行吗？" for d in ("D1", "D2", "D3", "D5")},
    "compare": "对比 A1 和 B2 的接口",
}
_STYLE = """
fieldset{border:0;padding:0;margin:0;min-width:0}
legend{padding:0;font-size:18px;font-weight:650;margin-bottom:14px}
.choices{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;margin:7px 0 18px}
.choices label{display:flex;align-items:center;justify-content:center;gap:7px;padding:10px 0;
  border:1px solid #bdcdcb;border-radius:9px;cursor:pointer;min-height:46px}
.choices input{margin:0}
.choices label:hover{border-color:var(--green)}
.choices label:has(:checked){background:#e6f5ef;border-color:var(--green);color:var(--green)}
.choices label:has(:disabled){cursor:wait}
.choices label:last-child{grid-column:1/-1}
#question{font-size:17px;font-weight:600;background:#f2f7f5;border-radius:9px;
  padding:14px 16px;margin-top:7px;overflow-wrap:anywhere}
@media(max-width:375px){.choices{grid-template-columns:repeat(2,minmax(0,1fr))}}
"""
_INTRO = """<span id="environment">本机实验</span></nav></header>
<main>
<h1>设备核验</h1>
<p class="subtitle" id="hint">从五个问题中选一个。提交后，本机 Qwen 规划检索步骤，Milvus Lite 执行混合检索，BGE 实时重排。
  <span>BGE-M3 已预编码合成手册和查询。补查时使用模拟的 HyDE 文本。</span>
</p>
<div class="grid">
<form class="panel" id="form" autocomplete="off">
  <fieldset>
    <legend>选择核验问题</legend>
    <small>双屏接法 · 选择扩展坞型号</small>
    <div class="choices">
      <label><input type="radio" name="case" id="D1" checked>D1</label>
      <label><input type="radio" name="case" id="D2">D2</label>
      <label><input type="radio" name="case" id="D3">D3</label>
      <label><input type="radio" name="case" id="D5">D5</label>
      <label><input type="radio" name="case" id="compare">接口对比　A1 与 B2</label>
    </div>
  </fieldset>
  <small>本次问题</small>
  <p id="question" aria-live="polite"></p>
"""
_CHOICES = """const questions = Object.freeze(JSON.parse(el('catalog').textContent));
const options = Object.keys(questions);
function choose(id){
  if(el('run').disabled) return;
  for(const key of options) el(key).checked = key === id;
  el('question').textContent = questions[id];
  el('empty').hidden = false;
  el('asked').hidden = el('process').hidden = true;
  el('asked').textContent = el('summary').textContent = '';
  el('steps').replaceChildren();
  el('evidence').replaceChildren();
  showState('待核验');
}
for(const id of options) el(id).addEventListener('change',()=>choose(id));
choose('D1');

function lockOptions(busy){
  for(const id of options) el(id).disabled = busy;
  el('stream').disabled = busy;
}

"""
_SUBMIT = """  const selected = options.filter(id=>el(id).checked);
  if(selected.length !== 1 || el('run').disabled) return;
  const query = questions[selected[0]];
  if(el('question').textContent !== query) return;
  lockOptions(true);
"""


def _section(page, start, stop, replacement):
    return page[:page.index(start)] + replacement + page[page.index(stop):]


def expected_qwen_page(root: Path) -> bytes:
    page = (root / "knowledge/api/agent_workbench.html").read_text(encoding="utf-8")
    if sha256(page.encode("utf-8")).hexdigest() != _TEMPLATE_SHA256:
        raise ValueError("invalid_workbench_template")
    page = page.replace("<title>设备核验", "<title>本机 Qwen 设备核验")
    page = page.replace("</style>", _STYLE + "</style>")
    page = _section(page, '<span id="environment">', '  <div class="actions">', _INTRO)
    page = page.replace("先选设备，再查手册", "提交后查看手册依据")
    page = page.replace("目录只列出能查询的组合。提交后可查看结论、适用条件和对应的手册原片。",
                        "核验完成后，这里将显示结论、适用条件和对应的手册原片。")
    page = page.replace("__WORKBENCH_DATA__", json.dumps(_QUESTIONS, ensure_ascii=False))
    page = _section(page, "const {interfaces,", "const stages =", _CHOICES)
    page = _section(page, "  // 控制字符保留", "  const stream =", _SUBMIT)
    page = page.replace("      el('run').disabled = false;",
                        "      lockOptions(false);\n      el('run').disabled = false;")
    page = page.replace("请检查问题内容，输入 1 至 2000 个字符后再提交。", "请刷新页面，重新选择题目后再提交。")
    return page.encode("utf-8")


_ASK_STYLE = """
#draft{min-height:100px}
.examples{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin:10px 0 16px}
.examples button{font-weight:500;padding:5px 11px;min-height:36px;border-radius:18px;
  background:#e9f5ef;color:var(--green);font-size:14px}
.examples button:hover{background:#d6eee3}
#review{width:100%;background:#16434a}
#review:hover{background:#102f35}
#notice{font-size:14px;color:var(--muted);margin-top:14px}
#notice[data-tone="warn"]{color:#984517}
#question:empty{display:none}
#run:disabled{cursor:default}
nav a{color:#bcf6de;margin-left:auto;font-size:14px}
"""
_ASK_INTRO = """<a href="/front/chat.html">切换到固定选题 →</a></nav></header>
<main>
<h1>核对双屏接法与设备接口</h1>
<p class="subtitle" id="hint">先识别你写的条件，确认后再查手册。仅支持五种合成场景，请勿输入个人信息。
  <span>本机 Qwen 规划检索步骤，Milvus Lite 查询合成手册，BGE 实时重排。补查使用模拟的 HyDE 文本。</span>
</p>
<div class="grid">
<form class="panel" id="form" autocomplete="off">
  <label>你的问题
    <textarea id="draft" rows="3" aria-describedby="scope" spellcheck="false"
      placeholder="例如，H1 经 D2 同时接 S1 和 S2，1080p@75Hz 能用吗？"></textarea>
  </label>
  <div class="examples"><small>填入示例</small>
    <button type="button" id="display">双屏接法</button>
    <button type="button" id="ports">接口对比</button>
  </div>
  <p class="port-tip" id="scope">双屏支持 H1 经 D1、D2、D3 或 D5 同时接 S1（VGA）与 S2（HDMI），限 1080p 75Hz。也可按 A1、B2 的顺序对比接口。</p>
  <button type="button" id="review">识别问题</button>
  <p id="notice" role="status"></p>
  <p id="question" aria-live="polite"></p>
"""
_ASK_SCRIPT = """const questions = Object.freeze(JSON.parse(el('catalog').textContent));
let revision=0, confirmed;
function notice(message,tone=''){
  el('notice').textContent=message;
  el('notice').dataset.tone=tone;
}
function resetDraft(){
  revision++;
  confirmed=undefined;
  el('run').disabled=true;
  el('review').disabled=!el('draft').value.trim();
  el('question').textContent='';
  el('empty').hidden=false;
  el('asked').hidden=el('process').hidden=true;
  el('asked').textContent=el('summary').textContent='';
  el('steps').replaceChildren();
  el('evidence').replaceChildren();
  notice('识别后，请核对这里显示的查询条件。');
  showState('待识别');
}
el('draft').addEventListener('input',resetDraft);
for(const [id,text] of [['display','H1 经 D2 同时接 S1 和 S2，1080p@75Hz 能用吗？'],
                        ['ports','A1 与 B2 的端口有什么不同？']]){
  el(id).addEventListener('click',()=>{
    if(el(id).disabled) return;
    el('draft').value=text;
    resetDraft();
    el('draft').focus();
  });
}
resetDraft();

function lockOptions(busy){
  for(const key of ['draft','display','ports','review','stream']) el(key).disabled=busy;
}

el('review').addEventListener('click',async()=>{
  if(el('review').disabled) return;
  resetDraft();
  const current=revision, text=el('draft').value;
  if(!text.trim() || text.length>200) return notice('请输入 1 至 200 个字符。','warn');
  el('review').disabled=true;
  notice('正在识别条件…');
  const fresh=()=>current===revision && el('draft').value===text;
  try{
    const res=await fetch('/query/resolve',{
      method:'POST',headers:{'Content-Type':'text/plain;charset=UTF-8'},body:text,
      credentials:'omit',redirect:'error',signal:AbortSignal.timeout(8000)
    });
    if(!fresh()) return;
    if(res.status===422){
      showState('请修改','warn');
      return notice('未匹配到支持的接法或接口对比。请检查型号、端口和 1080p 75Hz 条件，或填入示例。','warn');
    }
    if(!res.ok) throw Error();
    const data=await res.json();
    if(!fresh()) return;
    if(typeof data?.case!=='string' || Object.keys(data).length!==1 ||
       !Object.hasOwn(questions,data.case)) throw Error();
    const query=questions[data.case];
    confirmed={text,query};
    el('question').textContent=query;
    notice(data.case==='compare'?'将按 A1、B2 顺序核对接口。':'将按 S1 接 VGA、S2 接 HDMI 核验。');
    el('run').disabled=false;
    showState('待确认');
  }catch(_){
    if(fresh()) notice('识别未完成，请稍后重试。','warn');
  }finally{
    if(current===revision) el('review').disabled=false;
  }
});

"""
_ASK_SUBMIT = """  if(el('run').disabled || !confirmed) return;
  const {text,query}=confirmed;
  if(text!==el('draft').value || el('question').textContent!==query) return resetDraft();
  lockOptions(true);
"""


def expected_ask_page(root: Path) -> bytes:
    page = expected_qwen_page(root).decode("utf-8")
    page = page.replace("<title>本机 Qwen 设备核验", "<title>手写问题 · 本机 Qwen 设备核验")
    page = page.replace("</style>", _ASK_STYLE + "</style>")
    page = page.replace(_INTRO, _ASK_INTRO)
    page = page.replace('id="run" type="submit"', 'id="run" type="submit" disabled')
    page = page.replace("开始核验　→", "确认并核验　→")
    page = page.replace("请刷新页面，重新选择题目后再提交。", "请重新识别问题后再提交。")
    page = page.replace(_CHOICES, _ASK_SCRIPT).replace(_SUBMIT, _ASK_SUBMIT)
    return page.encode("utf-8")
