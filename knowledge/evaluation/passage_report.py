"""Phase 21 · 只读单文件报告。每次生成均按独立登记的摘要核查协议、原件和判定。"""
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path

from . import passage_benchmark as bench
from .clause_report import write


PROTOCOL="64283fd663f85b36eeda32db5de63d31a1aba3fcea3a09f28522ffebe65a7749"
SEAL="98196b56d57651d2374015c6a7337438771ca24ce0cb0a9c36276a4cb47d3a65"


def _series(slot):
    return dict(counts=slot["counts"],positions=slot["positions"])


def snapshot():
    if bench.check()!=PROTOCOL:
        raise ValueError("changed_protocol")
    rows,meta=bench.read(bench.ROOT/"run-1",SEAL)
    audit=bench.evaluate(rows,meta)
    if not audit["passed"] or not audit["eligible"]:
        raise ValueError("different_trial")
    safe=[]
    for r in rows:
        slots=[dict(base=_series(a),protected=_series(z),pairs=len(c["pairs"]),action=c["action"],input=c["input"])
               for a,z,c in zip(r["base"],r["protected"],r["changes"],strict=True)]
        safe.append(dict(id=r["id"],arm=r["arm"],position=r["position"],repeat=r["repeat"],
                         ms=r["ms"],extra_ms=r["extra_ms"],slots=slots))
    return dict(protocol=PROTOCOL,seal=SEAL,calls=meta["calls"],production=False,audit=audit,rows=safe)


_VIEW="""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; base-uri 'none'; form-action 'none'; connect-src 'none'; style-src 'sha256-%%STYLE%%'; script-src 'sha256-%%TOKEN%%'">
<title>补证前后 · 掌柜智库 21</title>
<style>
:root{color-scheme:light;--ink:#162e40;--dim:#53687a;--teal:#00695d;--tint:#e1f4ee;--edge:#d9e2e8;--rust:#974319;--sun:#fff0de}
*{box-sizing:border-box}
body{font:15px/1.55 "Segoe UI","Microsoft YaHei UI",sans-serif;color:var(--ink);background:#f4f7f9;margin:0;font-variant-numeric:tabular-nums}
header,main{max-width:1376px;margin:auto;padding:0 clamp(16px,4vw,60px)}
header,.brand,.bar,.row,.controls,.switch,.tabs,.option,.kpis,.chips,.evidence,.count,.title{display:flex;align-items:center;gap:12px}
header,.bar,.option,.title{justify-content:space-between}
header{padding-top:19px;padding-bottom:19px}
.brand{font-weight:700;font-size:18px}
.brand svg{background:#153b4a;border-radius:10px;padding:6px}
.crumb{font-size:13px;font-weight:500;color:var(--dim);padding-left:12px;border-left:1px solid #bdccd5}
h1,h2,h3,h4,p{margin:0}
h1{font-size:clamp(22px,2.35vw,34px);font-weight:650;letter-spacing:-.03em;line-height:1.34}
h2{font-size:23px;line-height:1.3}
h3{font-size:16px}
h4{font-size:14px}
small,.hint{font-size:13px;color:var(--dim)}
button,select,input{font:inherit;color:inherit;background:white;border:1px solid #c8d5de;border-radius:8px;padding:8px 11px;min-width:0;max-width:100%}
button,select,summary{cursor:pointer}
button,select{font-size:14px;white-space:nowrap}
button:hover,select:hover{border-color:#79a79e;background:#f2fbf9}
button:focus-visible,summary:focus-visible,input:focus-visible,select:focus-visible{outline:3px solid #3f8ad6;outline-offset:2px}
button:disabled,select:disabled{cursor:default;opacity:.65}
.switch{gap:2px;border-radius:10px;background:#e6edf1;padding:4px;flex-shrink:0}
.switch button{border:0;padding:6px 14px;background:transparent;color:var(--dim);font-weight:600}
.switch button[aria-pressed=true]{color:var(--teal);background:white;box-shadow:0 1px 4px #1736481b}
.hero{background:#153344;color:white;border-radius:16px;padding:24px 28px;display:grid;grid-template-columns:1.02fr 1.1fr;align-items:center;gap:20px}
.hero p,.hero small{color:#c1d7df;font-size:13px}
.hero p{margin-top:7px}
.status{font-size:13px;font-weight:600;color:#80dfc4;margin-bottom:6px}
.kpis{gap:0;justify-content:space-between}
.kpi{border-left:1px solid #416071;padding:0 0 0 clamp(13px,1.75vw,28px)}
.kpi strong{display:block;white-space:nowrap;font-size:clamp(21px,2.1vw,29px);line-height:1.3;margin:5px 0 3px;font-weight:650}
.kpi:nth-child(2) strong{color:#86e1c8}
.toolbar{margin:18px 0 14px}
.tabs{gap:3px}
.tabs button{background:transparent;border:1px solid transparent;color:var(--dim);font-weight:600}
.tabs button[aria-pressed=true]{background:white;color:var(--teal);border-color:var(--edge);box-shadow:0 1px 2px #1c44550c}
.controls{gap:8px}
.controls input{width:154px;font-size:14px}
.workspace{display:grid;grid-template-columns:240px minmax(0,1fr);gap:16px;align-items:start}
.card{background:white;border:1px solid var(--edge);border-radius:14px;padding:21px 23px;min-width:0;box-shadow:0 2px 3px #29475603}
aside.card{padding:17px 12px}
aside .bar{padding:0 7px 12px}
#list{max-height:433px;overflow:auto;position:relative;scrollbar-width:thin;padding:4px}
.option{border:1px solid transparent;padding:12px 10px;width:100%;background:white;margin-bottom:3px;gap:5px;text-align:left;font-size:15px}
.option[aria-pressed=true]{background:#eff9f6;border-color:#71ab9e;color:#00584e}
.pill{font-size:12px;padding:3px 8px;background:#edf2f5;color:#435c70;border-radius:6px;font-weight:500;white-space:nowrap}
.gain{background:var(--tint);color:var(--teal)}
.warn{background:var(--sun);color:var(--rust)}
#details{min-height:387px}
#details .row,.bar{flex-wrap:wrap}
.meta{display:flex;flex-wrap:wrap;gap:6px 16px;color:var(--dim);font-size:13px;margin-top:10px}
.inspect{margin:17px 0 0;padding-top:17px;border-top:1px solid var(--edge)}
.inspect .tabs button{padding:5px 12px;border-color:var(--edge)}
.inspect .tabs button[aria-pressed=true]{background:var(--teal);border-color:var(--teal);color:white}
.note{font-size:14px;font-weight:550;line-height:1.55}
.note.gain,.note.warn{background:none}
.pair{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin:14px 0 17px}
.measure{background:#f5f8fa;padding:14px 16px;border-radius:10px;border:1px solid #e5ecef}
.measure.positive{background:#eff9f6;border-color:#d2eee6}
.chips{gap:7px;flex-wrap:wrap}
.meter{width:100%;height:8px;display:block;appearance:none;border:0;overflow:hidden;border-radius:8px;background:#dfe7ec;margin:10px 0 12px}
.meter::-webkit-progress-bar{background:#dfe7ec}
.meter::-webkit-progress-value{background:#708aa1;border-radius:8px}
.positive .meter::-webkit-progress-value{background:#148777}
.meter::-moz-progress-bar{background:#708aa1;border-radius:8px}
.noinput{margin-top:8px;font-size:14px;color:var(--dim)}
table{width:100%;border-collapse:collapse;text-align:center;margin:10px 0 0;font-size:14px;table-layout:fixed}
th,td{padding:8px 3px;border-bottom:1px solid #e5ecef;vertical-align:middle}
th{font-weight:550;color:var(--dim)}
thead th{background:#f4f7f9;font-size:13px}
th:first-child{text-align:left;width:82px;padding-left:11px}
td{font-size:16px;font-weight:600}
td small{margin-left:2px;font-weight:400;font-size:12px}
td.gain,td.warn{border-bottom:1px solid white}
.blank{padding:48px 4px;text-align:center}
.blank button{margin-top:16px}
#matrix,details.card{margin-top:16px}
#matrix p,details p{font-size:14px;margin-top:12px;color:var(--dim);max-width:1020px}
.matrixrow{display:grid;grid-template-columns:1.2fr repeat(3,1fr);gap:8px;border-bottom:1px solid #e5ecef;padding:10px 0;font-size:14px}
.matrixrow span{text-align:right}
summary{font-weight:600}
details.card{margin-bottom:35px}
code{font-size:12px;overflow-wrap:anywhere}
@media(min-width:941px) and (max-height:800px){
 header{padding-top:12px;padding-bottom:12px}
 .hero{padding-top:16px;padding-bottom:16px}
 .toolbar{margin:12px 0}
 #details{padding-top:16px;padding-bottom:16px}
 .inspect{margin-top:12px;padding-top:12px}
 .pair{margin:12px 0}
 .measure{padding-top:11px;padding-bottom:11px}
 .meter{margin-top:7px;margin-bottom:9px}
 .meta{margin-top:7px}
}
@media(max-width:1090px){
 .workspace{grid-template-columns:203px minmax(0,1fr)}
 .hero{grid-template-columns:1fr 1.2fr;padding:21px}
 .card{padding:17px}
 .option{padding:10px 6px}
 .kpi{padding-left:12px}
 .toolbar{gap:10px}
}
@media(max-width:940px){
 .hero{grid-template-columns:1fr;gap:16px}
 .kpi{flex:1;padding-left:15px}
 .kpi:first-child{border:0;padding-left:0}
 .workspace{grid-template-columns:minmax(0,1fr);gap:10px}
 aside.card{padding:8px 10px}
 aside .bar{display:none}
 #list{display:flex;gap:6px;overflow-x:auto;max-height:none}
 .option{width:auto;min-width:max-content;gap:10px;padding:7px 11px;margin:0}
 .toolbar{margin:14px 0 9px}
}
@media(max-width:660px){
 header{padding-top:14px;padding-bottom:14px}
 .brand{font-size:16px;gap:7px}
 .brand svg{width:30px;height:30px}
 .crumb{display:none}
 .switch button{padding:6px 10px;font-size:13px}
 .hero{padding:17px 15px}
 .hero small,.hero p,.status{font-size:12px}
 .hero small{display:block}
 .hero p{line-height:1.65}
 .kpi{padding-left:9px}
 .kpi strong{font-size:19px}
 .controls,.toolbar .tabs{width:100%}
 .toolbar .tabs{justify-content:space-between}
 .toolbar button,.controls input,.controls select{font-size:13px}
 .tabs button{padding:6px 8px}
 .controls input{flex:1;width:90px}
 .controls select{max-width:40%}
 .card{padding:15px 13px}
 .pair{grid-template-columns:1fr;gap:8px;margin:12px 0}
 .measure{padding:11px 13px}
 .meter{margin:7px 0 9px;height:6px}
 .meta{gap:4px 10px;font-size:12px}
 .note{font-size:13px;text-wrap:balance}
 .title{gap:6px}
 .inspect{margin-top:11px;padding-top:12px}
 .inspect .bar{gap:8px}
 .pill{font-size:12px;padding:2px 6px}
 h2{font-size:19px}
 h3{font-size:15px}
 th:first-child{width:46px;padding-left:4px}
 td,th,thead th{font-size:12px;padding:7px 1px}
 td small{display:block;margin-left:0;font-size:11px}
 .matrixrow{grid-template-columns:1fr 1fr 1fr;font-size:12px;gap:5px}
 .matrixrow strong{grid-column:1/-1}
 .matrixrow span{text-align:left}
}
@media(max-width:410px){
 header,main{padding-left:11px;padding-right:11px}
 .kpi{padding-left:6px}
 .kpi strong{font-size:16px}
 .kpi small{font-size:11px}
 .toolbar .tabs button{padding:5px 4px}
 .switch button{padding:6px 8px}
 .title{flex-wrap:wrap}
 .headpill{display:none}
 #details{padding:12px 10px}
 .hero{padding:14px 12px}
 h1{font-size:20px}
 th:first-child{width:36px}
}
</style>
</head>
<body>
<header>
  <div class="brand"><svg width="34" height="34" aria-hidden="true" viewBox="0 0 32 32" fill="none" stroke="white" stroke-width="2" stroke-linejoin="round"><path d="M4 9 16 3 28 9 16 15Z M4 15 16 21 28 15 M4 21 16 27 28 21"/></svg>掌柜智库<span class="crumb">检索评测　/　Phase 21</span></div>
  <div class="switch" id="rounds" role="group" aria-label="实验轮次"></div>
</header>
<main>
  <section id="summary" class="hero" aria-label="本轮结果"></section>
  <div class="bar toolbar">
    <div class="tabs" id="groups" role="group" aria-label="题目类别"></div>
    <div class="controls">
      <input type="search" id="search" maxlength="32" placeholder="搜索题号" aria-label="搜索题号">
      <select id="filter" aria-label="筛选结果">
        <option value="">全部结果</option><option value="rescue">补回证据</option><option value="visible">补齐短语</option><option value="drop">排名后移</option><option value="same">排名不变</option>
      </select>
      <button id="reset" type="button">重置</button>
    </div>
  </div>
  <section class="workspace" aria-label="逐题核对">
    <aside class="card"><div class="bar"><h3>题目</h3><small id="count" aria-live="polite"></small></div><div id="list" aria-label="选择题目"></div></aside>
    <article class="card" id="details" aria-live="polite"></article>
  </section>
  <section class="card" id="matrix" aria-label="原题与变换对照"></section>
  <details class="card"><summary>评测口径与适用范围</summary>
    <p>同目录已见题，每轮包括 6 道独立双款原题、12 个语序或商品交换变换、22 道共用有参考题以及 8 道无金标题。双款题各做整问和分问，共用题只执行一次。两轮逆序，共 132 个检索位置。未发送生成请求。</p>
    <p>原始与保护后采用同一张融合表。辅助重排只提交经核验且与分问相关的原文行。每款最多 16 对，每次只提到首位或补回一个原片，原有归属片全部保留。单独评分的原句不直接发布。短语和整行的可见性由本机分词器按 512 token 上限复演，包含问题和特殊符号的开销。</p>
    <p>MRR 对重排位置取倒数再按款求均值，未保留计 0。普通和聚焦是并列窗口。两者都要求原片正确、同一句含目标短语。新增耗时的 P95 取每轮 36 个配对执行位置中的第 35 个升序样本，只计局部保护过程，未计独立分词复算。整段取证包含两份投影核对。</p>
    <p>本次使用固定查询，未验证动态计划、模型选证、语义复核、最终答案和端到端时延。达到内部验证条件，默认问答未切换。此报告未包含用户资料、手册原文和原始片号。</p>
    <div id="seals"></div>
  </details>
  <noscript>逐题对照需要在浏览器中启用 JavaScript。该文件可离线使用。</noscript>
</main>
<script id="data" type="application/json">%%DATA%%</script>
<script>%%SCRIPT%%</script>
</body>
</html>
"""


def render(data):
    script=Path(__file__).with_name("passage_view.js").read_text("utf8")
    style=_VIEW.split("<style>")[1].split("</style>")[0]
    view=_VIEW
    for key,source in (("%%STYLE%%",style),("%%TOKEN%%",script)):
        view=view.replace(key,b64encode(sha256(source.encode()).digest()).decode())
    packet=json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(",",":"))
    packet=packet.translate({ord(c):"\\u%04x"%ord(c) for c in "&<>\u2028\u2029"})
    return view.replace("%%SCRIPT%%",script).replace("%%DATA%%",packet)


if __name__=="__main__":
    print(write(bench.ROOT/"index.html",render(snapshot())))
