"""TEST-332 / SC-332 只在模型与联合依赖边界替换，保留实际消息和规划校验。"""
from contextlib import contextmanager
import json
import sys
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from knowledge.processor.query_process.agent import model
from knowledge.test.query import qwen_probe as probe
from knowledge.test.query.bge_cases import cases


_HINT = "本机本轮只允许 embedding。"
_CASES = list(cases())
_PRIVATE = "MODEL_PRIVATE"


@contextmanager
def scoped_prompt():
    original = model.structured_messages

    def scoped(task, data, schema):
        return original(task + _HINT, data, schema)

    with patch.object(model, "structured_messages", scoped):
        yield


class Planner:
    def __init__(self):
        self.calls, self.records, self.faults = [], [], {}

    def invoke(self, messages):
        data = json.loads(messages[1].content)
        case, = (key for key, item in cases().items() if item.question == data["question"])
        scoped = _HINT in messages[0].content
        self.calls.append((scoped, case))
        fault = self.faults.get((scoped, case))
        if fault == "raise":
            raise RuntimeError(_PRIVATE)
        record = dict(case=case, scoped=scoped, input_tokens=530, output_tokens=97, seconds=.2)
        if fault in ("scoped", "case", "input_tokens", "output_tokens", "seconds", "extra"):
            record[fault] = {"scoped": 1, "case": _PRIVATE, "input_tokens": True, "output_tokens": 0,
                             "seconds": float("nan"), "extra": _PRIVATE}[fault]
        if fault != "absent":
            self.records.append(record)
        if fault == "twice":
            self.records.append(record)
        steps = [dict(key=f"{_PRIVATE}{i}", goal=g["key"], tool="embedding") for i, g in enumerate(data["goals"])]
        steps[0]["after"] = [steps[-1]["key"]]
        if fault == "cycle":
            steps[-1]["after"] = [steps[0]["key"]]
        elif fault == "missing":
            steps.pop(1)
        elif fault == "duplicate_action":
            steps.append(dict(steps[0], key="another"))
        elif fault == "unknown_dependency":
            steps[0]["after"] = [_PRIVATE]
        elif fault in ("kg", "hyde", "web"):
            steps[-1]["tool"] = fault
        body = json.dumps(dict(version=1, steps=steps))
        if fault == "duplicate_key":
            body = body.replace('"version": 1', '"version": 2, "version": 1')
        elif fault == "oversize":
            body += " " * 2048
        return SimpleNamespace(content=body, response_metadata={"finish_reason": "length" if fault == "cut" else "stop"})


@pytest.fixture
def planner(isolated, monkeypatch):
    fake = Planner()
    module = SimpleNamespace(QwenPlanner=SimpleNamespace(load=lambda path: fake), scoped_prompt=scoped_prompt)
    monkeypatch.setitem(sys.modules, "knowledge.test.query.qwen_planner", module)
    return fake


def test_first_attempts_accounted_in_order(planner):
    original = model.structured_messages
    planner.faults.update(zip(((False, name) for name in _CASES),
                              ("raise", "missing", "cycle", "hyde", "duplicate_key")))
    report = probe.evaluate(planner)
    assert planner.calls == [(mode, name) for mode in (False, True) for name in _CASES]
    assert model.structured_messages is original
    assert report["eligible"] is True and _PRIVATE not in json.dumps(report, allow_nan=False)
    base, scoped = report["baseline"], report["scoped"]
    assert [r["case"] for r in base["rows"]] == [r["case"] for r in scoped["rows"]] == _CASES
    assert base["counts"] == dict(total=5, schema=3, coverage=2, dag=1, authorized=0, accepted=0)
    assert [r["error"] for r in base["rows"]] == [
        "generation_failed", "incomplete_goals", "cycle", "unauthorized_action", "model_invalid"]
    assert scoped["counts"] == dict(total=5, schema=5, coverage=5, dag=5, authorized=5, accepted=5)
    for before, after in zip(base["rows"], scoped["rows"], strict=True):
        assert before["calls"] == after["calls"] == 1
        assert before["reserved"] == (3429 if before["case"] == "compare" else 3698)
        assert after["reserved"] == before["reserved"] + len(_HINT.encode())
        assert after["usage"] == dict(input_tokens=530, output_tokens=97, seconds=.2)
        assert after["steps"][0] == dict(goal=1, tool="embedding", after=[len(after["steps"])])


@pytest.mark.parametrize("fault,error", [
    ("raise", "generation_failed"), ("cut", "model_invalid"), ("oversize", "model_invalid"),
    ("web", "model_invalid"), ("duplicate_key", "model_invalid"), ("missing", "incomplete_goals"),
    ("duplicate_action", "duplicate_action"), ("cycle", "cycle"), ("unknown_dependency", "invalid_dependencies"),
    ("kg", "unauthorized_action"), ("hyde", "unauthorized_action"),
    *((fault, "invalid_record") for fault in ("absent", "twice", "case", "scoped", "input_tokens",
                                              "output_tokens", "seconds", "extra")),
])
def test_no_retry_or_permission_fallback(planner, fault, error):
    planner.faults[True, "D3"] = fault
    report = probe.evaluate(planner)
    assert report["eligible"] is False and report["baseline"]["counts"]["accepted"] == 5
    assert report["scoped"]["counts"]["accepted"] == 4
    assert report["scoped"]["rows"][2]["error"] == error
    assert planner.calls == [(mode, key) for mode in (False, True) for key in _CASES]
    assert _PRIVATE not in json.dumps(report, allow_nan=False)


@pytest.fixture
def runtime(planner, monkeypatch, tmp_path):
    from contextlib import nullcontext
    from importlib import metadata
    from knowledge.test.query import bge_probe, bge_live_runtime, bge_milvus_index, bge_milvus_store
    from knowledge.tools import reranker_utils

    state = SimpleNamespace(planner=planner, calls=[], root=tmp_path)
    module = sys.modules["knowledge.test.query.qwen_planner"]
    versions = {"pymilvus": "2.6.12", "milvus-lite": "3.2.2", "faiss-cpu": "1.10.0"}
    previous = metadata.version
    monkeypatch.setattr(metadata, "version", lambda k: versions[k] if k in versions else previous(k))
    monkeypatch.setattr(bge_probe, "check_models", lambda root: state.calls.append("check"))
    monkeypatch.setattr(bge_probe, "worker", lambda stage, *_: state.calls.append(stage) or {"fake": True})
    monkeypatch.setattr(sys, "addaudithook", lambda hook: state.calls.append("hook"))
    monkeypatch.setattr(module.QwenPlanner, "load", lambda path: state.calls.append("load") or planner)
    monkeypatch.setattr(reranker_utils, "get_reranker_model", lambda: state.calls.append("model"))
    monkeypatch.setattr(bge_live_runtime, "warmup", lambda m: state.calls.append("warmup"))
    monkeypatch.setattr(bge_milvus_store, "open_lite", lambda: nullcontext(object()))
    monkeypatch.setattr(bge_milvus_index, "LiteIndex", lambda d, c: SimpleNamespace(_documents=[]))
    monkeypatch.setattr(bge_milvus_store, "load_corpus", lambda c, d: state.calls.append("store"))
    return state


@pytest.mark.parametrize("fault", [
    None, "missing", "swap", "extra", "baseline", "reused", "copied", "error", "wrong_total", "float_total",
    "ineligible", "evaluation_only",
])
def test_joint_generation_is_new_and_scoped(runtime, monkeypatch, fault):
    from knowledge.test.query import bge_milvus_probe

    def verify(index, ranker, *, planner):
        runtime.calls.append("verify")
        assert planner is runtime.planner and len(planner.calls) == 10
        if fault == "error":
            raise RuntimeError(_PRIVATE)
        if fault == "copied":
            planner.records.extend([dict(r) for r in planner.records[-5:] * 2])
        elif fault != "reused":
            for _ in range(2):
                for intent in cases().values():
                    planner.invoke(model.structured_messages("plan", {"question": intent.question,
                                                                       "goals": [g.model_dump() for g in intent.goals]},
                                                            probe_plan))
            rows = planner.records
            if fault == "missing":
                rows.pop()
            elif fault == "swap":
                rows[-5], rows[-4] = rows[-4], rows[-5]
            elif fault == "extra":
                rows.append(rows[-1])
            elif fault == "baseline":
                rows[-1]["scoped"] = False
        return {mode: dict(searches=19. if fault == "float_total" else 19, hits=95,
                           citations=17 if fault == "wrong_total" else 18)
                for mode in ("sync", "sse")}

    from knowledge.processor.query_process.agent.planning import Plan as probe_plan
    monkeypatch.setattr(bge_milvus_probe, "verify", verify)
    if fault == "ineligible":
        runtime.planner.faults[True, "compare"] = "cut"
    joint = fault != "evaluation_only"
    report = probe._run(runtime.root, runtime.root, str(runtime.root), delivery=joint)
    assert report["baseline"]["counts"]["accepted"] == 5
    assert report["scoped"]["counts"]["accepted"] == (4 if fault == "ineligible" else 5)
    assert report["eligible"] is (fault != "ineligible")
    assert _PRIVATE not in json.dumps(report, allow_nan=False)
    if not joint:
        assert runtime.calls == ["hook", "load"] and "delivery" not in report
        return
    assert runtime.calls[:4] == ["check", "encode-delivery", "hook", "load"]
    if fault == "ineligible":
        assert runtime.calls[4:] == [] and report["delivery"] == {"ok": False, "error": "not_eligible"}
    else:
        assert runtime.calls[4:] == ["model", "warmup", "store", "verify"]
        assert report["delivery"]["ok"] is (fault is None)
        if fault is None:
            assert [r["case"] for r in report["delivery"]["records"]] == _CASES * 2
            assert runtime.planner.calls[10:] == [(True, key) for key in _CASES * 2]


@pytest.mark.parametrize("delivery,ok,expected", [(False, False, 0), (True, True, 0), (True, False, 1)])
def test_command_keeps_report_and_returns_status(monkeypatch, isolated, tmp_path, capsys, delivery, ok, expected):
    def run(root, qwen, temp, *, delivery):
        assert qwen == root == tmp_path
        print(_PRIVATE)
        report = dict(eligible=True, baseline={"seen": 5}, scoped={"seen": 5})
        if delivery:
            report["delivery"] = dict(ok=ok)
        return report

    monkeypatch.setattr(probe, "_run", run)
    monkeypatch.setattr(probe, "sys", SimpleNamespace(flags=SimpleNamespace(isolated=1), path=[]))
    argv = [str(tmp_path), "--qwen", str(tmp_path)] + (["--delivery"] if delivery else [])
    assert probe.main(argv) == expected
    output = capsys.readouterr()
    assert _PRIVATE not in output.out + output.err
    assert json.loads(output.out)["baseline"] == {"seen": 5}


def test_actual_prompt_accounted_before_generation(isolated, monkeypatch):
    """使用已冻结的真实消息外壳，仅替换推理。按实收两条消息计算的预算必须一致。"""
    from knowledge.test.query.qwen_planner import HINT, QwenPlanner

    planner = QwenPlanner(None, None)
    seen = []

    def generate(prompt, check):
        check()
        seen.append(sum(len(m["content"].encode()) for m in prompt))
        data = json.loads(prompt[1]["content"])
        steps = [dict(key=f"s{i}", goal=g["key"]) for i, g in enumerate(data["goals"])]
        return json.dumps(dict(version=1, steps=steps)), 506, 93

    monkeypatch.setattr(planner, "_generate", generate)
    report = probe.evaluate(planner)
    rows = report["baseline"]["rows"] + report["scoped"]["rows"]
    assert report["eligible"] and len(seen) == 10
    assert [r["reserved"] for r in rows] == [128 + 2048 + n for n in seen]
    assert seen[5:] == [n + len(HINT.encode()) for n in seen[:5]]


def test_budget_missing_hint_is_rejected(planner, monkeypatch):
    """模拟预算只扣原始指令，尽管模型正常输出也不能准入。"""
    from knowledge.processor.query_process.agent.context import Budget

    reserve = Budget.reserve

    def undercharge(self, messages, reply):
        copied = [SimpleNamespace(content=m.content.replace(_HINT, "")) for m in messages]
        reserve(self, copied, reply)

    monkeypatch.setattr(Budget, "reserve", undercharge)
    report = probe.evaluate(planner)
    assert not report["eligible"] and report["baseline"]["counts"]["accepted"] == 5
    assert [r["error"] for r in report["scoped"]["rows"]] == ["invalid_budget"] * 5
