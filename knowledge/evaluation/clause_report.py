"""只从封存原件复建本机复核报告。不向页面传入服务正文或环境配置。"""
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path

from . import clause_benchmark as cases
from . import clause_metrics as metrics


def public_row(row):
    event = next(iter(row["events"]),None)
    issue = None
    if event is None:
        issue = "local"
    elif event["outcome"]!="ok":
        issue = event["outcome"]
    elif event["ms"]>14000:
        issue = "deadline"
    elif row["failed"]:
        issue = "schema"
    audit = [{k:a[k] for k in ("slot","id","rule","model","intent","final") if k in a} for a in row["audit"]]
    return dict(id=row["id"],method=row["method"],observed=row["observed"],votes=row["votes"],
                audit=audit,ok=row["ok"],issue=issue,ms=event["ms"] if event and event["sent"] else None)


def snapshot():
    data = metrics.load()
    rows = [public_row(r) for r in data["rows"]]
    health = [dict(ready=h["ready"],checks=[dict(name=r["name"],correct=r["correct"],
              outcome=next((e["outcome"] for e in r["events"]),"local")) for r in h["checks"]])
              for h in data["health"]]
    base = {k:data[k] for k in ("meta","identity","methods","gates","cost","preflight","scoreable","qualified","production")}
    return dict(**base,cases=cases.controls(),rows=rows,health=health,pins=metrics.probe.pins.PINNED)


def render(data):
    view = Path(__file__).with_name("clause_view.html").read_text("utf8")
    script = Path(__file__).with_name("clause_view.js").read_text("utf8")
    style = view.split("<style>")[1].split("</style>")[0]
    for key,source in (("%%STYLE%%",style),("%%TOKEN%%",script)):
        view = view.replace(key,b64encode(sha256(source.encode()).digest()).decode())
    packet = json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(",",":"))
    packet = packet.translate({ord(c):"\\u%04x"%ord(c) for c in "&<>\u2028\u2029"})
    return view.replace("%%SCRIPT%%",script).replace("%%DATA%%",packet)


def write(target,page):
    if target.is_symlink() or target.resolve()!=target.absolute():
        raise ValueError("invalid_destination")
    if target.exists() and target.read_text("utf8")==page:
        return "identical"
    with target.open("x",encoding="utf8",newline="\n") as file:
        file.write(page)
    return "generated"


if __name__=="__main__":
    print(write(metrics.probe.ROOT/"index.html",render(snapshot())))
