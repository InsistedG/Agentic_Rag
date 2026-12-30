"""独立生成离线报告。只导出预设题、核定片语、低基数决定和脱敏数字。"""
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path

from knowledge.services.constraint_rules import decide
from . import bound_cases as cases
from . import bound_metrics as metrics
from .bound_pins import PINNED


def _decision(question, text, **settings):
    value = decide(question,text)
    return dict(q=question,text=text,rule=value.rule,direction=value.direction,**settings)


def demo():
    duration = []
    for dial in ("10A","5A","unset"):
        prefix = f"在{dial}档" if dial!="unset" else ""
        for n in range(1,61):
            for tone,form in (("positive",f"能测量{n}秒吗？"),("negative",f"测量{n}秒是不是就超限了？")):
                duration.append(_decision(prefix+form,"在10A档测量时间不能超过30秒。",
                                          seconds=n,dial=dial,tone=tone))
    scope = [_decision(q,"仅部分型号支持无线充电。",label=label) for label,q in (
        ("所有型号","所有型号都支持无线充电吗？"),
        ("至少一种","至少一种型号支持无线充电吗？"),
        ("手里这台","我这台能使用无线充电吗？"))]
    return dict(duration=duration,scope=scope)


def _only(row,fields):
    return {k:row[k] for k in fields.split() if k in row}


def _row(row):
    out = _only(row,"id method repeat observed failed ok action path rounds ms first_ms calls input hit output "
                    "gold_hits required unsupported source_errors tool_error limit_ok retrieved checked")
    out["errors"] = [e["outcome"] for e in row["events"] if e["outcome"]!="ok"]
    out["audit"] = [_only(a,"slot id rule model final") for a in row["audit"]]
    if "repeat" in row:
        out["proof"] = [_only(r,"slot cid start end digest target polarity") for r in row["proof"]]
        out["trace"] = [_only(t,"slot iteration ranked owned visible selected approved published") for t in row["trace"]]
    return out


def snapshot():
    data = metrics.load()
    caseset = [_only(c,"id items question expected phrases directions") for c in cases.load_cases()]
    # 首批协议的 unknown 在费用汇总中表示无回执数。缺证题单独从题号和逐题结果重算。
    types = {c["id"]:c["expected"] for c in caseset}
    by_kind = {}
    for method,score in (data["summary"]["quality"] or {}).items():
        by_kind[method] = []
        for repeat,measured in enumerate(score["rounds"],1):
            subset = [r for r in data["facts"] if r["method"]==method and r["repeat"]==repeat]
            totals = {kind:sum(r["ok"] and types[r["id"]]==kind for r in subset)
                      for kind in ("restriction","facts","unknown","clarify")}
            if sum(totals.values())!=measured["correct"]:
                raise ValueError("inconsistent")
            by_kind[method].append(totals)
    return dict(summary=data["summary"],by_kind=by_kind,stopped=data["stopped"],costs=data["costs"],identity=data["identity"],
                pins=PINNED,manifests={k:_only(v,"positions expected sent limit complete postcheck stop start end")
                                       for k,v in data["manifests"].items()},
                health=[dict(name=n,ready=h["ready"],checks=[dict(name=c["name"],correct=c["correct"],
                        outcome=next((e["outcome"] for e in c["events"]),"local")) for c in h["checks"]])
                        for n,h in data["health"].items()],
                cases=caseset,controls=cases.controls(),demo=demo(),
                facts=[_row(r) for r in data["facts"]],pairs=[_row(r) for r in data["pairs"]])


def render(data):
    view = Path(__file__).with_name("bound_view.html").read_text(encoding="utf8")
    js = Path(__file__).with_name("bound_view.js").read_text(encoding="utf8")
    style = view.split("<style>")[1].split("</style>")[0]
    for key,source in (("%%STYLE%%",style),("%%TOKEN%%",js)):
        view = view.replace(key,b64encode(sha256(source.encode()).digest()).decode())
    packet = json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(",",":"))
    packet = packet.translate({ord(s):"\\u%04x"%ord(s) for s in "&<>\u2028\u2029"})
    return view.replace("%%SCRIPT%%",js).replace("%%DATA%%",packet)


if __name__=="__main__":
    page = render(snapshot())
    target = metrics.probe.ROOT/"index.html"
    if target.is_symlink() or target.resolve()!=target.absolute():
        raise SystemExit("invalid_destination")
    if target.exists() and target.read_text("utf8")==page:
        print("identical")
    else:
        with target.open("x",encoding="utf8",newline="\n") as f:
            f.write(page)
        print("generated")
