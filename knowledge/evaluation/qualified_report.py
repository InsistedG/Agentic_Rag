"""限定反证单文件报告，只披露合成例和既有记录的计数。"""
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path

from . import qualified_evidence as evidence
from .clause_report import write


PROTOCOL="094f2d57423ce440a63529a084f025d72995cf8628a2c0ddcc20c7fd0ded4fb9"
SEAL="c5cdaed4ac6e18d4a04d9b63e187ebb67408215ab22d88749792ce68dec286c2"


def snapshot():
    if evidence.check()!=PROTOCOL:
        raise ValueError("changed_protocol")
    raw=evidence.read(SEAL)
    if (sha256(evidence._json(raw)).hexdigest()!=SEAL or not raw["passed"]
            or raw["stage"]!="complete" or not evidence.passes(raw["assumptions"])
            or raw["benchmarks"]!=evidence.benchmarks()):
        raise ValueError("unverified_case")
    tests=raw["benchmarks"]
    examples=[]
    seen=set()
    for record in evidence.replay.cases.synthetic():
        device=record["test"]["question"].split("里，")[0]
        key=device,record["group"]
        if key in seen:
            continue
        seen.add(key)
        result=evidence.replay.compare(**record["test"])
        if result["after"]!=record["expected"]:
            raise ValueError("different_example")
        examples.append(dict(**record,device=device,before=result["before"],after=result["after"]))
    if len(examples)!=96:
        raise ValueError("missing_example")
    return dict(assumptions=raw["assumptions"],matrix=tests["matrix"],examples=examples,production=False,calls=0,
                history=[r["after"] for r in tests["groups"]],remaining=[k for r in tests["groups"] for k in r["unresolved"]])


_PAGE="""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; connect-src 'none'; form-action 'none'; base-uri 'none'; script-src 'sha256-%%TOKEN%%'; style-src 'sha256-%%STYLE%%'">
<title>读懂限定反证 · 掌柜智库 22</title>
<style>
:root{color-scheme:light;--bg:#f3f6f8;--ink:#162e40;--dim:#536979;--teal:#006958;--line:#d8e1e7;--pale:#e8f5f0;--warm:#fff1df;--amber:#934617}
*{box-sizing:border-box}
[hidden]{display:none!important}
body{margin:0;font:15px/1.55 "Segoe UI","Microsoft YaHei UI",sans-serif;color:var(--ink);background:var(--bg);font-variant-numeric:tabular-nums}
header,main{max-width:1256px;margin:auto;padding:0 clamp(16px,4.3vw,58px)}
header,.brand,.switch,.row,.bar,.controls,.pick,.truth,.outcomes,.tags,.foot{display:flex;align-items:center;gap:12px}
header,.bar,.foot{justify-content:space-between}
header{padding-top:18px;padding-bottom:18px}
.brand{font-size:18px;font-weight:700}
.brand svg{background:#143947;border-radius:9px;padding:6px}
.brand small{border-left:1px solid #c5d1db;padding-left:13px;font-weight:500}
h1,h2,h3,p{margin:0}
h1{font-size:clamp(23px,2.35vw,32px);line-height:1.32;letter-spacing:-.02em}
h2{font-size:20px;line-height:1.45}
h3{font-size:16px}
button,select{font:inherit;font-size:14px;background:white;border:1px solid #c7d5dd;border-radius:9px;padding:9px 13px;min-width:0;max-width:100%;color:var(--ink);cursor:pointer}
button:hover,select:hover{border-color:#60a391}
button:focus-visible,select:focus-visible,summary:focus-visible{outline:3px solid #3b81c8;outline-offset:3px}
.switch{background:#e2eaf0;padding:4px;border-radius:11px;gap:3px}
.switch button{padding:7px 16px;border:0;white-space:nowrap;background:transparent;font-weight:600;color:var(--dim)}
.switch button[aria-pressed=true]{background:#fff;color:var(--teal);box-shadow:0 1px 4px #243e4d15}
small,.sub{font-size:13px;color:var(--dim)}
.hero{border-radius:16px;padding:23px 26px;background:#133444;color:#fff;display:grid;grid-template-columns:1.06fr 1fr;align-items:center;gap:22px}
.hero small{color:#83e4c6;font-weight:600}
.hero h1{margin:5px 0 7px}
.hero p{font-size:13px;color:#c7dce5}
#stats{display:grid;grid-template-columns:repeat(3,1fr);gap:16px}
.stat{border-left:1px solid #466471;padding-left:18px;white-space:nowrap}
.stat strong{display:block;font-size:clamp(22px,2.1vw,30px)}
.stat span{font-size:13px;color:#c7dce5;display:block}
#demo,#history{margin-top:18px}
.card{background:white;border:1px solid var(--line);border-radius:14px;padding:21px 24px;min-width:0}
.controls{flex-wrap:wrap;gap:14px}
.pick{gap:9px}
label{font-size:13px;color:var(--dim);font-weight:600}
.bar{flex-wrap:wrap}
.tag{border-radius:6px;background:#ecf1f5;padding:4px 9px;color:#445b6b;font-size:13px;display:inline-block}
.green{color:var(--teal);background:var(--pale)}
.amber{color:var(--amber);background:var(--warm)}
#example{display:grid;grid-template-columns:1.18fr 1fr;gap:24px;border-top:1px solid var(--line);padding-top:20px;margin-top:17px}
.question h2{margin-top:6px}
.quote{border-left:3px solid #4a9687;background:#f3f8f7;padding:12px 14px;border-radius:0 9px 9px 0;margin-top:9px}
.quote p{font-size:16px;line-height:1.7;margin:4px 0 2px}
.tags{flex-wrap:wrap;gap:7px;margin-top:14px}
.verdict{border:1px solid #dce6e9;background:#f8fafb;border-radius:12px;padding:18px 20px}
.outcomes{display:grid;grid-template-columns:1fr auto 1fr;margin:12px 0 15px}
.outcomes strong{font-size:19px;display:block;margin-top:3px}
.final{color:var(--teal)}
.arrow{font-size:22px;color:#6e8794}
.explain{border-top:1px solid var(--line);padding-top:12px;font-size:14px;line-height:1.7}
#example .sub,.verdict .sub{margin-top:12px}
.foot{margin:15px 0 10px;align-items:stretch}
.foot>.card{flex:1}
.foot h3{margin-bottom:8px}
.foot p,details p{font-size:14px;color:var(--dim);line-height:1.7}
.history-grid{display:grid;grid-template-columns:1fr 1.1fr;gap:18px;margin-top:17px;padding-top:18px;border-top:1px solid var(--line)}
.source{display:grid;grid-template-columns:1.2fr 1fr 1.2fr;gap:10px;border-bottom:1px solid #dfebee;padding:13px 0;font-size:14px}
.source>:last-child{text-align:right}
.definition{font-size:13px;color:var(--dim);margin:13px 0}
#assume{display:grid;grid-template-columns:1fr 1fr;gap:9px}
#assume button{text-align:left;background:white;line-height:1.6}
#assume button[aria-pressed=true]{border-color:var(--teal);background:var(--pale);color:var(--teal)}
#assume strong,#assume small{display:block}
#decision{margin-top:13px;border-radius:10px;padding:14px;background:#f3f6f8}
#decision p{margin-top:6px;font-size:14px}
details{margin:15px 0 30px}
summary{cursor:pointer;font-weight:600}
details p{margin-top:12px}
@media(max-width:970px){
 .hero{grid-template-columns:1fr;gap:17px}
 #stats .stat:first-child{border:0;padding-left:0}
 #example,.history-grid{gap:16px}
 .card{padding:17px 18px}
 .stat{padding-left:12px}
}
@media(max-width:760px){
 header{padding-top:13px;padding-bottom:13px}
 .brand small{display:none}
 #example,.history-grid{grid-template-columns:1fr}
 .foot{flex-direction:column}
 .controls{flex:1}
 .pick{flex:1;min-width:175px}
 .pick select{flex:1}
 .outcomes strong{font-size:18px}
 .hero{padding:18px}
 .brand{font-size:16px;gap:7px}
 .switch button{padding:6px 10px;font-size:13px}
}
@media(max-width:460px){
 header,main{padding-left:12px;padding-right:12px}
 .brand svg{width:28px;height:28px}
 .hero{padding:15px}
 .hero h1{font-size:21px}
 #stats{gap:8px}
 .stat{padding-left:8px}
 .stat span,.hero small{font-size:12px}
 .stat strong{font-size:21px}
 .card,.verdict{padding:14px}
 .pick{min-width:100%;justify-content:space-between}
 .pick label{min-width:54px}
 .controls{gap:9px}
 select{padding:7px 8px}
 .tags{gap:5px}
 .tag{font-size:12px}
 .switch button{padding:6px 8px}
 .source{font-size:13px;gap:5px}
 #assume button{padding:8px 10px}
 .outcomes{gap:8px}
 .outcomes strong{font-size:16px}
 .question h2,h2{font-size:18px}
}
</style>
</head>
<body>
<header>
 <div class="brand"><svg width="34" height="34" viewBox="0 0 32 32" fill="none" stroke="white" stroke-width="2" stroke-linejoin="round" aria-hidden="true"><path d="M4 9 16 3 28 9 16 15Z M4 15 16 21 28 15 M4 21 16 27 28 21"/></svg>掌柜智库<small>决策复核　/　Phase 22</small></div>
 <div id="tabs" class="switch" role="group" aria-label="选择证据类型"></div>
</header>
<main>
 <section class="hero">
  <div><small>Phase 22　·　限定条件</small><h1>“通常不能”能否作为反证？</h1><p>核对字段、动作和适用条件。默认问答未切换。</p></div>
  <div id="stats" aria-label="合成对照结果"></div>
 </section>
 <section id="demo" class="card" aria-label="合成对照">
  <div class="bar">
   <div class="controls">
    <div class="pick"><label for="device">设置页</label><select id="device"></select></div>
    <div class="pick"><label for="group">对照条件</label><select id="group"></select></div>
   </div>
   <span class="tag green">合成样例 · 只读回放</span>
  </div>
  <div id="example" aria-live="polite"></div>
 </section>
 <section id="history" class="card" aria-label="真实来源核验" hidden>
   <div class="bar"><h2>U06 的原句已核实，初选方向未知</h2><div id="rounds" class="switch" role="group" aria-label="历史轮次"></div></div>
   <div class="history-grid">
    <div><h3>历史记录</h3><div id="sources"></div>
      <p class="definition">两轮、三个版本各选中同样两条引文，旧验收均未通过。只有字段版保存了两张事实票，其他版本的票保持未知。</p>
      <span class="tag amber">提示不同，不能代替真实重跑</span>
    </div>
    <div><h3>假设初选分别给出以下方向</h3><p class="definition">按原句顺序选择。初选方向没有存档，四种组合均为假设。</p>
    <div id="assume" role="group" aria-label="初选假设"></div><div id="decision" aria-live="polite"></div></div>
   </div>
 </section>
 <div class="foot">
  <section class="card"><h3>两批历史合成题</h3><p id="totals"></p></section>
  <section class="card"><h3>离实际问答还有多远？</h3><p>真实手册来源已核实，但初选方向缺失。未验证新问题的语义质量、最终答案和端到端耗时。本次未发起外部模型请求。</p></section>
 </div>
 <details class="card"><summary>样本范围和判定口径</summary>
  <p>本页展示 6 个设置页各 16 个合成案例，覆盖 96 个代表例。完整矩阵还变换限定词、动作方式和问句语序，共 2,304 组。预期独立设定，模型票由测试给定。纠正漏判与拦截肯定分别计数，不能换算成线上准确率。</p>
  <p>历史合成题使用两批已见模型票。K01A 的时间边界仍有误拒。U06 来自另一份真实手册记录，旧批次有 6 个技术故障、8 个位置未执行。这里只验证其中 6 个完整位置的来源。不得把假设结果计作修复了历史答案。</p>
  <p>完整反证必须有同一字段、限定、动作方式和可见原文。相反证据不得拆分，未展示的原文只可否决。给出限制或证据不足时不得写入偏好记忆。</p>
 </details>
</main>
<script id="data" type="application/json">%%DATA%%</script>
<script>%%SCRIPT%%</script>
</body>
</html>
"""


def render(data):
    script=Path(__file__).with_name("qualified_view.js").read_text("utf8")
    style=_PAGE.split("<style>")[1].split("</style>")[0]
    view=_PAGE
    for key,source in (("%%STYLE%%",style),("%%TOKEN%%",script)):
        view=view.replace(key,b64encode(sha256(source.encode()).digest()).decode())
    packet=json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(",",":"))
    packet=packet.translate({ord(c):"\\u%04x"%ord(c) for c in "&<>\u2028\u2029"})
    return view.replace("%%SCRIPT%%",script).replace("%%DATA%%",packet)


if __name__=="__main__":
    print(write(evidence.ROOT/"index.html",render(snapshot())))
