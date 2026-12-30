"""TEST-552 / SC-552 · 合成原句、同票复算和改票模拟须彼此独立。"""
from base64 import b64encode
from hashlib import sha256
import json
import re

import pytest

from knowledge.evaluation import field_replay as replay
from knowledge.evaluation import field_report as report


def test_scope_and_controls():
    html=report.render({})
    for text in ("证据能回答问题吗","历史实测","离线回放","改票模拟","未解决","原文","恢复记录","外验条件","默认问答"):
        assert text in html
    for name in ("metric","rowList","issue","group","record","sim","focusLine","prior","vote","reset","gates"):
        assert html.count('id="'+name+'"')==1
    assert "aria-live" in html and "focus-visible" in html and "viewport" in html


@pytest.mark.parametrize("value",[
    '</script><script>throw 1</script>',"<img src=x onerror=alert(1)>","<!--","</style>",
    "a\u2028b\u2029c","<svg/onload=f()>","a&b","%%SCRIPT%%","%%DATA%%","%%TOKEN%%","%%STYLE%%"
])
def test_json_inside_document(value):
    html=report.render(dict(text=value))
    packet=re.search('<script id="data" type="application/json">(.*?)</script>',html,re.S).group(1)
    assert json.loads(packet)==dict(text=value)
    assert not any(c in packet for c in "<>&\u2028\u2029")
    assert html.count("<script")==html.count("</script>")==2


def test_no_dynamic_code_or_network():
    html=report.render({})
    for directive in ("default-src","connect-src","base-uri","form-action"):
        assert directive+" 'none'" in html
    for tag in ("script","style"):
        script,=re.findall(f"<{tag}>(.*?)</{tag}>",html,re.S)
        digest=b64encode(sha256(script.encode()).digest()).decode()
        assert f"{tag}-src 'sha256-{digest}'" in html
    assert not re.search(r"(https?:|\.innerHTML|\.outerHTML|insertAdjacentHTML|document\.write|fetch\(|eval\(|"
                         r"XMLHttpRequest|WebSocket|sendBeacon|localStorage|sessionStorage|<iframe|unsafe-inline)",html)
    before=html.split("<body>")[1].split("<script")[0]
    ids=re.findall(r'\bid="([^"]+)"',before)
    assert len(ids)==len(set(ids))
    assert all(label in ids for label in re.findall(r'\bfor="([^"]+)"',before))


def test_historical_snapshot_not_mixed_with_simulation(isolated):
    record=replay.load()
    data=report.snapshot()
    assert data["record"]==record
    assert data["checksum"]==replay.pins.OUTPUT
    assert data["cases"]==replay.cases.controls() and len(data["cases"])==24
    assert len(data["simulations"])==48
    assert not any(x in json.dumps(data) for x in ("events","usage","messages","endpoint","content_type"))
    assert report.render(data)==report.render(report.snapshot())


@pytest.mark.parametrize("what",["data","checksum","missing","different_file"])
def test_report_checks_sealed_result(monkeypatch,tmp_path,what):
    f=tmp_path/"d.json"
    d=replay.load()
    if what=="data":
        d["after"]["pairs"]=24
        monkeypatch.setattr(replay,"load",lambda:d)
    if what=="checksum":
        monkeypatch.setattr(replay.pins,"OUTPUT",None)
    if what in ("missing","different_file"):
        if what=="different_file":
            f.write_bytes(b"{}")
        monkeypatch.setattr(replay,"RESULT",f)
    with pytest.raises((FileNotFoundError,ValueError)):
        report.snapshot()
    assert f.exists() is (what=="different_file")


def test_each_sandbox_result_comes_from_both_reviewers(isolated):
    data=report.snapshot()
    for pos,row in enumerate(data["record"]["rows"]):
        item=data["cases"][pos//2]
        q=item["tests"][pos%2]["question"]
        lines=item["lines"]
        models=[a["model"] for a in row["audit"]]
        matrix=data["simulations"][row["id"]]
        assert len(matrix)==len(lines)
        for idx,line in enumerate(matrix):
            assert set(line)=={"supports","refutes"}
            for direction,labels in line.items():
                assert set(labels)=={"allow","block","fact","outside","unclear"}
                for label,pair in labels.items():
                    votes=models.copy()
                    votes[idx]=label
                    old=replay.review(q,lines,votes,mode="clause",prior=direction)
                    new=replay.review(q,lines,votes,prior=direction)
                    assert old["request"]==new["request"]==row["request"]
                    assert pair==[old["observed"],new["observed"],new["audit"][idx]["check"]]
                    if direction=="refutes":
                        assert "supports" not in pair[:2]
                    elif votes==models:
                        assert pair[:2]==[row["before"],row["after"]]


def test_write_exclusive_and_repeatable(tmp_path):
    f=tmp_path/"index.html"
    assert report.write(f,"正文\n")=="generated"
    assert report.write(f,"正文\n")=="identical"
    with pytest.raises(FileExistsError):
        report.write(f,"changed")
    assert f.read_bytes()=="正文\n".encode()
