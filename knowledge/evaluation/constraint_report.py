"""SPEC-152 的离线报告。从冻结记录重算，只展示合成问题与引文位置。"""
from base64 import b64encode
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
import json

from knowledge.test import live_phase12_health as health
from knowledge.test import live_phase12_judge as runner
from . import constraint_benchmark as bench
from . import constraint_judge as scoring
from . import constraint_metrics as metrics

DEV = "7a7c5709b01ad369e61445b282d3d8de2d1833863133d21a0a73e102897c9dd1"
INITIAL_VOTES = "8a2f0613099c7ed61b9d74a7ea8acd58a60f4f60d978917d4bc85042918db55a"
REPLICA_MANIFEST = "449c5810330946cf81515d333d24209d403a89df28ed5172dd94da81e1fd68c0"
HEALTH = ("6023bfedcca93254d1b66ce8e8ad35170a2ec90b866b81faf8f0490011d2945f",
          "ded8c8d8aa056ca075edc62a8dd580b9d97dca491e03b18ad8cfe5b0797971af")


def expenses(rows):
    """未知用量按所涉调用总数单列。统一单价与请求开始时段估算分开。"""
    total = lost = 0
    base = period = Decimal(0)
    for row in rows:
        total += row["calls"]
        if row["usd"] is None:
            lost += row["calls"]
            continue
        if "hit" not in row or not bench.base._metered(row, 84):
            raise ValueError("invalid_billing")
        stamp = datetime.fromisoformat(row["start"])
        if stamp.utcoffset() is None:
            raise ValueError("missing_timezone")
        stamp = stamp.astimezone(timezone.utc)
        peak = stamp.weekday()<5 and (1 <= stamp.hour < 4 or 6 <= stamp.hour < 10)
        price = Decimal(str(row["usd"]))
        base += price
        period += price*(2 if peak else 1)
    return dict(calls=total, unknown=lost, known_usd=float(base), period_usd=float(period))


def _keys(data, keys):
    return {k:data[k] for k in keys.split() if k in data}


def _row(r):
    value = _keys(r, "id method repeat ok action failed calls input output hit usd ms rounds gold_hits "
                     "tool_error limit_ok required")
    value["proof"] = [_keys(p,"slot start end cid target polarity digest") for p in r["proof"]]
    value["trace"] = [_keys(t,"slot iteration ranked owned visible selected approved published") for t in r["trace"]]
    return value


def _cost(report):
    return expenses([dict(start=report["start"],**report["billing"])])


def _paired(rows,cases,stage):
    # 同时通过和同时未通过均计入可比位置。故障不创造效果收益，原计分分母不变。
    result = {m:dict(gained=[],lost=[],comparable=0) for m in bench.METHODS[:2]}
    if stage == "holdout":
        return result
    ix = {(r["repeat"],r["id"],r["method"]):r for r in rows}
    for n in ((1,) if stage=="dev" else (1,2)):
        for c in cases:
            new = ix.get((n,c["id"],"semantic"))
            for m,pair in result.items():
                old = ix.get((n,c["id"],m))
                if not metrics._complete(old,c) or not metrics._complete(new,c):
                    continue
                pair["comparable"] += 1
                if old["ok"] != new["ok"]:
                    pair["gained" if new["ok"] else "lost"].append(
                        c["id"] if stage=="dev" else f"{c['id']}#{n}")
    return result


def _delta(before,after):
    def value(s,k):
        return s["terminal"]["p95"] if k=="p95" else s[k]
    result = {}
    for key in ("calls","input","usd","p95"):
        a,z = value(before,key),value(after,key)
        result[key] = round((z/a-1)*100,2) if a and z is not None else None
    return result


def _display(rows,methods,stage):
    """缺失仍在计分分母内，整轮未执行时不把零分当作观测。"""
    result = {m:{} for m in methods}
    for m,s in methods.items():
        for k,v in {"0":s, **s.get("repeats",{})}.items():
            calls = sum(r["calls"] for r in rows if r["method"]==m and (k=="0" or r["repeat"]==int(k)))
            label = ("仅澄清 " if stage=="holdout" else "") + f'{v["correct"]}/{v["expected"]}'
            result[m][k] = dict(recorded=f'{v["n"]}/{v["expected"]}',
                                score=label if v["n"] else "未执行",calls=calls)
    return result


def batch(rows, cases, controls, judge, *, stage, stop=None):
    dev = stage == "dev"
    if dev:
        methods = {}
        for method in bench.METHODS:
            group = [(c,r) for c in cases for r in rows if r["method"] == method and r["id"] == c["id"]]
            methods[method] = metrics._summary(group)
        summary = dict(methods=methods,blockers=[],recommend=False,release=False)
    else:
        summary = metrics.evaluate(rows,controls,judge)
    comparable = (stage == "replica" and not {"pair_mismatch","incomplete_or_error"}.intersection(summary["blockers"]))
    votes = [] if judge is None else [_keys(v,"id method repeat verdict issue") for v in judge["results"]]
    periods = {m:expenses([r for r in rows if r["method"] == m])["period_usd"]
               if s["usd"] is not None else None for m,s in summary["methods"].items()}
    methods = summary["methods"]
    delta = {m:_delta(methods[m],methods["semantic"]) for m in bench.METHODS[:2]} if comparable else {}
    expected = len(cases)*(3 if dev else 6)
    return dict(expected=expected, missing=expected-len(rows), stop=stop, compare=comparable,
                summary=summary, periods=periods,
                pairs=_paired(rows,cases,stage), delta=delta, display=_display(rows,methods,stage),
                cases=[_keys(c,"id question items expected directions") for c in cases],
                rows=[_row(r) for r in rows], votes=votes, expenses=expenses(rows),
                judge_cost=_cost(judge) if judge else None, digest=metrics.batch_hash(rows))


def _json(path, digest=None):
    raw = path.read_bytes().replace(b"\r\n",b"\n")
    if digest and sha256(raw).hexdigest() != digest:
        raise ValueError("invalid_report")
    return json.loads(raw)


def _rows(folder, digest):
    raw = (folder/"rows.jsonl").read_bytes().replace(b"\r\n",b"\n")
    if sha256(raw).hexdigest() != digest:
        raise ValueError("changed_rows")
    return [json.loads(line) for line in raw.splitlines()]


def _development(controls):
    folder = scoring.ROOT/"dev"
    meta = _json(folder/"manifest.json")
    rows = _rows(folder, DEV)
    cases = bench.development()
    if (meta["stage"] != "diagnostic" or meta["model"] != "deepseek-flash" or meta["complete"] is not True
            or meta["sha256"] != DEV or meta["positions"] != len(rows) or meta["cases"] != bench.base.digest(cases)
            or meta["corpus"] != [bench.base.CORPUS, bench.previous.CORPUS]
            or meta["ownership"] != [bench.base.OWNERS, bench.previous.OWNERS]
            or [(r["id"],r["method"],r["repeat"]) for r in rows] != [
                (c["id"],m,n) for c,m,n in bench.schedule(cases,1)]):
        raise ValueError("invalid_diagnostic")
    return batch(rows,cases,controls,None,stage="dev")


def _evaluation(controls, *, replica=False):
    stage = "replica" if replica else "holdout"
    folder = scoring.ROOT/stage
    judge_path = scoring.ROOT/("replica_judge" if replica else "judge")
    cases = bench.load_cases()
    if replica:
        # 中止时只接受原定顺序的前缀。不送裁判，缺失位置留在分母里。
        meta = _json(folder/"manifest.json",REPLICA_MANIFEST)
        rows = _rows(folder,runner.REPLICA)
        order = [(c["id"],m,n) for c,m,n in bench.schedule(cases,2)]
        if (meta.get("stage") != "replica" or meta.get("complete") is not False
                or meta.get("positions") != len(rows) or judge_path.exists()
                or meta.get("expected") != 120 or meta.get("sha256") != runner.REPLICA
                or meta.get("stop") not in ("missing_receipts","insufficient_reserve")
                or [(r["id"],r["method"],r["repeat"]) for r in rows] != order[:len(rows)]):
            raise ValueError("invalid_partial")
        data = batch(rows,cases,controls,None,stage=stage,stop=meta["stop"])
        stored = _json(folder/"summary.json")
    else:
        rows = runner.frozen(folder)
        judge = _json(judge_path/"semantic.json",INITIAL_VOTES)
        data = batch(rows,cases,controls,judge,stage=stage)
        if judge["batch"] != data["digest"]:
            raise ValueError("wrong_batch")
        stored = _json(judge_path/"summary.json")
    if json.dumps(data["summary"],sort_keys=True) != json.dumps(stored,sort_keys=True):
        raise ValueError("invalid_summary")
    return data


def snapshot():
    controls = runner.controls()
    batches = dict(holdout=_evaluation(controls),dev=_development(controls),replica=_evaluation(controls,replica=True))
    checks = [dict(start=r["start"],**r["billing"]) for f,h in zip(health.groups(scoring.ROOT),HEALTH,strict=True)
              for r in _json(f,h)["checks"]]
    return dict(recommend=False, release=False, batches=batches, calibration=controls["controls"],
                control_cost=_cost(controls), health=expenses(checks), earlier_unbilled=2)


def render(data):
    packet = json.dumps(data,ensure_ascii=False,separators=(",",":"),allow_nan=False)
    packet = packet.replace("&",r"\u0026").replace("<",r"\u003c").replace(">",r"\u003e")
    token = b64encode(sha256(SCRIPT.encode()).digest()).decode()
    return (PAGE.replace("%%TOKEN%%",token).replace("%%SCRIPT%%",SCRIPT)
            .replace("%%DATA%%",packet))


PAGE = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; connect-src 'none'; base-uri 'none'; form-action 'none'; style-src 'unsafe-inline'; script-src 'sha256-%%TOKEN%%'">
<title>语义决策与反证推理 · 掌柜智库</title>
<style>
:root{--ink:#172f39;--muted:#526770;--teal:#006c62;--tint:#e3f5ee;--red:#af3a25;--rose:#fdf0eb;
--gray:#eef2f4;--line:#d8e1e2;--paper:white;--gold:#92540d;color-scheme:light}
*{box-sizing:border-box}
body{margin:0;background:#f4f7f7;color:var(--ink);font:14px/1.58 "Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums}
button,input{font:inherit;color:inherit}
button{cursor:pointer;background:none;border:0;padding:0}
button:not(:disabled):hover{background:#e8f0f0}
:focus-visible{outline:3px solid #147fb1;outline-offset:2px}
button:disabled{cursor:default;opacity:.5}
h1,h2,h3,p{margin:0}
h1{font-size:clamp(24px,3.3vw,35px);line-height:1.3;letter-spacing:-.6px}
h2{font-size:19px;line-height:1.4}
h3{font-size:16px}
p,small{color:var(--muted)}
small,.small{font-size:12px}
b,strong,th{font-weight:650}
code,.code{font:12px/1.5 Consolas,monospace;overflow-wrap:anywhere}
.wrap{width:min(1280px,94%);margin:auto}
header{background:var(--paper);border-bottom:1px solid var(--line)}
.row,.brand,.flex,.tabs,.bar,.question,.nav{display:flex;align-items:center;gap:12px}
.row{justify-content:space-between;flex-wrap:wrap}
.brand{gap:10px;min-height:57px;font-size:16px;font-weight:700}
.brand span{color:var(--muted);font-size:13px;font-weight:400}
.brand span:before{content:'/';color:#97abad;margin:0 14px 0 5px}
.stamp{display:flex;gap:6px;align-items:center;font-size:12px;color:var(--muted)}
.stamp:before{content:"";display:inline-block;width:7px;height:7px;border:2px solid var(--teal);border-radius:50%}
.intro{padding:30px 0 21px}
.intro p{margin-top:8px}
.eyebrow{color:var(--teal);font-weight:700;font-size:12px;letter-spacing:1px;margin-bottom:5px}
aside{border-left:3px solid #c37a31;padding:3px 0 3px 16px;max-width:410px}
aside p{font-size:13px;line-height:1.7;margin-top:3px!important}
aside b{color:#864607}
.card{background:white;border:1px solid var(--line);border-radius:13px;overflow:hidden;margin-bottom:18px;box-shadow:0 2px 2px #223b4504}
.heading{padding:14px 21px;border-bottom:1px solid var(--line);gap:10px}
.tabs{gap:4px;flex-wrap:wrap}
.tabs button,.nav button{padding:7px 13px;border-radius:7px;font-size:13px;font-weight:550}
.tabs button[aria-pressed=true]{background:var(--ink);color:white}
#rounds{background:var(--gray);padding:3px;border-radius:9px;gap:2px}
#rounds button{padding:5px 13px}
#rounds button[aria-pressed=true]{background:white;color:var(--teal);box-shadow:0 1px 4px #0d2b3f1e}
.callout{margin:12px 21px 2px;padding:9px 12px;background:#f0f6f6;color:#26474c;border-radius:6px;font-size:13px}
.callout.warn{background:#fff6e9;color:#844c14}
.scroll{overflow-x:auto}
table{border-collapse:collapse;width:100%;text-align:right;white-space:nowrap}
th{font-size:12px;color:var(--muted)}
td,th{padding:10px 17px;border-bottom:1px solid #e9eeef}
tr:last-child td{border-bottom:0}
th:first-child,td:first-child{text-align:left}
th:last-child,td:last-child{padding-right:21px}
.matrix{min-width:830px}
.matrix th:first-child,.matrix td:first-child{padding-left:22px;position:sticky;left:0;background:white}
.matrix td{font-weight:520}
.matrix .last td{background:#f1f9f6;color:#0c5f56}
.bar{justify-content:flex-end;gap:10px}
.bar b{min-width:45px}
progress{appearance:none;border:none;height:7px;width:clamp(62px,8vw,121px);background:var(--gray);border-radius:5px}
progress::-webkit-progress-bar{background:var(--gray);border-radius:5px}
progress::-webkit-progress-value{background:#75909e;border-radius:5px}
.last progress::-webkit-progress-value{background:var(--teal)}
progress::-moz-progress-bar{background:var(--teal)}
details>summary{cursor:pointer;font-weight:600}
details>summary::marker{color:var(--teal)}
.note{font-size:13px;line-height:1.65;color:var(--muted)}
#costs{border-top:1px solid var(--line);padding:11px 21px;font-size:13px}
#costs .note{margin:8px 0 0}
#filter button{font-weight:400;padding:5px 11px}
#filter button[aria-pressed=true]{color:var(--teal);background:var(--tint);font-weight:600}
.search{min-width:0;max-width:100%;width:222px;border:1px solid #cddadb;border-radius:8px;background:white;padding:6px 10px}
.search::placeholder{color:#657982}
.grid{display:grid;grid-template-columns:minmax(235px,26%) minmax(0,1fr)}
#list{background:#f9fbfb;border-right:1px solid var(--line);max-height:650px;overflow:auto;scrollbar-color:#b5c8c8 transparent}
.question{display:block;width:100%;text-align:left;padding:14px 17px 14px 18px;border-bottom:1px solid var(--line);border-left:3px solid transparent}
.question[aria-current=true]{background:#e1f2ed;border-left-color:var(--teal)}
.question .label{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden;font-size:13px;margin-top:5px}
.question .code{font-weight:bold;color:#3c5d67}
.question[aria-current=true] .code{color:var(--teal)}
.dots{display:flex;gap:5px;font-size:11px;line-height:17px;text-align:center}
.dot{width:17px;border-radius:5px}
.ok{background:var(--tint);color:var(--teal)}
.fail{background:var(--rose);color:var(--red)}
.none{background:#e7edef;color:#4e636c}
#detail{padding:18px 22px 24px;min-width:0}
.nav{gap:6px}
.nav button{font-size:12px;padding:4px 9px;border:1px solid var(--line);font-weight:500}
#detail h3{font-size:18px;margin-top:10px;line-height:1.65}
.tag{display:inline-block;font-size:12px;font-weight:600;padding:3px 9px;border-radius:5px}
.goal{display:flex;flex-wrap:wrap;gap:8px 14px;margin:9px 0 19px;color:var(--muted);font-size:13px}
.goal span{border-left:2px solid #94aaa9;padding-left:8px}
.triple{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}
.method{border:1px solid var(--line);border-radius:10px;padding:13px 14px;min-width:0}
.method:last-child{border-color:#a6cfc4}
.method .row{gap:6px}
.method p{font-size:13px;line-height:1.75}
.method .result{margin:12px 0 4px;font-size:17px;line-height:1.45}
.proof{border-top:1px solid #e3eaeb;padding:10px 0 1px;font-size:12px;margin-top:10px}
.proof code{display:block;font-size:12px;line-height:1.7;user-select:all;margin-top:3px}
.proof small{display:block}
.trace{border-top:1px solid var(--line);margin-top:16px;padding-top:12px}
.trace p{margin:7px 0}
.trace td,.trace th,.calib td,.calib th{padding:7px 10px;font-size:12px}
.trace td.hit{color:var(--teal);font-weight:bold}
#empty{padding:24px;font-size:14px}
.calib{padding:16px 21px}
.calib p{margin-top:9px}
footer{padding:0 0 32px;line-height:1.8}
[hidden]{display:none!important}
@media(max-width:950px){
 .intro{padding:19px 0}.intro aside{max-width:none}
 .triple{grid-template-columns:1fr}.method .result{font-size:16px;margin-top:5px}
 .grid{grid-template-columns:230px minmax(0,1fr)}
 .search{width:100%}
}
@media(max-width:695px){
 .wrap{width:calc(100% - 24px)}.brand span{display:none}.heading{padding:12px 13px}
 .intro p{font-size:13px}.grid{display:block}#detail{padding:13px}
 #list{display:flex;max-height:none;border-right:0;border-bottom:1px solid var(--line)}
 .question{flex:none;width:184px;padding:10px;border-bottom:0}
 .tabs button,#filter button{font-size:12px;padding:6px 8px}.tabs{gap:3px}
 .matrix th:first-child,.matrix td:first-child{padding-left:12px;padding-right:9px;box-shadow:3px 0 4px #19393909}
 .callout{margin:10px 13px 2px}#costs,.calib{padding:12px 13px}
 #detail h3{font-size:16px}.matrix{min-width:730px}td,th{padding:8px 12px}
}
</style>
</head>
<body>
<header><div class="wrap row">
<div class="brand">
<svg width="29" height="29" viewBox="0 0 32 32" aria-hidden="true">
<rect width="32" height="32" rx="9" fill="#006c62"/><path d="M7 9h18m-18 5h13M7 19h8" stroke="#fff" stroke-width="2.5" stroke-linecap="round"/>
<path d="m17 23 2.5 2.5 6-7" stroke="#b2f3d0" stroke-width="2.5" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg>
掌柜智库<span>Agent 评测</span></div>
<span class="stamp">本地只读报告　·　2026-12-29</span>
</div></header>
<main class="wrap">
<div class="row intro">
<div><div class="eyebrow">PHASE 12　/　商品手册问答</div>
<h1>语义决策与反证推理</h1><p>逐款核对原文依据，再判断给定条件下的能力是否成立。</p></div>
<aside><b>保留默认 Agent</b><p id="decision">首批 108 次模型请求未收到用量回执。复验和旧题单独记录，生产发布关闭。</p></aside>
</div>
<section class="card" aria-label="三版对照">
<div class="row heading">
<div class="tabs" id="batches" role="group" aria-label="查看批次"></div>
<div class="tabs" id="rounds" role="group" aria-label="查看轮次"></div></div>
<p id="info" class="callout" role="status"></p>
<div class="scroll" tabindex="0" role="region" aria-label="对照指标"><table class="matrix">
<thead><tr><th>策略</th><th>已记录 / 计划</th><th>严格通过</th><th>限制命中</th><th>限制误报</th><th>执行失败</th><th title="已记录的模型调用">已发请求</th><th>终态 P95</th><th>裁判支持</th></tr></thead>
<tbody id="metrics"></tbody></table></div>
<details id="costs"><summary>同题配对、计费估算与采用门槛</summary><div id="bill"></div></details>
</section>
<section class="card" aria-label="逐题对照">
<div class="row heading">
<div class="flex"><h2>逐题核对</h2><small id="count" aria-live="polite"></small></div>
<div class="tabs" id="filter" role="group" aria-label="筛选题目"></div>
<input id="search" type="search" class="search" placeholder="搜索题号、问题或型号" aria-label="搜索题号、问题或型号">
</div>
<div class="grid">
<nav id="list" aria-label="评测问题"></nav>
<div id="detail"></div></div>
</section>
<details class="card calib"><summary id="controls"></summary><div id="calibration"></div></details>
<footer class="note">数据来自合成问题和获准使用的手册。三种策略共用 DeepSeek Flash、本地 BGE 和同一知识库。重复轮次不能视为独立新题。<br>原片编号按字符串展示，偏移从 0 开始，右端不含在引文内。页面无外部请求，不含手册正文或模型原始回复。</footer>
</main>
<script type="application/json" id="snapshot">%%DATA%%</script>
<script>%%SCRIPT%%</script>
</body></html>
"""


SCRIPT = r"""'use strict';
const el=id=>document.getElementById(id);
const data=JSON.parse(el('snapshot').textContent);
const methods=['agent','candidate','semantic'];
const versions={agent:'现有 Agent',candidate:'Phase 11',semantic:'Phase 12'};
const actions={facts:'原文事实',restriction:'明确限制',conflict:'证据冲突',clarify:'请求补充型号',failed:'执行失败',
 verification_rejected:'核验未通过',no_progress:'无新增证据',insufficient:'证据不足',empty:'未检出依据',
 unknown:'证据不足',budget:'达到预算',exhausted:'补查已用尽',partial:'部分回答',unsupported:'依据不足'};
const reasons={pair_mismatch:'位置不全或错位',incomplete_or_error:'执行或计量不完整',regression:'同题退步',
 quality:'单轮严格通过率不足',direction:'限制漏判或误报',coverage:'总分或双品覆盖不足',calls:'调用降幅不足',
 input:'输入用量',cost:'同价费用',p95:'终态 P95',judge_incomplete:'裁判未全部有效',semantic_regression:'语义支持数退步'};
const tags={all:'全部',restriction:'限制',unknown:'缺证',gained:'改善',lost:'退步',incorrect:'未通过',error:'故障',missing:'未执行'};
const tally=(xs,test)=>xs.filter(test).length;
const action=k=>actions[k]||'其他终态';
const usd=n=>n==null?'未知':'$'+n.toFixed(9);
const ms=n=>n==null?'—':n<1000?n.toFixed(1)+' 毫秒':(n/1000).toFixed(2)+' 秒';
const dir=k=>k==='refutes'?'明确限制':'支持或直接事实';
const node=(tag,text,cls)=>{
 const e=document.createElement(tag);
 if(text!=null)e.textContent=text;
 if(cls)e.className=cls;
 return e;
};
const btn=(text,click)=>{
 const b=node('button',text);b.type='button';b.addEventListener('click',click);return b;
};
const para=(parent,text)=>parent.append(node('p',text,'note'));
const line=(table,values,head=false)=>{
 const tr=node('tr');
 for(const v of values){
  const cell=node(head?'th':'td');
  if(v instanceof Node)cell.append(v);else cell.textContent=v;
  tr.append(cell);
 }
 table.append(tr);return tr;
};
const scrollTable=box=>{
 const wrap=node('div',null,'scroll');wrap.tabIndex=0;
 const t=node('table');wrap.append(t);box.append(wrap);return t;
};
const choose=(id,choices,current,change,disabled=[])=>{
 const strip=el(id),prev=strip.contains(document.activeElement);
 strip.replaceChildren();
 for(const [key,name] of Object.entries(choices)){
  const b=btn(name,()=>change(key));
  b.setAttribute('aria-pressed',String(key===current));b.disabled=disabled.includes(key);
  strip.append(b);
  if(prev&&key===current)b.focus({preventScroll:true});
 }
};
const hasReplica=Boolean(data.batches.replica);
let stage=hasReplica?'replica':'dev',round=hasReplica&&data.batches.replica.missing?'1':'0',filter='all',selected='',shown=[],group;
let index=new Map(),votes=new Map();
const key=(id,m,n)=>[id,m,n].join(':');
const keyed=rows=>new Map(rows.map(r=>[key(r.id,r.method,r.repeat),r]));
const at=(c,m,n)=>index.get(key(c.id,m,n));
const rounds=()=>stage==='dev'?[1]:round==='0'?[1,2]:[Number(round)];
const status=r=>!r?'未执行':r.failed?'执行失败':r.tool_error?'工具异常':r.ok?'通过':'未通过';
const color=r=>!r||r.failed?'none':r.ok?'ok':'fail';
const paired=(c,n,k)=>methods.slice(0,2).some(m=>group.pairs[m][k].includes(stage==='dev'?c.id:c.id+'#'+n));
function compared(){
 const old=stage==='dev',initial=stage==='holdout';
 const turns=rounds(),n=group.cases.length*turns.length;
 const valid=group.compare;
 el('info').className='callout'+(initial||!old&&!valid?' warn':'');
 let info;
 if(old)info='旧题诊断 · 10 道已揭晓题，只跑一轮。N04、N06、N12 的限制识别已纠正。N02 仍未通过，Phase 11 有一次无回执。';
 else if(initial)info='首批故障 · 120 个位置中，108 个需要模型的请求均失败。通过的 12 个位置仅为本地澄清，无法比较决策质量或性能。';
 else if(!valid)info='复验中止 · 连续两次用量不完整。已记录 '+group.rows.length+'/120 个位置，剩余 '+group.missing+' 个未执行，仍计入分母。裁判未运行，两轮效果与性能不可比较。';
 else info='独立复验 · 原有 20 题，两轮交换顺序。'+(group.summary.blockers.length?'未达采用门槛，详见下方阻断项。':'该次结果符合阈值，首批故障仍单独保留。')+' 不与首批合并。';
 el('info').textContent=info;
 el('metrics').replaceChildren();
 for(const m of methods){
  const s=group.summary.methods[m],v=turns.length===2||old?s:s.repeats[round];
  const meter=node('div',null,'bar');
  if(!initial&&(old||valid)){
   const bar=node('progress');bar.max=n;bar.value=v.correct;
   bar.setAttribute('aria-label',versions[m]+' 严格通过');meter.append(bar);
  }
  const record=group.display[m][round];
  meter.append(node('b',record.score));
  const judged=group.votes.filter(x=>x.method===m&&turns.includes(x.repeat));
  const support=tally(judged,x=>x.verdict===1);
  const validVotes=tally(judged,x=>x.verdict!==null);
  const judgeText=old?'未安排':!group.judge_cost?'未运行':!validVotes?'不可评':support+'/'+judged.length+(validVotes<judged.length?' *':'');
  const restrictions=tally(group.cases,c=>c.expected==='restriction')*turns.length;
  const tr=line(el('metrics'),[versions[m],record.recorded,meter,initial||!v.n?'—':v.restriction+'/'+restrictions,
       initial||!v.n?'—':v.false_blocks,v.n?v.errors:'—',record.calls,valid?ms(v.terminal.p95):'—',judgeText]);
  if(m==='semantic')tr.className='last';
 }
 costs();
}
function costs(){
 const box=el('bill');box.replaceChildren();
 if(stage!=='holdout'){
  para(box,'以下按完整批次对比 Phase 12。仅将同轮双方执行、工具和计量均有效的结果用于改善与退步分析。严格计分仍保留全部位置。');
  const changes=scrollTable(box),pct=n=>n==null?'—':(n>0?'+':'')+n.toFixed(2)+'%';
  line(changes,['比较对象','可比位置','改善','退步','模型调用','输入量','同价费用','终态 P95'],true);
  for(const m of methods.slice(0,2)){
   const p=group.pairs[m],d=group.delta[m]||{};
   line(changes,[m==='agent'?'相对现有 Agent':'相对 Phase 11',p.comparable,p.gained.length,p.lost.length,
    pct(d.calls),pct(d.input),pct(d.usd),pct(d.p95)]);
  }
  for(const m of methods.slice(0,2)){
   const p=group.pairs[m];
   if(p.gained.length||p.lost.length)para(box,versions[m]+' 对照　改善 '+(p.gained.join('、')||'无')+'　退步 '+(p.lost.join('、')||'无')+(stage==='dev'?'。':'。# 后为轮次。'));
  }
 }
 const totals=group.expenses;
 const note=totals.unknown?'其中 '+totals.unknown+' 次调用所在记录用量不完整，总额未知。':'均有完整回执。';
 para(box,'以下费用按整个批次统计。业务共 '+totals.calls+' 次模型请求，'+note+' 只合计有完整用量的记录。');
 const t=scrollTable(box);
 line(t,['策略或环节','调用','输入 Token','缓存命中','输出 Token','非峰基准','已知时段估算'],true);
 for(const m of methods){
  const s=group.summary.methods[m],r=group.rows.filter(v=>v.method===m);
  const value=s.usd==null?null:group.periods[m];
  line(t,[versions[m],r.reduce((n,x)=>n+x.calls,0),s.input??'未知',s.hit??'未知',s.output??'未知',usd(s.usd),usd(value)]);
 }
 const amount=(label,a)=>line(t,[label,a.calls,'—','—','—',usd(a.known_usd),usd(a.period_usd)]);
 amount('业务已知部分',totals);
 if(group.judge_cost)amount('本批裁判',group.judge_cost);
 amount('校准（全阶段一次）',data.control_cost);
 const h=data.health;
 para(box,'合成预检和可用性诊断共 '+(h.calls+data.earlier_unbilled)+' 次，'+(h.unknown+data.earlier_unbilled)+' 次无回执，已知时段估算 '+usd(h.period_usd)+'。费用以提供方账单为准。');
 para(box,'采用条件包括每轮至少 18/20，限制 6/6 且无误报，无执行异常、逐题退步或双品覆盖下降。须总分提升、裁判有效且支持数不退步。调用减少至少 5%，输入和同价费用不增加，P95 增幅不超过 5%。');
 if(stage!=='dev'){
  const text=group.summary.blockers.map(k=>reasons[k]).join('、');
  para(box,text?'未通过或不可验证的条件包括 '+text+'。':'复验符合预登记阈值。首批仍不可比较，不自动启用。');
 }
 para(box,'批次 SHA-256　'+group.digest);box.lastChild.classList.add('code');
}
function matches(c){
 const q=el('search').value.trim().toLowerCase();
 if(q&&![c.id,c.question,...c.items].join(' ').toLowerCase().includes(q))return false;
 if(['restriction','unknown'].includes(filter))return c.expected===filter;
 return rounds().some(n=>{
  const last=at(c,'semantic',n);
  if(filter==='lost'||filter==='gained')return paired(c,n,filter);
  if(filter==='incorrect')return last?.ok===false;
  if(filter==='missing')return methods.some(m=>!at(c,m,n));
  if(filter==='error')return methods.some(m=>{const r=at(c,m,n);return r&&(r.failed||r.tool_error||r.usd==null);});
  return true;
 });
}
function refreshList(reset=false){
 choose('filter',tags,filter,k=>{filter=k;refreshList(true);},group.missing?[]:['missing']);
 const nav=el('list');
 const previous=reset?0:nav.scrollTop,left=reset?0:nav.scrollLeft;
 shown=group.cases.filter(matches);
 if(reset||!shown.some(c=>c.id===selected))selected=shown[0]?.id||'';
 el('count').textContent=shown.length+' / '+group.cases.length+' 题';
 nav.replaceChildren();
 for(const c of shown){
  const b=btn(null,()=>select(c.id));
  b.id='case-'+c.id;b.className='question';b.setAttribute('aria-current',String(c.id===selected));
  const top=node('div',null,'row');
  top.append(node('span',c.id+' · '+action(c.expected),'code'));
  const dots=node('div',null,'dots');
  for(const m of methods){
   const rs=rounds().map(n=>at(c,m,n));
   const good=tally(rs,r=>r?.ok);
   const all=rs.every(r=>r&&!r.failed);
   const d=node('span',!all?'—':good===rs.length?'✓':good?'½':'×','dot '+(!all?'none':good===rs.length?'ok':'fail'));
   d.title=versions[m]+' '+rs.map(status).join('、');d.setAttribute('aria-label',d.title);dots.append(d);
  }
  top.append(dots);
  b.append(top,node('span',c.question,'label'));
  nav.append(b);
 }
 nav.scrollTop=previous;nav.scrollLeft=left;
 if(!shown.length){
  const p=node('div',null,'empty');p.id='empty';
  p.append(node('p','没有匹配的题目。'),btn('清除筛选',()=>{filter='all';el('search').value='';refreshList(true);}));
  el('detail').replaceChildren(p);return;
 }
 detail();
}


function methodCard(c,m,n){
 const r=at(c,m,n),tag=node('div',null,'method');
 const head=node('div',null,'row');
 head.append(node('b',versions[m]),node('span',status(r),'tag '+color(r)));tag.append(head);
 if(!r){para(tag,'该位置未执行，仍保留在分母内。');return tag;}
 tag.append(node('div',action(r.action),'result'));
 para(tag,'模型 '+r.calls+' 次 · '+(r.failed?'故障耗时 ':'')+ms(r.ms));
 if(r.failed){para(tag,r.usd==null?'未收到完整用量回执。':'已记录故障及用量。');return tag;}
 if(r.usd==null)para(tag,'用量不完整，实付未知。');
 if(r.required)para(tag,'原片、片语、方向均命中 '+r.gold_hits+' / '+r.required+' 款');
 const vote=votes.get(key(c.id,m,n));
 if(vote)para(tag,'裁判 · '+(vote.verdict===1?'支持参考陈述':vote.verdict===null?'不可评':vote.issue==='no_evidence'?'无引文，计零':'未支持参考陈述'));
 for(const p of r.proof){
  const piece=node('div',null,'proof');
  const direction=c.directions[p.slot];
  const label=!p.target?'补充引文':p.polarity===direction?'方向一致':'方向不符';
  const hue=!p.target?'none':p.polarity===direction?'ok':'fail';
  piece.append(node('div','商品 '+(p.slot+1)+' · '+dir(p.polarity)),
    node('span',label,'tag '+hue),node('code','原片 '+p.cid),
    node('small','位置 ['+p.start+', '+p.end+')　摘要 '+p.digest.slice(0,10)));
  tag.append(piece);
 }
 if(!r.proof.length)para(tag,'无发布引文');
 return tag;
}
function traces(parent,c,n){
 const rows=methods.flatMap(m=>(at(c,m,n)?.trace||[]).map(x=>[m,x]));
 if(!rows.length)return;
 const box=node('details',null,'trace');
 box.append(node('summary','查看逐商品证据轨迹'));
 para(box,'前两列阶段统计原片，入模起统计行数。✓ 表示找到指定原片，入模后还要求命中片语。此处不判断方向。');
 const table=scrollTable(box);
 line(table,['策略','取证','商品','重排','归属','入模','初选','核验','发布'],true);
 for(const [m,r] of rows){
  const fields=['ranked','owned','visible','selected','approved','published'];
  const tr=line(table,[versions[m],r.iteration?'补查 '+r.iteration:'初次',r.slot,
    ...fields.map(k=>r[k]?String(r[k][0])+(r[k][1]?' ✓':''):'—')]);
  fields.forEach((k,i)=>{if(r[k]?.[1])tr.children[i+3].className='hit';});
 }
 parent.append(box);
}
function detail(){
 const i=shown.findIndex(c=>c.id===selected),c=shown[i],box=el('detail');
 box.replaceChildren();
 const top=node('div',null,'row'),nav=node('div',null,'nav');
 for(const d of [-1,1]){
  const b=btn(d===1?'下一题 →':'← 上一题',()=>{
   select(shown[i+d]?.id,true);
   const target=box.querySelectorAll('.nav button')[d===1?1:0];
   (target.disabled?box.querySelector('.nav button:not(:disabled)'):target)?.focus({preventScroll:true});
  });
  b.disabled=!shown[i+d];nav.append(b);
 }
 top.append(node('span',c.id+'　预期 · '+action(c.expected),'tag none'),nav);
 box.append(top,node('h3',c.question));
 const goals=node('div',null,'goal');
 c.items.forEach((item,j)=>goals.append(node('span',(j+1)+'　'+item+(c.directions[j]?'　·　'+dir(c.directions[j]):''))));
 box.append(goals);
 for(const n of rounds()){
  const label=node('div',null,'row');label.style.margin='12px 0 8px';
  label.append(node('b',n===1?'第一轮':'第二轮'));
  const order=group.rows.filter(r=>r.id===c.id&&r.repeat===n).map(r=>versions[r.method]);
  label.append(node('small',order.length?'执行顺序　'+order.join(' → '):'本轮未执行'));
  box.append(label);
  const cards=node('div',null,'triple');
  for(const m of methods)cards.append(methodCard(c,m,n));
  box.append(cards);traces(box,c,n);
 }
 const note=node('p','列表标记依次对应现有版、Phase 11、Phase 12。✓ 为通过，× 为未通过，½ 为仅一轮通过，— 为故障或未执行。改善和退步按 Phase 12 与任一对照的同轮结果判断，排除执行失败。','note');
 note.style.marginTop='18px';box.append(note);
}
function update(){
 group=data.batches[stage];index=keyed(group.rows);votes=keyed(group.votes);
 choose('batches',{replica:hasReplica?'独立复验':'复验未启动',holdout:'首批记录',dev:'旧题诊断'},
  stage,k=>{stage=k;round=data.batches[k].missing?'1':'0';selected='';filter='all';el('search').value='';update();},hasReplica?[]:['replica']);
 el('rounds').hidden=stage==='dev';
 choose('rounds',{'0':'两轮合计','1':'第一轮','2':'第二轮'},round,k=>{round=k;update();});
 compared();refreshList();
}
function calibration(){
 const box=el('calibration'),c=data.calibration;
 el('controls').textContent='裁判校准　'+c.correct+' / '+c.expected+'　·　查看正负控';
 para(box,'RAGAS 0.4.3 自然语言推断。四组历史断言可补同片紧邻前文，另有两组合成的条件例外。新题只看发布的原句。校准通过不能证明回答都正确。');
 const table=scrollTable(box),types={correct:'正确断言',wrong_fact:'事实或方向错误',wrong_item:'商品错误',wrong_condition:'条件错误'};
 line(table,['编号','检验项','预期支持','实际支持','结果'],true);
 const yn=v=>v===1?'是':v===0?'否':'不可评';
 for(const r of c.rows)line(table,[r.id,types[r.kind],yn(r.expected),yn(r.verdict),r.expected===r.verdict?'通过':'失败']);
}
el('search').addEventListener('input',()=>refreshList(true));
function select(id,auto=false){
 if(!id)return;
 selected=id;
 for(const b of el('list').children)b.setAttribute('aria-current',String(b.id==='case-'+id));
 if(auto){
  const nav=el('list'),item=el('case-'+id);
  const a=nav.getBoundingClientRect(),b=item.getBoundingClientRect();
  if(b.top<a.top)nav.scrollTop+=b.top-a.top;
  if(b.bottom>a.bottom)nav.scrollTop+=b.bottom-a.bottom;
  if(b.left<a.left)nav.scrollLeft+=b.left-a.left;
  if(b.right>a.right)nav.scrollLeft+=b.right-a.right;
 }
 detail();
}
calibration();update();
"""


if __name__ == "__main__":
    page = render(snapshot())
    (scoring.ROOT/"index.html").write_text(page,encoding="utf8",newline="\n")
