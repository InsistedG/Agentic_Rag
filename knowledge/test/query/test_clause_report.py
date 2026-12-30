"""SC-545 / TEST-545 · 无网络单文件，对照可追溯且不泄露额外字段。"""
from base64 import b64encode
from hashlib import sha256
import json
import re

import pytest

from knowledge.evaluation import clause_report as report


def test_scope_and_controls():
    html=report.render({})
    for label in ("手册复核对照","结果总览","逐题复核","验收与费用","合成原句","默认问答","问法","失败类型"):
        assert label in html
    for name in ("overview","inspect","ledger","variant","failure","group","pairList","compare"):
        assert html.count('id="'+name+'"')==1


@pytest.mark.parametrize("payload",[
    '</script><script>window.bad=true</script>',"<img src=x onerror=alert(1)>",
    "<!--","</style>","a\u2028b\u2029c","<svg/onload=f()>","a&b","%%SCRIPT%%","%%DATA%%",
])
def test_inline_json_escape(payload):
    html=report.render(dict(text=payload))
    packet=re.search('<script id="data" type="application/json">(.*?)</script>',html,re.S).group(1)
    assert json.loads(packet)==dict(text=payload)
    assert not any(c in packet for c in "<>&\u2028\u2029")
    assert html.count("<script")==html.count("</script>")==2


def test_csp_and_static_document():
    html=report.render({})
    assert "default-src 'none'" in html and "connect-src 'none'" in html
    assert "base-uri 'none'" in html and "form-action 'none'" in html
    for tag in ("script","style"):
        source,=re.findall(f"<{tag}>(.*?)</{tag}>",html,re.S)
        digest=b64encode(sha256(source.encode()).digest()).decode()
        assert f"{tag}-src 'sha256-{digest}'" in html
    assert not re.search(r"(https?:|\.innerHTML|\.outerHTML|insertAdjacentHTML|document\.write|fetch\(|eval\(|"
                         r"XMLHttpRequest|WebSocket|sendBeacon|localStorage|sessionStorage|<iframe|unsafe-inline)",html)
    ids=re.findall(r'\bid="([^"]+)"',html.split("<body>")[1].split("<script")[0])
    assert len(ids)==len(set(ids))
    assert all(label in ids for label in re.findall(r'\bfor="([^"]+)"',html.split("<script")[0]))
    assert "aria-live" in html and "focus-visible" in html


def test_ok_row_export_whitelist():
    source=dict(id="K01A",method="clause",observed="supports",failed=False,ok=True,votes=["allow"],
                audit=[dict(id=11,slot=1,model="allow",rule="within",intent="action",final="supports",extra="omit")],
                question="omit",other="omit",events=[dict(ms=250,sent=True,outcome="ok",raw="omit")])
    public=report.public_row(source)
    assert public["ms"]==250 and public["issue"] is None and public["votes"]==["allow"]
    assert not any(x in json.dumps(public) for x in ("omit","events","extra"))
    assert set(public["audit"][0])=={"id","slot","model","rule","intent","final"}


@pytest.mark.parametrize("code",["quota","rate_limit","invalid_usage","schema","local"])
def test_failure_flag(code):
    row=dict(id="K01A",method="bound",failed=True,observed="invalid",votes=[],ok=False,audit=[])
    row["events"]=[] if code=="local" else [dict(sent=True,outcome="ok" if code=="schema" else code,ms=250)]
    assert report.public_row(row)["issue"]==code


def test_measurements_and_mismatches(isolated):
    from knowledge.evaluation import clause_metrics as metrics
    data=metrics.load()
    out=report.snapshot()
    assert out["methods"]==data["methods"] and out["cost"]==data["cost"]
    assert out["scoreable"]==data["scoreable"] and out["gates"]==data["gates"]
    assert out["production"] is False and len(out["cases"])==24
    assert len(out["rows"])==len(data["rows"])
    for public,row in zip(out["rows"],data["rows"],strict=True):
        assert public==report.public_row(row)
    assert "events" not in json.dumps(out)
    assert report.render(out)==report.render(report.snapshot())


def test_refuse_overwrite_and_identical(tmp_path):
    f=tmp_path/"index.html"
    assert report.write(f,"文本\n")=="generated"
    assert f.read_bytes()=="文本\n".encode()
    assert report.write(f,"文本\n")=="identical"
    with pytest.raises(FileExistsError):
        report.write(f,"改写\n")
    assert f.read_bytes()=="文本\n".encode()
