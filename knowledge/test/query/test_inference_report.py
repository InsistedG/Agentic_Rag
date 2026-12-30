"""SPEC-153 · 当次实测、真实模型未执行位置和本机回环隔离。"""
import json
import shutil

import pytest

from knowledge.evaluation.inference_run import ROOT

pytestmark = pytest.mark.usefixtures("isolated")
from knowledge.evaluation import inference_report as report


def test_first_denial_and_retrieval():
    """TEST-525 / SC-525 · 已知 402 和取证命中不能算成完成真实业务。"""
    data = report.snapshot()
    assert data.get("phase")==13 and data["decision"]["release"] is False
    assert data["health"][0]["checks"][0]["events"][0]["status"]==402
    assert data["ledger"]["unknown"]>=1 and data["ledger"]["total_usd"] is None
    assert data["retrieval"]["targets"]==18 and data["retrieval"]["focused"]==18
    assert len(data["cases"])==20 and data["loopback"]["requests"]==8
    assert data["decision"]["missing"] + data["decision"]["positions"] == 120
    if not data["decision"]["positions"]:
        assert data["decision"]["quality"] is None and not data["business"]
    assert len(data["pairs"]) == 12 and not data["decision"]["recommend"]


@pytest.mark.parametrize("key", ["health/001.json","loopback.json","retrieval/manifest.json",
                                  "retrieval/rows.jsonl","protocol.json"])
def test_frozen_inputs(tmp_path, key):
    """TEST-525 / SC-525 · 免费层、故障层和清单均有指纹，页面不能按手改的结果生成。"""
    shutil.copytree(ROOT,tmp_path/"result")
    file = tmp_path/"result"/key
    file.write_bytes(file.read_bytes()+b" ")
    with pytest.raises(ValueError):
        report.snapshot(tmp_path/"result")


def test_html_delivery():
    """TEST-525 / SC-525 · 单文件无需联网，无原文响应、模型指令或脚本注入。"""
    from knowledge.evaluation import constraint_report as prior
    data = report.snapshot()
    data["cases"][0]["reference"] = "</script><img src=x onerror=alert(1)>"
    html = getattr(report,"render",prior.render)(data)
    assert "条件对照" in html and "服务诊断" in html and "取证" in html
    assert "connect-src 'none'" in html and "sha256-" in html
    assert "</script><img" not in html and "fetch(" not in html and "http://127.0.0.1:18781/front/chat.html" in html
    assert "Authorization" not in html and "DEEPSEEK_API_KEY" not in html
    assert json.loads(html.partition('id="snapshot">')[2].partition("</script>")[0])==data


def _put(root,name,data,monkeypatch,register=True):
    from hashlib import sha256
    path=root/name
    path.parent.mkdir(parents=True,exist_ok=True)
    raw=(data if isinstance(data,str) else json.dumps(data)).encode()
    path.write_bytes(raw)
    digest=sha256(raw).hexdigest()
    if register:
        monkeypatch.setitem(report.PINNED,name,digest)
    return digest


@pytest.mark.parametrize("kind",["unregistered","one","replayed","wrong","honest"])
def test_strict_preflight_history(monkeypatch,tmp_path,kind):
    """TEST-525 / SC-525 · 未独立固定、短请求冒充整组、回放和答错不能显示通过。"""
    from knowledge.test.query.test_inference_run import _group
    g=_group()
    if kind=="one":
        g["checks"]=g["checks"][:1]
    if kind=="replayed":
        g["checks"][1]["events"]=g["checks"][0]["events"]
    if kind=="wrong":
        g["checks"][1]["correct"]=False
    (tmp_path/"health").mkdir()
    shutil.copy2(ROOT/"health"/"001.json",tmp_path/"health"/"001.json")
    _put(tmp_path,"health/002.json",g,monkeypatch,kind!="unregistered")
    if kind=="honest":
        assert report._health(tmp_path)[1:]==[g]
    else:
        with pytest.raises(ValueError):
            report._health(tmp_path)


@pytest.mark.parametrize("kind",["unregistered","duplicate","offset","count","over","ledger","order",
                                  "future","early","local","reversed","outside","honest"])
def test_manifest_and_preflight_bindings(monkeypatch,tmp_path,kind):
    """TEST-525 / SC-525 · 局部故障保留分母，不接受重写清单、重复放行和错序计量。"""
    from knowledge.test.query.test_inference_run import _group
    from knowledge.evaluation.live_benchmark import billing
    from knowledge.test.query.test_live_transport import BILL
    from datetime import datetime,timezone

    checks=[_group()]
    start=datetime.now(timezone.utc).isoformat()
    jobs=list(report.scoring.counterfactuals())
    rows=[dict(id=j["id"],method=j["method"],start=start,end=start,
               ok=True,observed=j["expected"],failed=False,events=[checks[0]["checks"][0]["events"][0]],
               **billing([BILL])) for j in jobs[:2]]
    for r in rows:
        r["events"]=[{**r["events"][0],"start":start}]
    if kind=="order":
        rows.reverse()
    if kind=="over":
        rows[1]["events"]*=2
        rows[1].update(billing([BILL]*2))
    if kind=="ledger":
        rows[1]["input"]+=1
    if kind=="future":
        rows[1]["events"][0]["start"]="2099-01-01T01:00:00+00:00"
    if kind=="early":
        rows[0]["events"][0]["start"]="2001-01-01T01:00:00+00:00"
    if kind=="local":
        rows[1]["start"]="2026-12-01T11:22:48"
    if kind=="reversed":
        rows[1]["end"]="2001-01-01T01:00:00+00:00"
    digest=_put(tmp_path,"pairs/rows.jsonl","".join(json.dumps(r)+"\n" for r in rows),monkeypatch,False)
    entries=[dict(name="001.json",before=0)]
    if kind in ("duplicate","offset"):
        entries.append(dict(name="001.json",before=1 if kind=="duplicate" else 0))
    meta=dict(identity={},model="deepseek-flash",stage="pairs",preflight=entries,
              start=start,end=start,limit=48,expected=48,stop="recovery_failed",complete=False,
              positions=2.0 if kind=="count" else len(rows),sent=sum(r["calls"] for r in rows),sha256=digest)
    if kind=="outside":
        meta["start"]="2099-01-01T01:00:00+00:00"
    _put(tmp_path,"pairs/manifest.json",meta,monkeypatch,kind!="unregistered")
    if kind=="honest":
        assert report._batch(tmp_path,"pairs",checks,{},None)[0]==rows
    else:
        with pytest.raises(ValueError):
            report._batch(tmp_path,"pairs",checks,{},None)


def test_manual_anchors_are_not_model_claims():
    """TEST-525 / SC-525 · 逐商品显示预先登记的目标片语，复核时不把它当作模型输出。"""
    data=report.snapshot()
    for c,raw in zip(data["cases"],report.cases.load_cases(),strict=True):
        assert c.get("phrases")==raw["phrases"]
        assert len(c["phrases"])==len(c["gold"])
    html=report.render(data)
    assert "预标片语" in html and "阶段记录" in html and "技术异常" in html


def test_stopped_snapshot_keeps_calls_and_unassessed_evidence(tmp_path,monkeypatch):
    """TEST-525 / SC-525 · 末尾复读出错时，原始计量仍可复核，页面不能显示为通过。"""
    from knowledge.test.query.test_inference_run import _group
    from knowledge.evaluation.live_benchmark import billing
    from datetime import datetime,timezone
    root=tmp_path/"result"
    for name in ("health/001.json","retrieval/manifest.json","retrieval/rows.jsonl",
                 "loopback.json","protocol.json"):
        (root/name).parent.mkdir(exist_ok=True,parents=True)
        shutil.copy2(ROOT/name,root/name)
    checks=_group()
    _put(root,"health/002.json",checks,monkeypatch)
    start=datetime.now(timezone.utc).isoformat()
    event=dict(checks["checks"][0]["events"][0],start=start,usage=None,outcome="no_usage")
    row=dict(id="R01",method="agent",repeat=1,start=start,end=start,ok=True,failed=False,
             action="restriction",events=[event],proof=[],trace=[],gold_hits=0,**billing([None]))
    digest=_put(root,"facts/rows.jsonl",json.dumps(row)+"\n",monkeypatch,False)
    meta=dict(identity=report.probe.identity(),model="deepseek-flash",stage="facts",
              preflight=[dict(name="002.json",before=0)],start=start,end=start,limit=1440,
              expected=120,stop="corpus_unverified",complete=False,positions=1,sent=1,sha256=digest)
    _put(root,"facts/manifest.json",meta,monkeypatch)
    data=report.snapshot(root)
    assert data["decision"]["quality"] is None and data["decision"]["missing"]==119
    assert data["stopped"]=={"facts":"corpus_unverified"}
    assert data["ledger"]["calls"]==5 and data["ledger"]["unknown"]==2
    assert data["business"][0].get("result")=="technical"
    assert data["stages"]["facts"]["unknown"]==1 and data["stages"]["facts"]["calls"]==1
    assert data["stages"]["dev"]["calls"]==0


def test_actual_diagnostic_projection(tmp_path):
    """TEST-525 / SC-525 · 先前已揭晓的开发题、预检错误与校准异常独立展示。"""
    names=["loopback.json","protocol.json","retrieval","dev","pairs","controls"]
    names += [f"health/{n:03}.json" for n in range(1,8)]
    for name in names:
        dest=tmp_path/name
        dest.parent.mkdir(parents=True,exist_ok=True)
        if (ROOT/name).is_dir():
            shutil.copytree(ROOT/name,dest)
        else:
            shutil.copy2(ROOT/name,dest)
    data=report.snapshot(tmp_path)
    assert len(data.get("development",[]))==20
    assert not data["business"] and data["decision"]["positions"]==0
    candidates={r["id"]:r for r in data["development"] if r["method"]=="scoped"}
    assert candidates["Q07"]["result"]=="miss" and candidates["D07"]["result"]=="pass"
    assert candidates["Q07"]["proof"][0]["polarity"]=="supports"
    assert candidates["D07"]["proof"][0]["polarity"]=="refutes"
    assert candidates["Q07"]["question"]!=candidates["D07"]["question"]
    assert data["decision"]["calibrated"] is False
    assert len(data.get("calibration",[]))==12
    assert [x["id"] for x in data["calibration"] if x["result"]=="technical"]==["C06+"]
    assert sum(x["result"]=="pass" for x in data["calibration"])==11
    assert data["decision"]["pairs"]["regressions"]==[2,7]
    assert data["stages"]["controls"]["unknown"]==1
    html=report.render(data)
    for term in ("已揭晓题诊断","裁判校准明细","逐商品证据轨迹","未派位置","真实条件对照"):
        assert term in html
    assert "messages" not in json.dumps(data["development"])


def test_complete_real_snapshot_and_drilldown():
    """TEST-525 / SC-525 · 当次实测齐全仍显示限制漏判、逐题反例、校准和未采用。"""
    data=report.snapshot()
    assert data["progress"]==dict(dev=20,pairs=48,controls=12,facts=120,judge=48)
    decision=data["decision"]
    assert decision["comparable"] and not decision["calibrated"]
    assert not decision["release"] and not decision["recommend"]
    assert set(decision["blockers"])=={"regression","restrictions","controls","calibration","same_catalog"}
    assert [decision["quality"][key]["correct"] for key in ("agent","semantic","scoped")]==[26,34,36]
    assert [r["id"] for r in decision["changes"] if not r["improved"]]==["R03","R03"]
    assert data["ledger"]["calls"]==557 and data["ledger"]["unknown"]==5
    assert data["stages"]["facts"]["known"]==data["stages"]["facts"]["calls"]==365
    assert len([r for r in data["business"] if r["result"]=="technical"])==0
    assert [(r["id"],r["repeat"])for r in data["business"] if r["method"]=="scoped"
            and r["result"]=="miss"]==[("R02",1),("R03",1),("R02",2),("R03",2)]
    html=report.render(data)
    assert "严格通过" in html and "终态 P50" in html and "查看决策评测" in html
    assert "data-example" in html and "候选未通过的问题" in html
