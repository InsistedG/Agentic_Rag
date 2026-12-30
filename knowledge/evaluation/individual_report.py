"""Phase 20 · 单文件只读检索报告。只显示从冻结记录独立复算的数量与位置。"""
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path

from . import individual_benchmark as bench
from .clause_report import write


SEAL = "465a1c31b842afa24686223ea1a0ad0a122670c6137c9534f5ce5420c12574e0"
PROTOCOL = "95c86e5a718d96eafb8e8c8548e330d48a433da770fdc19a4ca38287f13e9a6c"


def snapshot():
    if bench.check()!=PROTOCOL:
        raise ValueError("changed_protocol")
    rows,meta = bench.read(bench.ROOT/"run-1",SEAL)
    audit = bench.evaluate(rows,meta)
    if not audit["passed"] or audit["eligible"]:
        raise ValueError("different_trial")
    safe = []
    for row in rows:
        slots = [dict(counts=s["counts"],positions=s["positions"]) for s in row["slots"]]
        safe.append(dict(id=row["id"],arm=row["arm"],repeat=row["repeat"],
                         position=row["position"],ms=row["ms"],slots=slots))
    return dict(seal=SEAL,protocol=PROTOCOL,audit=audit,production=False,calls=meta["calls"],rows=safe)


_VIEW = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; base-uri 'none'; form-action 'none'; connect-src 'none'; style-src 'sha256-%%STYLE%%'; script-src 'sha256-%%TOKEN%%'">
<title>证据在哪一步消失？ · 掌柜智库 20</title>
<style>
:root{color-scheme:light;--ink:#152d3e;--dim:#496172;--accent:#00665f;--soft:#e2f3ee;--line:#dbe3e7;--alert:#9a4219;--warm:#ffefdf;--paper:white}
*{box-sizing:border-box}
body{margin:0;background:#f3f6f7;color:var(--ink);font:15px/1.55 "Segoe UI","Microsoft YaHei UI",sans-serif;-webkit-font-smoothing:antialiased}
header,main{margin:auto;max-width:1350px;padding:0 clamp(16px,4.1vw,64px)}
header,.flex,.between,.switch,.tabs,.brand,.pin,.crumb,.stats,.hint,.spot{display:flex;align-items:center;gap:12px}
header,.between{justify-content:space-between}
header{padding-top:22px;padding-bottom:22px}
.brand{font-weight:700;font-size:17px;gap:10px}
.logo{display:grid;place-items:center;border-radius:9px;width:34px;height:34px;background:#163849;color:white}
.crumb{border-left:1px solid #bacad1;padding-left:14px;font-size:13px;font-weight:400;color:var(--dim)}
h1,h2,h3,p{margin:0}
h1{font-size:clamp(23px,2.3vw,34px);letter-spacing:-.03em;line-height:1.3;margin:7px 0 10px}
h2{font-size:21px;letter-spacing:-.02em}
h3{font-size:15px}
button,input,select{font:inherit;color:inherit;border:1px solid #cbd8de;border-radius:8px;padding:8px 11px;background:white;min-width:0;max-width:100%}
button,summary,select{cursor:pointer}
button{font-size:14px;line-height:1.45;white-space:nowrap}
button:hover:not(:disabled){border-color:#5c978c;background:#f2fbf8}
button:disabled{opacity:.4;cursor:default}
:focus-visible{outline:3px solid #297cc0;outline-offset:2px}
small,.sub{font-size:13px;color:var(--dim)}
.num,.score,.cell,.timing,code{font-variant-numeric:tabular-nums}
.switch{background:#e3eaed;border-radius:10px;padding:4px;gap:2px}
.switch button{border:0;background:transparent;color:var(--dim);font-weight:600;padding:7px 15px}
.switch button[aria-pressed=true]{background:white;color:var(--accent);box-shadow:0 1px 5px #192d3f18}
.hero{border-radius:17px;background:#142f40;color:white;padding:25px 30px;display:grid;grid-template-columns:1.3fr 1fr;gap:30px;align-items:center}
.hero p,.hero small{color:#c7dce1;font-size:14px}
.hero .pin{color:#ffd3a3;font-size:13px;font-weight:700;gap:8px}
.pin::before{content:"";display:inline-block;width:8px;height:8px;background:#ffc18b;border-radius:2px}
.hero .stats{display:grid;grid-template-columns:repeat(2,1fr);gap:16px}
.stat{border-left:1px solid #436070;padding-left:21px}
.score{display:flex;align-items:center;gap:7px;white-space:nowrap;font-size:clamp(17px,1.82vw,25px);font-weight:650;margin:2px 0}
.score b{font-weight:650;color:#ffd3a3}
.score span{font-weight:400;color:#b4c7cf}
.stats .timing{grid-column:1/-1;margin:0;color:#c7dce1;border-top:1px solid #426170;padding-top:10px;font-size:13px}
.hero .timing strong{color:white}
.toolbar{gap:12px;padding:22px 0 14px;flex-wrap:wrap}
.tabs{gap:5px}
.tabs button{border-color:transparent;background:transparent;color:var(--dim);font-weight:600;padding:8px 13px}
.tabs button[aria-pressed=true]{background:#184d51;color:white}
.controls{gap:8px}
.controls input,.controls select{font-size:14px}
.controls input{width:154px}
#reset{background:transparent;border-color:transparent;color:var(--accent)}
.workspace{display:grid;grid-template-columns:minmax(206px,23%) minmax(0,1fr);gap:17px;align-items:stretch}
.card{border:1px solid var(--line);border-radius:15px;background:var(--paper);min-width:0}
aside{padding:15px 12px 12px}
aside .between{padding:0 7px 12px}
#list{display:flex;flex-direction:column;gap:4px;max-height:398px;overflow:auto;padding:5px}
.pick{border:1px solid transparent;display:flex;align-items:center;justify-content:space-between;text-align:left;gap:8px;min-height:49px;padding:10px 12px;flex-shrink:0}
.pick[aria-pressed=true]{background:#e9f4f1;border-color:#599b90}
.pick strong{font-size:15px;font-weight:650}
.pick span{font-size:12px;color:var(--dim)}
.pick.loss span,.badge.loss{color:var(--alert);background:var(--warm);border-radius:6px;padding:3px 7px}
.pick.gain span,.badge.gain{color:var(--accent)}
.badge{display:inline-block;background:#edf3f6;color:var(--dim);font-size:13px;border-radius:5px;padding:3px 8px;font-weight:600}
#details{padding:20px 25px 23px;display:flex;flex-direction:column;gap:14px}
#details h2{font-size:22px}
.spot{flex-wrap:wrap;gap:9px}
.nav{display:flex;gap:6px}
.nav button{padding:6px 10px;font-size:13px}
.note{font-size:14px;line-height:1.65;border-radius:9px;padding:11px 14px;background:#f1f5f7;color:#3c5361}
.note.loss{background:#fff3e7;color:#823d1e}
.note.gain{background:var(--soft);color:var(--accent)}
.path{padding-top:2px}
.phase{display:grid;align-items:stretch;grid-template-columns:72px repeat(6,minmax(0,1fr));gap:5px;margin-top:5px}
.phase>span{display:flex;align-items:center;justify-content:center;color:var(--dim);font-size:13px;padding:5px 0}
.phase .item{justify-content:flex-start;font-weight:600}
.cell{background:#e7f4f0;color:var(--accent);text-align:center;padding:8px 2px;line-height:1.25;border-radius:7px}
.cell b{font-size:16px;font-weight:700}
.cell small{font-size:12px;color:inherit;opacity:.92;white-space:nowrap}
.cell.miss{color:var(--alert);background:var(--warm)}
.cell.none{color:var(--dim);background:#f1f4f6}
.cell.miss b,.cell.none b{font-size:13px}
.mobile-label{display:none}
.hint{font-size:13px;color:var(--dim);border-top:1px solid var(--line);padding-top:12px;margin-top:auto}
.hint b{color:var(--ink)}
#matrix{margin-top:18px;padding:20px 24px}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums;font-size:14px;margin-top:12px}
th,td{text-align:right;padding:9px 10px;border-bottom:1px solid #e7edef}
th{font-size:13px;font-weight:600;color:var(--dim);background:#f5f8f9}
th:first-child,td:first-child{text-align:left}
td:last-child{font-weight:600}
td.lower{color:var(--alert);font-weight:650}
td.better{color:var(--accent);font-weight:650}
#matrix p{margin-top:10px}
details{margin:18px 0 50px;padding:15px 24px}
summary{font-weight:600}
details p{font-size:14px;margin:10px 0;color:var(--dim)}
code{word-break:break-all;font-size:12px}
.empty{padding:35px 0;display:flex;align-items:center;gap:12px;justify-content:center;flex-wrap:wrap}
@media(max-width:1020px){
.hero{grid-template-columns:1fr 1fr;padding:22px;gap:16px}
.stat{padding-left:12px}
.workspace{grid-template-columns:minmax(178px,22%) minmax(0,1fr);gap:10px}
#details{padding:16px}
.phase{grid-template-columns:49px repeat(6,minmax(0,1fr));gap:4px}
.cell small{display:block;margin-top:2px}
aside{padding:12px 5px}
.pick{padding:9px 6px}
.tabs button{padding:8px 10px}
th,td{padding:8px 5px}
}
@media(max-width:820px){
.hero{grid-template-columns:1fr}
.stat{border-left:0;padding-left:0}
.hero .stats{gap:10px}
header{padding-top:15px;padding-bottom:15px}
.crumb{display:none}
.workspace{grid-template-columns:1fr}
aside{padding:9px}
aside .between{padding:0 5px 3px}
#list{flex-direction:row}
.pick{gap:10px;min-height:40px;padding:7px 10px}
.toolbar{padding-top:15px;gap:10px}
.tabs,.controls{width:100%}
.tabs button{flex:1;padding:8px 5px}
.controls input{flex:1;width:0}
.controls select{max-width:44%}
#matrix{padding:15px}
details{padding:15px}
}
@media(max-width:670px){
main,header{padding-left:11px;padding-right:11px}
header{gap:5px}
.brand{font-size:15px;gap:6px}
.logo{width:29px;height:29px}
.switch button{padding:6px 9px;font-size:13px}
.hero{padding:17px}
.hero p,.hero small,.hero .timing{font-size:13px}
.hero .pin{font-size:12px}
.score{font-size:clamp(15px,4.7vw,21px);gap:4px}
h1{font-size:23px}
.tabs{gap:2px}
.tabs button{font-size:13px}
#details{padding:13px;gap:12px}
#details h2{font-size:18px}
#details>.between{align-items:flex-start;flex-wrap:wrap;gap:7px}
.phase{grid-template-columns:repeat(3,minmax(0,1fr));gap:4px}
.phase>span:not(.item){display:none}
.phase .item{grid-column:1/-1;padding:1px 0 0}
.cell small{display:inline}
.mobile-label{display:block;color:inherit;font-size:12px;margin-bottom:2px}
.cell{padding:6px 1px}
.hint{flex-wrap:wrap;gap:4px}
table,tbody,tr{display:block}
tr{display:grid;grid-template-columns:repeat(3,1fr);border-top:1px solid var(--line);padding:9px 0;gap:5px}
thead{display:none}
td{display:block;text-align:center;border:0;padding:2px;background:#f5f8f9;border-radius:5px}
td:first-child{grid-column:1/3;align-self:center;background:white;font-weight:700}
td:not(:first-child)::before{content:attr(data-title);display:block;font-size:12px;color:var(--dim)}
td:last-child{grid-row:1;grid-column:3}
}
@media(max-width:360px){
.hero{padding:14px}
.stat small{font-size:12px;letter-spacing:-.035em}
.tabs button{font-size:12px;padding:7px 3px}
.controls,.switch{gap:2px}
.controls input,.controls select{padding:7px;font-size:13px}
}
</style>
</head>
<body>
<header>
  <div class="brand"><span class="logo" aria-hidden="true"><svg viewBox="0 0 32 32" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2"><path d="M5 9 16 4 27 9 16 14Z M5 15 16 20 27 15 M5 21 16 26 27 21" stroke-linejoin="round"/></svg></span>掌柜智库<span class="crumb">检索评测　/　Phase 20</span></div>
  <div id="rounds" class="switch" role="group" aria-label="实验轮次"></div>
</header>
<main>
  <section id="summary" class="hero" aria-label="实验结论"></section>
  <div class="between toolbar">
    <div class="tabs" id="groups" role="group" aria-label="问题类别"></div>
    <div class="flex controls">
      <input type="search" id="search" placeholder="搜索题号" aria-label="搜索题号" maxlength="30">
      <select id="filter" aria-label="筛选结果">
        <option value="">全部结果</option><option value="lost">分问丢证</option><option value="changed">位置变化</option><option value="same">位置不变</option>
      </select>
      <button id="reset" type="button">重置</button>
    </div>
  </div>
  <section class="workspace" aria-label="逐题核对">
    <aside class="card"><div class="between"><h3>题目</h3><small id="count" aria-live="polite"></small></div><div id="list"></div></aside>
    <article class="card" id="details" aria-live="polite"></article>
  </section>
  <section class="card" id="matrix" aria-label="各阶段目标覆盖"></section>
  <details class="card">
    <summary>评测方法与限制</summary>
    <p>本次只读取证，使用同目录已见开发题。36 道原题加 12 个等价变换，分两轮按相反顺序执行。每轮 18 个输入各进行整问和分问检索，另 30 个共用路径只执行一次。两轮共 132 个位置，没有生成请求。无金标的题目只核验技术状态。</p>
    <p>两种方案都用同一商品、同一混合检索与 BGE 重排配置。普通和聚焦窗口分别从已核实归属的原片选取完整行。两个窗口相互独立，出现目标片段且同句包含预标短语才算可见。时延取每轮 18 个配对输入各自的近秩 P95，包含取证核对。</p>
    <p>历史模型规划用词未留存，本次无法复建当时的动态查询。原句可见只说明材料进入了窗口，未验证模型选证、语义复核与最终答案。默认问答保持原状。页面不含问题原文、原片、商品名或片号。</p>
    <div id="seals"></div>
  </details>
  <noscript>此离线报告需要启用本地 JavaScript 才能逐题查看。</noscript>
</main>
<script id="data" type="application/json">%%DATA%%</script>
<script>%%SCRIPT%%</script>
</body>
</html>
"""


def render(data):
    script = Path(__file__).with_name("individual_view.js").read_text("utf8")
    style = _VIEW.split("<style>")[1].split("</style>")[0]
    view = _VIEW
    for key,source in (("%%STYLE%%",style),("%%TOKEN%%",script)):
        view = view.replace(key,b64encode(sha256(source.encode()).digest()).decode())
    packet = json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(",",":"))
    packet = packet.translate({ord(c):"\\u%04x"%ord(c) for c in "&<>\u2028\u2029"})
    return view.replace("%%SCRIPT%%",script).replace("%%DATA%%",packet)


if __name__=="__main__":
    print(write(bench.ROOT/"index.html",render(snapshot())))
