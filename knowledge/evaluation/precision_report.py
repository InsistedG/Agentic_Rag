"""Phase 19 · 只展示可复建的合成开发回放。离开仓库也可单文件查看。"""
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path

from . import precision_replay as replay
from .clause_report import write


FOLDER = replay.ROOT / "phase19"
SEAL = "18305eb88e0ea199f977a9184ab40a8b6a4a69fe8523bc6d3f6f679ada11b1b5"


def snapshot():
    bundle = {}
    for name in replay._FILES:
        path = FOLDER / name
        if not path.is_file() or path.resolve()!=path.absolute():
            raise ValueError("changed_record")
        bundle[name] = path.read_bytes().replace(b"\r\n",b"\n")
    if (sha256(bundle["seal.json"]).hexdigest() != SEAL or
            json.loads(bundle["seal.json"]) != {k:sha256(v).hexdigest() for k,v in bundle.items() if k!="seal.json"}):
        raise ValueError("changed_record")
    if replay.build() != bundle:
        raise ValueError("different_replay")
    data = json.loads(bundle["replay.json"])
    for phase, group in data["groups"].items():
        group["cases"] = replay.cases(int(phase)).controls()
    return dict(data, seal=SEAL)


_VIEW = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; base-uri 'none'; form-action 'none'; connect-src 'none'; style-src 'sha256-%%STYLE%%'; script-src 'sha256-%%TOKEN%%'">
<title>证据复核 · 掌柜智库 19</title>
<style>
:root{color-scheme:light;--ink:#162f34;--muted:#52676a;--paper:#fff;--line:#d8e2df;--teal:#006859;--foam:#e0f5ee;--amber:#9e4317;--warm:#fff0df}
*{box-sizing:border-box}
body{margin:0;background:#f5f7f5;color:var(--ink);font:15px/1.58 "Segoe UI","Microsoft YaHei UI","PingFang SC",sans-serif;-webkit-font-smoothing:antialiased}
main,header{max-width:1320px;margin:auto;padding:0 clamp(16px,4vw,62px)}
header,.brand,.actions,.row,.switch,.legend,summary,.toolbar,.metric,.a-head{display:flex;align-items:center;gap:12px}
header{justify-content:space-between;padding-top:22px;padding-bottom:22px}
.brand{font-weight:750;font-size:16px;letter-spacing:.02em;gap:10px}
.mark{display:grid;place-items:center;background:#11554d;color:white;width:32px;height:32px;border-radius:9px}
header small{border-left:1px solid #c5ceca;padding-left:12px}
small,.muted{font-size:13px;color:var(--muted)}
h1,h2,h3,p{margin:0}
h1{font-size:clamp(24px,2.65vw,35px);line-height:1.26;letter-spacing:-.035em;margin:3px 0 10px}
h2{font-size:21px;line-height:1.46}
h3{font-size:15px}
button,input,select{font:inherit;color:inherit;border:1px solid var(--line);background:#fff;border-radius:8px;padding:8px 12px;max-width:100%}
button,select,summary{cursor:pointer}
button{font-size:14px;line-height:1.45;white-space:nowrap}
button:hover:not(:disabled){background:#eef6f1;border-color:#81b2a1}
button:disabled{cursor:default;opacity:.4}
:focus-visible{outline:3px solid #367cd2;outline-offset:2px}
.switch{background:#e4eae7;padding:4px;border-radius:10px;gap:3px}
.switch button{background:transparent;border:0;color:var(--muted);padding:7px 14px;font-weight:600}
.switch button[aria-pressed=true]{background:#fff;box-shadow:0 1px 4px #102b2921;color:var(--teal)}
.hero{display:grid;grid-template-columns:1fr auto;gap:16px 38px;background:#143b3b;border-radius:18px;color:white;padding:26px 32px 23px;align-items:center}
.hero p,.hero small{color:#c3dbd6}
.hero p{font-size:14px}
.legend{gap:18px;margin-top:12px;color:#e8f2ec;font-size:13px}
.legend span{display:flex;align-items:center;gap:6px}
.legend span:before{content:"";display:inline-block;width:9px;height:9px;background:#7b9996;border-radius:3px}
.legend .gain:before,.tile.gain{background:#72e7bf}
.legend .miss:before,.tile.miss{background:#ffb673}
.tiles{display:grid;grid-template-columns:repeat(24,1fr);gap:5px;margin-top:10px}
.tile{display:block;background:#7b9996;padding:0;width:clamp(8px,1.03vw,14px);height:18px;border:0;border-radius:3px}
.tile:hover:not(:disabled){background:#fff}
.tile[aria-pressed=true]{outline:2px solid white;outline-offset:1px}
.stats{grid-column:1/-1;display:grid;grid-template-columns:1.32fr 1fr 1fr 1fr 1fr;border-top:1px solid #ffffff2b;padding-top:16px}
.metric{align-items:baseline;gap:10px;border-left:1px solid #ffffff2b;padding-left:clamp(8px,2vw,32px)}
.metric:first-child{border:0;padding:0}
.metric b{font-size:23px;font-variant-numeric:tabular-nums;letter-spacing:-.03em}
.metric:first-child b{color:#88e8c7}
.metric small{white-space:nowrap}
.toolbar{margin:22px 0 14px;gap:8px;flex-wrap:wrap;font-size:14px}
.toolbar .row{gap:6px;flex-wrap:wrap}
.toolbar button[aria-pressed=true]{background:var(--teal);color:white;border-color:var(--teal)}
.toolbar input{width:215px;margin-left:auto}
.toolbar select,.toolbar input{height:38px}
#reset,.link{border:0;background:transparent;color:var(--teal);font-weight:600;padding:6px}
.workspace{display:grid;grid-template-columns:minmax(280px,32%) minmax(0,1fr);gap:16px;align-items:start}
.panel,details{background:var(--paper);border:1px solid var(--line);border-radius:14px;min-width:0;overflow:hidden}
.a-head{justify-content:space-between;padding:14px 18px;border-bottom:1px solid var(--line)}
#list{overflow:auto;max-height:493px;padding:7px;scrollbar-width:thin;scrollbar-color:#c1d3ce transparent}
#list button{display:block;text-align:left;white-space:normal;padding:10px 12px;width:100%;background:transparent;border-color:transparent}
#list button:hover{background:#f0f5f1}
#list button[aria-pressed=true]{background:#e8f6f0;border-color:#9acbb9}
#list .row{gap:9px}
#list button p{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;margin-top:4px;font-size:14px}
#list .pill{margin-left:auto}
.tag,.id,code{font:600 13px/1.5 Consolas,monospace;color:var(--muted)}
.id{color:var(--teal)}
.pill{padding:3px 9px;background:#eef1f0;color:#56696c;border-radius:6px;font-size:12px;font-weight:600}
.pill.gain,.note.gain{background:var(--foam);color:var(--teal)}
.pill.miss,.note.miss{background:var(--warm);color:var(--amber)}
#details{padding:20px 25px;min-height:465px;overflow-wrap:anywhere}
#details>div:first-child{justify-content:space-between;margin-bottom:13px}
#details h2{font-size:clamp(19px,1.72vw,24px)}
#details h3{margin-top:20px;margin-bottom:9px}
.flow{display:grid;grid-template-columns:1fr 1fr 1fr;gap:10px;margin:17px 0}
.flow>div{min-width:0;padding:12px 14px;border:1px solid var(--line);border-radius:9px}
.flow>div:nth-child(2){border-color:#a4d6c7;background:#f1fbf6;color:var(--teal)}
.flow b{display:block;font-size:18px;margin-top:4px}
.quote{background:#f5f7f6;border-left:3px solid #799995;padding:12px 16px;margin-bottom:8px;border-radius:0 7px 7px 0}
.quote p{margin-bottom:7px;font-size:16px}
.quote small{display:block}
.note{margin:14px 0;background:#eef3f2;color:#334d50;padding:13px 16px;border-radius:9px;font-size:14px}
.note b{display:block;margin-bottom:3px}
.nav{flex-wrap:wrap;gap:6px;justify-content:space-between;margin-top:16px}
.nav .row{gap:7px}
.nav button{font-size:13px}
summary{font-weight:600;padding:18px 21px;list-style:none;justify-content:space-between;gap:15px}
summary::-webkit-details-marker{display:none}
summary:after{content:"＋";color:var(--teal);font-size:20px}
details[open] summary:after{content:"−"}
details{margin-top:17px}
.body{padding:0 21px 18px;overflow:auto}
table{width:100%;border-collapse:collapse;text-align:right;font-size:14px}
td,th{padding:11px 12px;border-bottom:1px solid var(--line);font-variant-numeric:tabular-nums}
th{font-size:13px;background:#f3f6f5;color:#43605e}
td:first-child,th:first-child{text-align:left}
tr.strong{background:#ebfaf3;color:var(--teal);font-weight:700}
footer{padding:20px 4px 45px;color:var(--muted);font-size:13px;overflow-wrap:anywhere}
footer p{margin-bottom:7px}
.empty{padding:30px 12px;text-align:center;color:var(--muted)}
@media(max-width:1050px){
 .metric{display:block}.metric small{display:block}
 .hero{padding:24px;column-gap:20px}.tiles{gap:4px}
 .tile{width:9px}.legend{gap:10px}
 .toolbar input{width:180px}
}
@media(max-width:840px){
 .hero{grid-template-columns:1fr}.tiles{gap:5px}.tile{width:100%;height:13px}
 .stats{gap:6px;grid-template-columns:1.25fr 1fr 1fr 1fr 1fr}.metric b{font-size:19px}
 .workspace{grid-template-columns:1fr}#list{max-height:185px}
 .toolbar input{width:170px;margin-left:0;flex:1;min-width:120px}
 .toolbar .row{width:100%}
 #details{min-height:0}
}
@media(max-width:560px){
 header{padding-top:15px;padding-bottom:14px;gap:6px}
 header small{display:none}.brand{gap:6px;font-size:14px}.mark{width:27px;height:27px}
 .switch button{padding:6px 8px;font-size:12px}
 .hero{padding:18px;border-radius:13px}.hero p{font-size:13px}
 .stats{display:flex;flex-wrap:wrap;gap:12px 0}.metric{width:33.33%;padding-left:10px}
 .metric:nth-child(4){padding:0;border:0}.metric small{font-size:12px}.metric b{font-size:17px}
 .legend{font-size:12px}.tiles{gap:4px}.tile{height:16px}
 .toolbar{margin-top:15px;gap:6px}.toolbar .row{display:grid;grid-template-columns:repeat(4,1fr);gap:4px}
 .toolbar button,.toolbar select,.toolbar input{font-size:13px;padding:8px 5px}
 #list{max-height:146px}#list button{padding:7px 10px}
 #details{padding:16px}.flow{gap:6px}.flow>div{padding:9px 6px}.flow b{font-size:15px}.flow small{font-size:12px}
 #details .row{gap:6px;flex-wrap:wrap}.tag{font-size:12px}
 .body{padding:0 12px 14px}
 .quote{padding:10px 12px}.quote p{font-size:15px}.quote small{font-size:12px}
 summary{padding:14px}.nav{margin-top:12px}
}
@media(max-width:700px){
 #matrix table{display:block}#matrix tr:first-child{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
 #matrix tr:not(:first-child){display:grid;grid-template-columns:1fr 1fr;gap:6px 12px;padding:12px 8px;border-bottom:1px solid var(--line)}
 #matrix td{border:0;padding:0;min-width:0;font-weight:600}#matrix td:first-child{grid-column:1/-1}
 #matrix td:not(:first-child){display:flex;align-items:center;justify-content:space-between;gap:3px}
 #matrix td:not(:first-child):before{content:attr(data-label);font-weight:400;font-size:12px;color:var(--muted)}
}
</style>
</head>
<body>
<header>
<div class="brand"><span class="mark" aria-hidden="true"><svg width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 5h7l2 2 2-2h7v14h-7l-2 2-2-2H3zM12 7v14M6 10h3m-3 4h3m6-4h3m-3 4h3"/></svg></span>掌柜智库<small>19 / 证据复核</small></div>
<div id="batches" class="switch" role="group" aria-label="选择题组"></div>
</header>
<main>
<section class="hero" aria-label="同票复核结果">
<div><h1>同一份证据，为什么改判？</h1>
<p>已见合成题 · 复用原模型标签，逐条核对约束。真实问答效果尚未评估。</p></div>
<div><small>24 对原文 · 上下两行分别为问法 A 和 B</small>
<div id="tiles" class="tiles" role="group" aria-label="按原文和问法跳转"></div>
<div id="legend" class="legend"></div></div>
<div class="stats" id="summary"></div>
</section>
<div class="toolbar">
<div id="outcomes" class="row" role="group" aria-label="按结果筛选"></div>
<input id="search" type="search" aria-label="搜索题号、问题或原文" placeholder="搜索题号、问题或原文">
<select id="group" aria-label="按主题筛选"></select>
<button id="reset" type="button">重置</button>
</div>
<div class="workspace">
<section class="panel" aria-label="题目列表"><div class="a-head"><h3>逐题核对</h3><small id="count" aria-live="polite"></small></div><div id="list"></div></section>
<article id="details" class="panel" aria-label="证据与判断" aria-live="polite"></article>
</div>
<details id="ablation"><summary>规则消融 · 去掉一项规则，会多错多少题？</summary>
<div class="body"><div id="matrix"></div>
<p class="muted">两批已见题各有 48 问，复用同一份模型票。独立变换按规则构造，侧重时长边界，不能用于推算真实用户问题的准确率。</p></div>
</details>
<footer><p id="method"></p>
<p>每批分别要求至少 46 问、22 整对通过，且无新增损失、误肯定、错误限制或残缺冲突。通过仅允许后续实验。默认问答、记忆和生产设置未变。</p>
<p>未评估检索召回、真实规划、回答质量及线上成本。本页只读，不发出推理请求。</p><p id="checksum"></p></footer>
</main>
<script id="data" type="application/json">%%DATA%%</script>
<script>%%SCRIPT%%</script>
</body>
</html>
"""


def render(data):
    script = Path(__file__).with_name("precision_view.js").read_text("utf8")
    style = _VIEW.split("<style>")[1].split("</style>")[0]
    view = _VIEW
    for key,source in (("%%STYLE%%",style),("%%TOKEN%%",script)):
        view = view.replace(key,b64encode(sha256(source.encode()).digest()).decode())
    packet = json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(",",":"))
    packet = packet.translate({ord(c):"\\u%04x"%ord(c) for c in "&<>\u2028\u2029"})
    return view.replace("%%SCRIPT%%",script).replace("%%DATA%%",packet)


if __name__ == "__main__":
    print(write(FOLDER/"index.html", render(snapshot())))
