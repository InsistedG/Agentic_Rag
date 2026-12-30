"""SPEC-153 · 按合成问题只运行真实取证图，不向模型发送资料。"""
import json

import pytest

from knowledge.test.query.test_live_agent import A, B, setup
from knowledge.api import live_manual
from knowledge.test.live_phase13_retrieval import inspect_case

pytestmark = pytest.mark.usefixtures("isolated")


def test_no_model_setup(tmp_path, monkeypatch):
    """TEST-526 / SC-526 · 只读取证的服务装配先于真实中间件禁止加载模型。"""
    import dotenv
    seen = []
    monkeypatch.setattr(dotenv, "dotenv_values", lambda *a, **k:dict(
        BGE_M3_PATH=str(tmp_path), BGE_RERANKER_LARGE=str(tmp_path)))
    for k in ("BGE_M3_PATH","BGE_RERANKER_LARGE"):
        monkeypatch.setenv(k, str(tmp_path))
    monkeypatch.setattr(live_manual, "deepseek", lambda:seen.append("model"))
    def stop(cfg):
        raise RuntimeError("ready_for_vm")
    monkeypatch.setattr(live_manual, "_check_services", stop)
    with pytest.raises(RuntimeError, match="ready_for_vm"):
        live_manual.connect(tmp_path, retrieval_only=True)
    assert not seen


def sample(monkeypatch):
    service, client, lab = setup(monkeypatch)
    text = {A:"HDMI 可以直接连接。",B:"HDMI 只允许输入。"}
    lab.catalog = lambda n, _: [text[n]]
    ids = [str(lab.entry(n, t)["chunk_id"]) for n,t in text.items()]
    example = dict(id="R01", items=[A,B],question="两款 HDMI 各有什么使用要求？",gold=ids,
                   phrases=["可以直接连接","只允许输入"])
    return service, client, lab, example


def test_probe(monkeypatch):
    """TEST-526 / SC-526 · 只用商品和原问题，同一批重排同时核对两个窗口。"""
    service, client, lab, case = sample(monkeypatch)
    result = inspect_case(service,case)
    assert not client.sent and lab.calls["embedding"] == 2
    assert result["id"] == "R01" and result["state"] == "measured"
    assert len(result["slots"]) == 2
    for i,record in enumerate(result["slots"]):
        assert record["slot"] == i+1 and record["target"] == case["gold"][i]
        assert record["fused"] == record["ranked"] == 1
        assert record["owned"] and record["base"] and record["focused"]
    assert all(t not in json.dumps(result, ensure_ascii=False) for t in [*case["phrases"],*case["items"]])


def test_wrong_owner_and_missing(monkeypatch):
    """TEST-526 / SC-526 · 命中片号也不能越过归属和片语检查。"""
    service, client, _, case = sample(monkeypatch)
    service.confirm = lambda keys:{(B,case["gold"][1])}
    case["phrases"][1] = "未出现的限制"
    a,b = inspect_case(service,case)["slots"]
    assert a["ranked"] and not a["owned"] and b["owned"]
    assert not any(d["base"] or d["focused"] for d in (a,b)) and not client.sent


def test_unavailable(monkeypatch):
    """TEST-526 / SC-526 · 工具异常独立于空结果和缺证。"""
    service, client, lab, case = sample(monkeypatch)
    def down(*_):
        raise RuntimeError("test")
    lab.catalog = down
    with pytest.raises(RuntimeError,match="retrieval_failed"):
        inspect_case(service,case)
    assert not client.sent


def test_clarify(monkeypatch):
    """TEST-526 / SC-526 · 本地澄清不触发检索。"""
    service, client, lab, case = sample(monkeypatch)
    case.update(items=[A],question="比较两款的接口",gold=[],phrases=[])
    assert inspect_case(service,case)["state"] == "clarify"
    assert not lab.calls["embedding"] and not client.sent


def test_unavailable_is_persistable(monkeypatch):
    """TEST-526 / SC-526 · 单题故障保留原始位置，不落异常、内容或成功标记。"""
    from knowledge.test import live_phase13_retrieval as probe
    service, client, _, case = sample(monkeypatch)
    def outage(keys):
        raise RuntimeError("private")
    service.confirm = outage
    try:
        row = getattr(probe, "measure", inspect_case)(service,case)
    except RuntimeError:
        row = {}
    assert row.get("state") == "failed" and row["slots"] == [] and row["id"] == "R01"
    assert "private" not in str(row) and not client.sent
