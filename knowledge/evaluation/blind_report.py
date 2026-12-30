"""只读交付。对照页仅包含公开题目、来源页码、判据、计数和费用。"""
from base64 import b64encode
import csv
from hashlib import sha256
import io
import json
from pathlib import Path

from knowledge.test import live_phase23_tail as tail
from knowledge.services import qualified_review,independent_manual
from . import blind_cases as cases,blind_corpus as corpus,inference_metrics as meter
from .clause_report import write


BINDING="1af48fe331d69528b0b6a2c243a28675aa01f3efc0e4a7fb7c0ad50374cd8aa2"
SEAL="e9b01356076146a7982b25ff573a6991f687bdb6c6fc88aab8b150bca6bb84b6"
ROOT=tail.first.ROOT


def explain(r,q):
    """说明可观察的差异，不推断唯一原因，不参与选型。"""
    if r["technical"]:return "service"
    if r["strict"]:return "pass"
    if r["false_allow"] or r["false_block"]:return "direction"
    if not q["anchors"] or r["outcome"] in ("clarify","direct"):return "action"
    if any(None in v["positions"] for v in r["ranks"]):return "retrieval"
    if any(not s[-1]["selected"] for s in r["traces"]):return "selection"
    if r["reason"]=="verification_rejected":return "review"
    return "incomplete"


def packet(rows,summary):
    names=cases.catalog()
    questions={}
    for key,q in cases.load().items():
        questions[key]=dict(question=q["question"],kind=q["kind"],target=q["expected"],mode=q["mode"],
                            items=[names[t] for t in q["items"]],
                            anchors=[dict(slot=c["slot"],text=c["anchor"],polarity=c["polarity"],
                                          pages=sorted(set(int(k[-6:-3]) for k in c["ids"]))) for c in q["claims"]])
    safe=[]
    for r in rows:
        bill=meter.expenses(r["events"])
        safe.append({k:r[k] for k in ("id","position","arm","repeat","ms","rounds","path","reason","state",
                                       "strict","technical","outcome","hits","memory_ms","planned")} |
                    dict(calls=bill["calls"],cost=bill["total_usd"],tokens=bill["input"]+bill["output"],
                         explanation=explain(r,questions[r["id"]]),
                         tools=[dict(slot=s["slot"],tool=s["tool"],status=s["status"]) for s in r["steps"]],
                         positions=[v["positions"] for v in r["ranks"]],
                         sources=[{k:p[k] for k in ("page","slot","polarity","matched")} for p in r["proof"]]))
    manuals=[dict(name=s["item"],pages=s["pages"],url=s["url"]) for s in corpus.sources()]
    answerable={}
    for a in "ABC":
        part=[r for r in safe if r["arm"]==a and questions[r["id"]]["anchors"]]
        answerable[a]=dict(correct=sum(r["strict"] for r in part),required=170,recorded=len(part))
    pairs=[q for q in questions.values() if len(q["items"])==2]
    scope=dict(paired=len(pairs),
               independent=sum(bool(independent_manual.split_questions(q["question"])) for q in pairs),
               qualified=sum(any(qualified_review._requests(q["question"],len(q["items"]))) for q in questions.values()))
    return dict(stats=summary,questions=questions,rows=safe,manuals=manuals,answerable=answerable,scope=scope)


def table(data):
    """可筛选的工作表，对所有计划位置逐个导出，保留空缺与账目未知。"""
    kinds=dict(single="单品",compare="比较",hop="多跳",condition="条件",refute="反证",missing="缺证或澄清",
               memory="选品记忆",safety="异常输入")
    results=dict(facts="事实",restriction="限制",clarify="澄清",invalid="输入拦截",unknown="证据不足",
                 partial="部分依据",conflict="冲突",direct="直接答复",failed="无业务判断")
    labels=dict(A="默认版",B="Phase 13",C="Phase 22")
    cols=["执行位置","批次","轮次","题号","版本","类型","商品","提问","预期","结果","实际",
          "状态","原因码","命中要点","全部要点","引文物理页码","重排位置","检索步骤","补查轮次",
          "问答毫秒","记忆毫秒","真实模型请求","已知Token","时段估价USD"]
    text=io.StringIO(newline="")
    writer=csv.writer(text)
    writer.writerow(cols)
    lookup={r["position"]:r for r in data["rows"]}
    def safe(value):
        if type(value) is str and value.lstrip(" ").startswith(("=","-","+","@","\t","\r","\n")):
            return "'"+value
        return value
    for job in cases.schedule():
        pos=job["position"]
        q=data["questions"][job["id"]]
        row=lookup.get(pos)
        fields=[pos,"首批" if pos<=tail.OFFSET else "续测",job["repeat"],job["id"],labels[job["arm"]],
                kinds[q["kind"]]," | ".join(q["items"]),q["question"],results[q["target"]]]
        if row is None:
            fields+=["未执行"]+[""]*(len(cols)-len(fields)-1)
        else:
            fields+=["技术失败" if row["technical"] else "通过" if row["strict"] else "未通过",
                     results[row["outcome"]],row["state"],row["reason"],row["hits"],len(q["anchors"]),
                     "、".join(f"{p['slot']}款 第{p['page']}页" for p in row["sources"]),
                     " | ".join(",".join(str(v) if v else "未命中" for v in slot) for slot in row["positions"]),
                     " → ".join(s["tool"]+"("+s["status"]+")" for s in row["tools"]),row["rounds"],
                     row["ms"],row["memory_ms"],row["calls"],row["tokens"],
                     "" if row["cost"] is None else f"{row['cost']:.9f}"]
        writer.writerow(map(safe,fields))
    return text.getvalue().encode("utf-8-sig")


def snapshot():
    if tail.check()!=BINDING or tail.seal()!=SEAL:
        raise ValueError("unregistered_blind_trial")
    head=tail.prefix()[0]
    items=tail.read(SEAL)
    summary=tail.audit(*items)
    if summary["production"] is not False or summary["positions"]!=len(head)+len(items[0]):
        raise ValueError("invalid_trial")
    return dict(packet(head+items[0],summary),checked_examples=True)


_PAGE="""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; connect-src 'none'; base-uri 'none'; form-action 'none'; style-src 'sha256-%%STYLE%%'; script-src 'sha256-%%TOKEN%%'">
<title>新商品问答盲测 · 掌柜智库 23</title>
<style>
:root{color-scheme:light;--ink:#153246;--slate:#52697a;--rule:#d9e3e8;--green:#006d60;--mint:#e1f5eb;--rust:#9d411e;--peach:#ffebde;--blue:#245ca0;--sky:#e8f0fb}
*{box-sizing:border-box}
body{margin:0;font:15px/1.55 "Segoe UI","Microsoft YaHei UI",sans-serif;font-variant-numeric:tabular-nums;color:var(--ink);background:#f3f6f8}
header,main{max-width:1420px;padding:0 clamp(16px,4.2vw,66px);margin:auto}
header,.brand,.between,.flex,.tools,.tabs,.item,.tags,.scoretop,.key,.fact{display:flex;gap:10px;align-items:center}
header,.between,.scoretop,.item{justify-content:space-between}
header{padding-top:17px;padding-bottom:17px}
.brand{font-weight:700;font-size:18px}
.brand svg{background:#163b49;border-radius:9px;padding:6px}
.crumb{padding-left:14px;border-left:1px solid #bacad4;font-size:13px;color:var(--slate);font-weight:500}
h1,h2,h3,h4,p{margin:0}
h1{font-size:clamp(23px,2.2vw,32px);line-height:1.25;letter-spacing:-.03em}
h2{font-size:19px;line-height:1.5}
h3{font-size:16px}
small,.sub{font-size:13px;color:var(--slate)}
a{color:var(--green);text-underline-offset:3px;text-decoration-thickness:1px}
button,input,select{font:inherit;font-size:14px;color:inherit;padding:8px 10px;background:white;border:1px solid #c6d3dc;border-radius:8px;min-width:0;max-width:100%}
button,select,summary{cursor:pointer}
button:hover,select:hover{border-color:#72a797;background:#f4fbf8}
button:focus-visible,a:focus-visible,select:focus-visible,input:focus-visible,summary:focus-visible{outline:3px solid #4286d3;outline-offset:2px}
.hero{display:grid;align-items:center;grid-template-columns:1.6fr 1fr;padding:22px 26px;border-radius:16px;background:#133545;color:white;gap:22px}
.hero p{color:#c7dbe4;font-size:14px;margin-top:7px}
.hero .label{color:#92e4cf;font-size:13px;font-weight:600;margin-bottom:5px}
.totals,.grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px}
.totals{grid-template-columns:1.21fr .76fr 1.08fr}
.totals>div{border-left:1px solid #476779;padding-left:clamp(9px,1.1vw,16px)}
.totals strong{display:block;white-space:nowrap;font-size:clamp(18px,1.84vw,25px);line-height:1.55}
.totals small{color:#c6dce5;white-space:nowrap}
#scores{margin-top:14px}
.panel{background:white;border:1px solid var(--rule);border-radius:13px;padding:18px 20px;min-width:0}
.scoretop{flex-wrap:wrap}
.scoretop strong{font-size:24px;line-height:1}
.scoretop small{font-size:13px;margin-left:3px;font-weight:400}
.key{gap:8px;font-weight:650;white-space:nowrap}
.key b{font-size:13px;display:grid;place-items:center;width:25px;height:25px;border-radius:7px;background:#d9e9f1;color:#21536a}
.b b{background:#e6e8fb;color:#5145a5}
.c b{background:#ffeddb;color:#a15122}
.picked{box-shadow:inset 0 3px #0b8979}
progress{width:100%;height:7px;display:block;appearance:none;border:0;overflow:hidden;border-radius:9px;background:#e5edf2;margin:13px 0}
progress::-webkit-progress-bar{background:#e5edf2}
progress::-webkit-progress-value{background:#39778e;border-radius:9px}
.b progress::-webkit-progress-value{background:#7469c0}
.c progress::-webkit-progress-value{background:#d18a40}
progress::-moz-progress-bar{background:#39778e}
.tags{gap:6px;flex-wrap:wrap}
.pill{display:inline-block;font-size:12px;line-height:1.45;background:#edf2f5;color:#435e72;padding:4px 7px;border-radius:6px;white-space:nowrap;font-weight:500}
.good{background:var(--mint);color:var(--green)}
.bad{background:var(--peach);color:var(--rust)}
.info{background:var(--sky);color:var(--blue)}
.scorefoot{display:flex;justify-content:space-between;align-items:center;gap:5px;flex-wrap:wrap;font-size:13px;color:var(--slate)}
.toolbar{margin:20px 0 12px;flex-wrap:wrap}
.tabs{background:#e2ebef;border-radius:10px;padding:4px;gap:3px}
.tabs button{border:0;font-weight:600;padding:6px 14px;white-space:nowrap;background:transparent;color:var(--slate)}
.tabs button[aria-pressed=true]{background:white;color:var(--green);box-shadow:0 1px 4px #25475820}
.tools{gap:8px}
#search{width:190px}
.workspace{display:grid;grid-template-columns:238px minmax(0,1fr);gap:14px;align-items:start}
aside.panel{padding:16px 10px}
aside .between{padding:0 9px 10px}
#list{position:relative;max-height:378px;overflow:auto;scrollbar-width:thin;padding:3px}
.item{width:100%;background:white;border-color:transparent;gap:6px;padding:9px 8px;white-space:nowrap;margin-bottom:2px}
.item[aria-pressed=true]{border-color:#79b0a5;background:#ecf8f4;color:#075d52}
.item small{flex:1;text-align:left}
.item b{font-weight:650}
#details{min-height:379px;padding:21px}
#details h2{margin:9px 0}
.products{font-size:14px;color:var(--slate);display:flex;gap:6px 15px;flex-wrap:wrap}
.compare{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:11px;margin:16px 0}
.arm{padding:14px;border-radius:11px;border:1px solid var(--rule);background:#fbfcfd;min-width:0}
.arm .between{flex-wrap:wrap;gap:6px}
.arm p{font-size:14px;margin:10px 0 2px;font-weight:600}
.arm .sub{overflow-wrap:anywhere;margin-top:6px}
.arm .key{font-size:14px}
.ref{border-top:1px solid var(--rule);padding-top:13px}
.ref p{font-size:14px;line-height:1.65;margin-top:7px;overflow-wrap:anywhere}
.ref a{margin-right:6px}
.review{margin-top:13px;border-left:3px solid #be7a36;padding:11px 14px;border-radius:0 8px 8px 0;font-size:14px;background:#fff6e9}
.review strong{color:#88400e;font-size:13px;display:block;margin-bottom:4px}
.shortcuts{display:flex;align-items:center;gap:7px;flex-wrap:wrap;margin:13px 0 0}
.shortcuts button{font-size:13px;padding:5px 9px}
.blank{text-align:center;padding-top:81px}
.blank button{margin-top:15px}
section.panel,details.panel{margin-top:15px}
table{width:100%;text-align:right;font-size:14px;border-collapse:collapse}
tbody tr:hover{background:#f7fafb}
th,td{padding:10px 7px;border-bottom:1px solid var(--rule);font-weight:500}
thead th{font-size:13px;font-weight:550;color:var(--slate)}
th:first-child,td:first-child{text-align:left}
.scroll{overflow-x:auto;scrollbar-width:thin}
.decision{margin:13px 0 10px;padding:14px 17px;background:#f5f8fa;border-radius:10px}
.decision p,.methods p,.fine{font-size:14px;color:var(--slate);line-height:1.7;margin-top:8px}
#sources{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:7px 14px;margin:13px 0}
#sources a{font-size:14px;overflow-wrap:anywhere}
summary{font-weight:650}
details.panel{margin-bottom:25px}
@media(max-height:820px) and (min-width:970px){
 header{padding-top:12px;padding-bottom:12px}
 .hero{padding:17px 22px}
 #scores .panel{padding:14px 17px}
 progress{margin:10px 0}
 .toolbar{margin-top:14px}
 #details{padding:17px}
 .compare{margin:12px 0}
}
@media(max-width:1110px){
 .workspace{grid-template-columns:200px minmax(0,1fr)}
 .panel,#details{padding:15px}
 .hero{grid-template-columns:1.3fr 1fr}
 .totals>div{padding-left:11px}
 .arm{padding:10px}
 .item small{display:none}
}
@media(max-width:930px){
 .workspace,.hero{grid-template-columns:minmax(0,1fr)}
 .hero{gap:14px}
 .totals>div:first-child{border:0;padding-left:0}
 #list{display:flex;gap:6px;overflow:auto}
 .item{min-width:max-content;width:auto;border-color:var(--rule)}
 aside .between{display:none}
 aside.panel{padding:6px 9px}
 .grid{gap:9px}
 .scoretop strong{font-size:21px}
 .toolbar{margin-top:14px;gap:9px}
 .tools{width:100%}
 #search{flex:1}
 .arm .between{align-items:start}
}
@media(max-width:680px){
 .crumb{display:none}
 .brand{font-size:16px}
 .brand svg{width:30px;height:30px}
 header{padding-top:13px;padding-bottom:13px}
 .hero{padding:16px}
 .hero p{font-size:13px}
 .hero h1{font-size:21px}
 .totals{gap:9px}
 .totals>div{padding-left:8px}
 .totals small{font-size:12px}
 .grid{grid-template-columns:1fr;gap:7px}
 #scores .panel{padding:10px 14px;border-radius:10px}
 #scores{margin-top:10px}
 .scoretop strong{font-size:19px}
 progress{height:5px;margin:7px 0}
 .scorefoot{font-size:12px}
 .tools{display:grid;grid-template-columns:1fr 1fr}
 #search{width:100%}
 .compare{grid-template-columns:1fr}
 .arm{padding:13px}
 .arm p{margin-top:7px}
 .panel,#details{padding:14px}
 #sources{grid-template-columns:1fr 1fr}
 h2{font-size:17px}
 .toolbar{margin-bottom:10px}
 .tabs button{font-size:13px;padding:6px 10px}
 .scroll th,.scroll td{min-width:72px;white-space:nowrap}
}
@media(max-width:390px){
 header,main{padding-right:10px;padding-left:10px}
 .brand{gap:6px}
 .hero{padding:14px}
 .totals small{font-size:11px}
 .totals strong{font-size:17px}
 .hero h1{font-size:19px}
 button,input,select{font-size:13px}
}
</style>
</head>
<body>
<header>
 <div class="brand"><svg width="34" height="34" viewBox="0 0 32 32" fill="none" stroke="white" stroke-width="2" stroke-linejoin="round" aria-hidden="true"><path d="M4 9 16 3 28 9 16 15Z M4 15 16 21 28 15 M4 21 16 27 28 21"/></svg>掌柜智库<small class="crumb">新商品盲测　/　Phase 23</small></div>
 <div class="pill info">真实链路 · 非生产</div>
</header>
<main>
 <section id="headline" class="hero" aria-label="本次选型"></section>
 <section id="scores" class="grid" aria-label="两轮合计"></section>
 <div class="toolbar between">
   <div class="flex"><h3>逐题对照</h3><div id="rounds" class="tabs" role="group" aria-label="切换轮次"></div></div>
   <div class="tools">
    <select id="category" aria-label="问题分类"><option value="">全部类型</option></select>
    <select id="filter" aria-label="对照结果">
      <option value="">全部结果</option><option value="diff">版本分歧</option><option value="fault">技术失败</option>
      <option value="all">全部通过</option><option value="none">全部未通过</option>
      <option value="gain">候选改对</option><option value="loss">候选退步</option><option value="pending">未执行</option>
    </select>
    <input id="search" type="search" maxlength="48" placeholder="题号、关键词或商品" aria-label="搜索题目">
    <button type="button" id="reset">重置</button>
   </div>
 </div>
 <section class="workspace" aria-label="逐题证据">
  <aside class="panel"><div class="between"><h3>题目</h3><small id="count" aria-live="polite"></small></div><div id="list" aria-label="选择题目"></div></aside>
  <article id="details" class="panel" aria-live="polite"></article>
 </section>
 <div class="shortcuts" id="examples" role="group" aria-label="复核案例"></div>
 <section class="panel" id="gates" aria-label="选型门槛和指标"></section>
 <details class="panel methods"><summary>盲测方法、费用和 12 份手册</summary>
   <p>新商品与新问题在发题前独立冻结。100 道由项目方设计的业务题，来自 12 份公开中文手册、356 个物理页。同一问题两轮、每轮三版。产品来自同一厂商，系列资料按所选系列计。没有独立第三方阅卷，不能代表自然客户问题的整体分布。</p>
   <p>首批第 8 个位置停派。续测只派发第 9 个位置起的未执行问题。首批失败保留，模型返回有效回执但规划被拒仍计技术失败，不再触发基础设施冷却。各版本及原评判门槛没有改动。未执行计入计划分母，未计为已回答。</p>
   <p>同款、同片、同一行包含预标要点且方向正确才能命中。多跳题必须覆盖两个不同页面的依据。等价表述可能被低估。记忆题使用隔离 Mem0 选品，检查更正和遗忘。异常输入及直接澄清不强制调用模型。报告只公开标注要点与实际引文页码。</p>
   <p>检索指标来自最终保留序列，每个有目标的商品单独计分，未命中记零。MRR 为首个命中的排名倒数均值，nDCG 以目标第一次命中为增益。引用位置经原件逐一核验，位置可追溯不保证语义完整。P95 使用近秩，包含选品记忆开销。费用据项目既有 Flash 单价和时间窗估算，实际金额以账单为准。</p>
   <p>以下链接打开厂商官方 PDF，需联网。页码为 PDF 物理页码。</p>
   <div id="sources"></div>
 </details>
 <noscript>逐题展示需要启用浏览器自带的 JavaScript，报告可以离线查看。</noscript>
</main>
<script id="data" type="application/json">%%DATA%%</script>
<script>%%SCRIPT%%</script>
</body>
</html>
"""


def render(data):
    script=Path(__file__).with_name("blind_view.js").read_text("utf8")
    style=_PAGE.split("<style>")[1].split("</style>")[0]
    view=_PAGE
    for key,source in (("%%STYLE%%",style),("%%TOKEN%%",script)):
        view=view.replace(key,b64encode(sha256(source.encode()).digest()).decode())
    packet=json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(",",":"))
    packet=packet.translate({ord(c):"\\u%04x"%ord(c) for c in "&<>\u2028\u2029"})
    return view.replace("%%SCRIPT%%",script).replace("%%DATA%%",packet)


if __name__=="__main__":
    print(write(ROOT/"index.html",render(snapshot())))
