"""TEST-514 / SC-514 · 报告必须从不可变输入复算，不让页面成为新的数据出口。"""
from base64 import b64encode
from hashlib import sha256
import json
import re
from shutil import copytree

import pytest

from knowledge.evaluation import constraint_benchmark as b
from knowledge.evaluation import constraint_judge as scoring
from knowledge.evaluation import constraint_metrics as metrics
from knowledge.test.query.test_constraint_metrics import batch as paired_batch

pytestmark = pytest.mark.usefixtures("isolated")


def report():
    from knowledge.evaluation import constraint_report
    return constraint_report


def load(name):
    return json.loads((scoring.ROOT/name).read_bytes())


def lines(stage):
    return [json.loads(line) for line in (scoring.ROOT/stage/"rows.jsonl").read_bytes().splitlines()]


def test_faults_cannot_be_promoted():
    """TEST-514 / SC-514 · 故障时原始分母不变，无开销、无性能、无语义比较结论。"""
    data=report().snapshot()
    assert data["recommend"] is False and data["release"] is False
    failed=data["batches"]["holdout"]
    assert failed["expected"]==120 and len(failed["rows"])==120 and len(failed["cases"])==20
    assert failed["summary"]==load("judge/summary.json")
    assert failed["compare"] is False
    assert failed["expenses"]==dict(calls=108,unknown=108,known_usd=0,period_usd=0)
    assert sum(r["failed"] for r in failed["rows"])==108
    assert len(failed["votes"])==48 and all(v["verdict"] is None for v in failed["votes"])
    assert all(r["calls"]==0 and r["action"]=="clarify" for r in failed["rows"] if not r["failed"])
    assert failed["cases"][0]["directions"]==["supports","refutes"]
    assert "incomplete_or_error" in failed["summary"]["blockers"]
    assert "judge_incomplete" in failed["summary"]["blockers"]


def test_known_diagnostics():
    """TEST-514 / SC-514 · 旧题单列，真实费用只记录有账单的部分。"""
    data=report().snapshot()
    dev=data["batches"]["dev"]
    assert dev["compare"] is False and dev["expected"]==30 and len(dev["cases"])==10
    assert dev["expenses"]==dict(calls=98,unknown=1,known_usd=.007389717,period_usd=.014779434)
    assert [dev["summary"]["methods"][m]["correct"] for m in b.METHODS]==[5,6,9]
    assert len(dev["rows"])==30 and sum(len(r["proof"]) for r in dev["rows"])==35
    assert data["calibration"]["correct"]==18 and len(data["calibration"]["rows"])==18
    assert data["control_cost"]==dict(calls=18,unknown=0,known_usd=.001346148,period_usd=.002692296)
    n12=[r for r in dev["rows"] if r["id"]=="N12" and r["method"]=="semantic"]
    assert n12[0]["ok"] and n12[0]["proof"][0]["polarity"]=="refutes"
    assert all(type(p["cid"]) is str and p["start"]<p["end"] and type(p["slot"]) is int
               for r in dev["rows"] for p in r["proof"])
    assert [(r["id"],r["method"],r["repeat"]) for r in dev["rows"]]==[
        (c["id"],m,n) for c,m,n in b.schedule(b.development(),1)]


@pytest.mark.parametrize("stamp,multiplier",[
    ("2026-12-29T00:59:59+00:00",1),("2026-12-29T01:00:00+00:00",2),
    ("2026-12-29T04:00:00+00:00",1),("2026-12-29T06:00:00+00:00",2),
    ("2026-12-29T18:00:00+08:00",1),("2026-12-26T06:00:00+00:00",1),
])
def test_period_cost(stamp,multiplier):
    """TEST-514 / SC-514 · 峰时采用 UTC 时段，周末、跨时区、零调用均明确。"""
    row=lines("dev")[0]
    row.update(start=stamp)
    actual=report().expenses([row])
    assert actual["period_usd"]==multiplier*row["usd"]
    assert actual["unknown"]==0 and actual["calls"]==row["calls"]


@pytest.mark.parametrize("source",["dev/rows.jsonl","dev/manifest.json","holdout/rows.jsonl",
                                  "holdout/manifest.json","judge/summary.json","judge/semantic.json",
                                  "calibration/controls.json"])
def test_input_binding(monkeypatch,tmp_path,source):
    """TEST-514 / SC-514 · 修改批次、清单、裁判、控制样例或保留汇总都停止。"""
    copytree(scoring.ROOT,tmp_path/"records")
    monkeypatch.setattr(scoring,"ROOT",tmp_path/"records")
    f=scoring.ROOT/source
    if f.name=="rows.jsonl":
        f.write_bytes(f.read_bytes().replace(b'"repeat": 1',b'"repeat": 2',1))
    else:
        item=load(source)
        for key in ["stage","recommend","batch","calibrated"]:
            if key in item:
                item[key]="other"
                break
        f.write_text(json.dumps(item))
    with pytest.raises(ValueError):
        report().snapshot()


def test_incomplete_replica_is_never_pooled():
    """TEST-514 / SC-514 · 提前停派，空位保留。复验不改变首批决定，独立展示三版两轮。"""
    rows=lines("holdout")[:2]
    batch=report().batch(rows,b.load_cases(),load("calibration/controls.json"),None,stage="replica")
    assert batch["compare"] is False and batch["expected"]==120 and len(batch["rows"])==2
    assert sum(v["missing"] for v in batch["summary"]["methods"].values())==118
    assert "pair_mismatch" in batch["summary"]["blockers"]
    assert batch["expenses"]["unknown"]==2
    assert batch["votes"]==[]


def test_safe_projection():
    """TEST-514 / SC-514 · 仅投影可复核的位置，不携带异常、原句、模型输入或金标正文。"""
    rows=lines("dev")
    probe=rows[0]
    secret="PRIVATE_INPUT_991"
    probe.update(raw=secret,failure=secret)
    probe["proof"][0]["text"]=secret
    probe["trace"][0]["message"]=secret
    data=report().batch(rows,b.development(),load("calibration/controls.json"),None,stage="dev")
    assert secret not in json.dumps(data)
    for case in data["cases"]:
        assert set(case)=={"id","question","items","expected","directions"}
    assert all(set(p)=={"slot","start","end","cid","target","polarity","digest"}
               for r in data["rows"] for p in r["proof"])
    assert len(data["rows"])==len(rows)


def test_isolated_page():
    """TEST-514 / SC-514 · 绑定脚本、禁外联、无任意 HTML 注入、脱网可直接查看。"""
    data=report().snapshot()
    data["batches"]["dev"]["cases"][0]["question"]="</script><script>PRIVATE()</script>&中文"
    page=report().render(data)
    assert page.startswith("<!doctype html>") and 'lang="zh-CN"' in page
    assert "default-src 'none'" in page and "connect-src 'none'" in page
    assert not re.search(r"\b(?:src|href|on\w+)\s*=", page)
    assert not any(bad in page for bad in (".innerHTML","eval(","fetch(","localStorage","document.write",
                                           "<script>PRIVATE()","XMLHttpRequest"))
    body=page.split('<script type="application/json" id="snapshot">')[1].split('</script>')[0]
    assert json.loads(body)==data and "<" not in body and "&" not in body
    scripts=re.findall(r"<script>(.*?)</script>",page,re.S)
    assert len(scripts)==1 and len(page.split("</script>"))==3
    token=b64encode(sha256(scripts[0].encode()).digest()).decode()
    assert "script-src 'sha256-"+token+"'" in page
    for label in ("首批","复验","旧题","保留默认","反证","调用","原片","未收到","第二轮","限制"):
        assert label in page


def test_billed_by_method():
    """TEST-514 / SC-514 · 逐组时段价独立核算，不完整时保留未知。"""
    data=report().snapshot()["batches"]
    assert data["holdout"]["periods"]==dict.fromkeys(b.METHODS)
    assert data["dev"]["periods"]==dict(agent=.004859766,candidate=None,semantic=.005499678)


def test_separate_contrasts():
    """TEST-514 / SC-514 · 旧题改善按对照单列。技术失败不视为另一策略的改善或退步。"""
    data=report().snapshot()["batches"]
    pairs=data["dev"]["pairs"]
    assert pairs["agent"]==dict(gained=["H04","H11","N04","N06"],lost=[],comparable=10)
    assert pairs["candidate"]==dict(gained=["N04","N06","N12"],lost=[],comparable=9)
    assert data["holdout"]["pairs"]=={
        m:dict(gained=[],lost=[],comparable=0) for m in b.METHODS[:2]}
    assert not data["dev"]["delta"] and not data["holdout"]["delta"]


def test_two_round_deltas(paired_batch):
    """TEST-514 / SC-514 · 正向替身验证两轮不去重，模型次数和费用保留对照分母。"""
    rows,controls,judge=paired_batch
    for r in rows:
        r.update(start="2026-12-29T10:02:00+00:00")
    judge.update(batch=metrics.batch_hash(rows),start="2026-12-29T10:20:00+00:00")
    result=report().batch(rows,b.load_cases(),controls,judge,stage="replica")
    assert result["compare"] and result["expected"]==120 and result["summary"]["recommend"]
    assert result["pairs"]["agent"]==dict(gained=["Q01#1"],lost=[],comparable=40)
    assert result["pairs"]["candidate"]==dict(gained=[],lost=[],comparable=40)
    assert result["delta"]["agent"]==dict(calls=-20.0,input=-20.0,usd=-20.0,p95=0.0)
    assert result["delta"]["candidate"]==dict(calls=0.0,input=0.0,usd=0.0,p95=0.0)
    assert result["periods"]["semantic"]==result["summary"]["methods"]["semantic"]["usd"]
    assert len(result["votes"])==48
    assert all(s in report().render(dict(batches={"replica":result})) for s in
               ("相对现有 Agent","相对 Phase 11","同价费用","同题配对"))


def test_sealed_recheck():
    """TEST-514 / SC-514 · 复验止于 Q09，无第二轮无裁判。保留原 120 个位置和已知部分费用。"""
    from knowledge.test import live_phase12_judge as runner
    rows=lines("replica")
    data=report().snapshot()
    actual=data["batches"]["replica"]
    assert actual["digest"]==metrics.batch_hash(rows)==runner.REPLICA
    assert not actual["compare"] and not data["recommend"] and not data["release"]
    assert actual["summary"]==metrics.evaluate(rows,runner.controls(),None)==load("replica/summary.json")
    assert not actual["votes"] and not actual["judge_cost"] and not (scoring.ROOT/"replica_judge").exists()
    assert len(actual["rows"])==26 and sum(len(r["proof"]) for r in actual["rows"])==33
    assert actual["expected"]==120 and actual["missing"]==94 and actual["stop"]=="missing_receipts"
    assert actual["expenses"]==dict(calls=82,unknown=6,known_usd=.011633196,period_usd=.023266392)
    assert actual["pairs"]["agent"]==actual["pairs"]["candidate"]==dict(
        gained=["Q02#1","Q03#1"],lost=[],comparable=7)
    assert not actual["delta"] and not actual["summary"]["recommend"]
    assert all(v["repeats"]["2"]["missing"]==20 for v in actual["summary"]["methods"].values())
    assert [r["action"] for r in actual["rows"] if r["method"]=="semantic" and r["id"]=="Q07"]==["facts"]
    assert sum(r["calls"] for r in rows)+sum(r["calls"] for r in lines("holdout"))==190
    with pytest.raises(ValueError):
        runner.frozen(scoring.ROOT/"replica",replica=True)
    assert data["health"]==dict(calls=3,unknown=1,known_usd=.0000174,period_usd=.0000348)
    assert data["earlier_unbilled"]==2
    assert data["batches"]["holdout"]["digest"]!=actual["digest"]
    page=report().render(data)
    for term in ("连续两次","未执行","不可比较","用量不完整","未运行","剩余","预检"):
        assert term in page


@pytest.mark.parametrize("source,key",[
    ("replica/manifest.json","complete"),("replica/manifest.json","stage"),
    ("replica/manifest.json","limit"),("replica/manifest.json","previous_calls"),
    ("replica/manifest.json","ownership"),("replica/manifest.json","stop"),
    ("replica/manifest.json","model"),("replica/manifest.json","corpus"),
    ("replica/manifest.json","expected"),("replica/manifest.json","cases"),
    ("replica/manifest.json","positions"),("replica/manifest.json","sha256"),
    ("replica/manifest.json","start"),("replica/rows.jsonl","rows"),
    ("replica/summary.json","recommend"),("health/001.json","ready"),("health/002.json","checks"),
])
def test_partial_receipts_frozen(monkeypatch,tmp_path,source,key):
    """TEST-515 / SC-515 · 不可在归档时更换首发批次、预检、复验原表或中止标志。"""
    copytree(scoring.ROOT,tmp_path/"records")
    monkeypatch.setattr(scoring,"ROOT",tmp_path/"records")
    path=scoring.ROOT/source
    if key=="rows":
        path.write_bytes(path.read_bytes().replace(b'"repeat": 1',b'"repeat": 2',1))
    else:
        item=load(source)
        item[key]=True if key=="complete" else "other"
        path.write_text(json.dumps(item),"utf8")
    with pytest.raises(ValueError):
        report().snapshot()


def test_report_file():
    """TEST-514 / SC-514 · 交付的 HTML 与冻结文件逐字一致，浏览器不依赖网络或磁盘附件。"""
    page=(scoring.ROOT/"index.html").read_text("utf8")
    assert page==report().render(report().snapshot())


def test_display_has_no_fake_zero():
    """TEST-514 / SC-514 · 已记录和计划并列。未跑的整轮没有分数，仍可查原分母。"""
    data=report().snapshot()
    replica=data["batches"]["replica"]
    for method,count,charged,correct in zip(b.METHODS,(9,8,9),(31,25,26),(4,4,6),strict=True):
        display=replica["display"][method]
        assert display["0"]==dict(recorded=f"{count}/40",score=f"{correct}/40",calls=charged)
        assert display["1"]==dict(recorded=f"{count}/20",score=f"{correct}/20",calls=charged)
        assert display["2"]==dict(recorded="0/20",score="未执行",calls=0)
        assert data["batches"]["holdout"]["display"][method]["0"]["score"]=="仅澄清 4/40"
        assert data["batches"]["dev"]["display"][method]["0"]["recorded"]=="10/10"
    page=report().render(data)
    assert '已记录 / 计划' in page and "missing:'未执行'" in page
    assert '已记录的模型调用' in page
