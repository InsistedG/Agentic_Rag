"""SPEC-151 · SC-503 · 不读取本阶段留出题，替代模型派发边界。"""
import asyncio
from hashlib import sha256
import json

import pytest

from knowledge.evaluation import live_benchmark, live_calibration
from knowledge.evaluation.live_semantic import Judge

pytestmark = pytest.mark.usefixtures("isolated")


def packet(claim, verdict=1):
    return {"statements": [{"statement": claim, "reason": "PRIVATE_REASON", "verdict": verdict}]}


@pytest.mark.parametrize("bad", [True, False, "1", 1.0, 2, -1, None])
def test_verdict_is_strict(bad):
    """TEST-503 / SC-503 · 防止非零值和类型转换冒充正确蕴含。"""
    text = json.dumps(packet("事实", bad))
    with pytest.raises(ValueError):
        live_calibration._verdict(text, "事实")


def test_verdict_binding():
    """TEST-503 / SC-503 · 只认当前声明的唯一判定，缺失、调换或重复均拒绝。"""
    for verdict in (0, 1):
        assert live_calibration._verdict(json.dumps(packet("事实", verdict)), "事实") == verdict
    line = packet("事实")["statements"][0]
    for data in ({"statements":[]}, {"statements":[line, line]}, packet("另一句"),
                 {"statements":[dict(line,reason=" ")]}, {"statements":[dict(line,extra=1)]}):
        with pytest.raises(ValueError):
            live_calibration._verdict(json.dumps(data), "事实")
    raw = json.dumps(packet("事实")).replace('"verdict": 1', '"verdict": 0, "verdict": 1')
    with pytest.raises(ValueError):
        live_calibration._verdict(raw, "事实")


def proof(item, cid, text, docs, slot=0):
    docs[item, cid] = "HIDDEN" + text + "HIDDEN"
    return {"cid":cid, "slot":slot, "start":6, "end":6+len(text), "digest":sha256(text.encode()).hexdigest()}


def fixture():
    old_rows, old_docs, rows, docs, cases = [], {}, [], {}, []
    for c in live_benchmark.load_cases():
        if c["id"] in live_benchmark.SEMANTIC:
            p = proof(c["items"][0], c["gold"][0], c["phrase"], old_docs)
            old_rows.append(dict(method="agent", id=c["id"], proof=[p], failed=False, source_errors=0))
    for number in range(1, 21):
        key = f"N{number:02}"
        items = [key+"主机", key+"显示器"] if number <= 8 else [key+"主机"]
        cases.append(dict(id=key, reference="支持操作"+key, items=items, question="HIDDEN"))
        for repeat in (1,2):
            for method in ("agent","candidate"):
                excerpts = [proof(name, str(number*10+i), "原句"+name, docs, i) for i,name in enumerate(items)]
                rows.append(dict(method=method,id=key,repeat=repeat,proof=excerpts,
                                 failed=False,source_errors=0,answer="HIDDEN"))
    return old_rows, old_docs, rows, docs, cases


class Fake:
    def __init__(self):
        self.jobs = []

    def __call__(self, prompt):
        job = json.JSONDecoder().raw_decode(prompt.rsplit("\ninput: ", 1)[1])[0]
        n = len(self.jobs)
        self.jobs.append(job)
        verdict = int(n >= 12 or n%3 == 0)
        result = packet(job["statements"][0], verdict)
        return dict(choices=[dict(finish_reason="stop",message={"content":json.dumps(result)})],
                    usage=dict(prompt_tokens=101, completion_tokens=7, total_tokens=108,
                               prompt_cache_hit_tokens=50, prompt_cache_miss_tokens=51))


def run(send, inputs=None, limit=48):
    report = asyncio.run(live_calibration.calibrate(Judge(send, limit=limit), *(inputs or fixture())))
    assert not any(word in json.dumps(report, ensure_ascii=False, allow_nan=False)
                   for word in ("PRIVATE","HIDDEN","原句","支持操作","商品："))
    return report


def test_calibration():
    """TEST-503 / SC-503 · 12 个独立控制，16 个版本和轮次位置，实际回执，不包含其他题。"""
    send = Fake()
    old_rows, old_docs, rows, docs, cases = fixture()
    result = run(send, (old_rows, old_docs, list(reversed(rows)), docs, cases))
    assert result["passed"] and result["calibrated"]
    assert result["ragas"] == "0.4.3"
    assert result["billing"]["calls"] == len(send.jobs) == 28
    assert result["billing"]["input"] == 101*28
    assert all("HIDDEN" not in str(j) for j in send.jobs)
    controls = result["controls"]
    assert controls["valid"] == controls["correct"] == controls["expected"] == 12
    gold = {c["id"]:c for c in live_benchmark.load_cases()}
    for i, k in enumerate(("H01","H03","H09","H11")):
        good, false, other = send.jobs[3*i:3*i+3]
        item = gold[k]["items"][0]
        assert good["context"] == false["context"] == other["context"]
        assert good["context"] == "商品："+item+"\n手册原文："+gold[k]["phrase"]
        assert good["statements"] != false["statements"]
        assert item in good["statements"][0] and item in false["statements"][0]
        assert item not in other["statements"][0]
        assert [row["kind"] for row in controls["rows"][3*i:3*i+3]] == ["correct","wrong_fact","wrong_item"]
    assert len(result["results"]) == 16
    assert {tuple(row[k] for k in ("id","method","repeat")) for row in result["results"]} == {
        (key, method, repeat) for key in ("N01","N03","N09","N11")
        for method in ("agent","candidate") for repeat in (1,2)}
    for row, job in zip(result["results"], send.jobs[12:], strict=True):
        case = cases[int(row["id"][1:])-1]
        assert len(job["statements"]) == 1 and case["reference"] in job["statements"][0]
        for name in case["items"]:
            assert name in job["statements"][0]
            assert "商品："+name+"\n手册原文：原句"+name in job["context"]
    for stats in result["methods"].values():
        assert stats["valid"] == stats["supported"] == stats["expected"] == 8


@pytest.mark.parametrize("bad", ["missing","duplicate","method","repeat","cases","old_duplicate",
                                  "old_missing","limit","reuse","empty_reference","missing_reference"])
def test_structure_before_dispatch(bad):
    """TEST-503 / SC-503 · 基线、题号、方法及轮次必须一一对应，结构异常时零派发。"""
    send = Fake()
    old, old_docs, rows, docs, cases = fixture()
    judge = Judge(send, limit=49 if bad=="limit" else 48)
    if bad == "missing":
        rows.pop()
    elif bad == "duplicate":
        rows[-1] = rows[0]
    elif bad == "method":
        rows[-1]["method"] = "other"
    elif bad == "repeat":
        rows[0]["repeat"] = True
    elif bad == "cases":
        cases[0] = cases[-1]
    elif bad == "old_duplicate":
        old.append(old[0])
    elif bad == "old_missing":
        old.pop()
    elif bad == "reuse":
        judge.receipts.append(None)
    elif bad == "empty_reference":
        cases[10]["reference"] = " "
    elif bad == "missing_reference":
        cases[2].pop("reference")
    with pytest.raises(ValueError):
        asyncio.run(live_calibration.calibrate(judge,old,old_docs,rows,docs,cases))
    assert not send.jobs


@pytest.mark.parametrize("scope", ["new","old"])
@pytest.mark.parametrize("corruption", ["digest","offset","boolean","slot","missing","failed","error",
                                          "forged","extra","numeric","empty","per_item_limit"])
def test_unsafe_evidence(scope, corruption):
    """TEST-503 / SC-503 · 未验证位置不外发，不移除失败分母或泄露临时正文。"""
    data = fixture()
    old, old_docs, rows, docs, cases = data
    row = old[0] if scope=="old" else rows[0]
    p = row["proof"][0]
    if corruption == "digest":
        p["digest"] = "0"*64
    elif corruption == "offset":
        p["start"] = -1
    elif corruption == "boolean":
        p["slot"] = False
    elif corruption == "slot":
        p["slot"] = -1
    elif corruption == "missing":
        row["proof"] = []
    elif corruption == "failed":
        row["failed"] = True
    elif corruption == "error":
        row["source_errors"] = 1
    elif corruption == "forged":
        p["cid"] = "999999"
    elif corruption == "extra":
        row["proof"] = [p]*7
    elif corruption == "per_item_limit":
        row["proof"] = [p]*4
    elif corruption == "numeric":
        p["cid"] = int(p["cid"])
    elif corruption == "empty":
        p.update(end=p["start"],digest=sha256(b"").hexdigest())
    send = Fake()
    result = run(send,data)
    assert not result["passed"]
    if scope == "old":
        assert not result["calibrated"] and result["controls"]["valid"] == 9
        assert result["controls"]["expected"] == 12 and len(send.jobs) == 25
        skipped = result["controls"]["rows"][:3]
    else:
        assert result["methods"]["agent"]["expected"] == 8
        assert result["methods"]["agent"]["valid"] == 7 and len(send.jobs) == 27
        skipped = result["results"][:1]
    assert all(r["verdict"] is None and r["issue"] in ("invalid_proof","unavailable") for r in skipped)
    assert all("HIDDEN" not in str(j) for j in send.jobs)


def test_legacy_gold_required():
    """TEST-503 / SC-503 · 同一旧商品的另一条真实引文不能替代预登记的校准金标。"""
    data = fixture()
    old, docs = data[:2]
    case = live_benchmark.load_cases()[0]
    old[0]["proof"] = [proof(case["items"][0], "42", case["phrase"], docs)]
    result = run(Fake(), data)
    assert result["controls"]["valid"] == 9
    assert not result["passed"] and not result["calibrated"]


@pytest.mark.parametrize("index", [0, 1, 2, 13])
def test_control_or_candidate_regression(index):
    """TEST-503 / SC-503 · 宽松裁判、误拒裁判、候选支持次数退化都不允许通过。"""
    send = Fake()
    def flip(prompt):
        response = send(prompt)
        if len(send.jobs) == index+1:
            claim = send.jobs[-1]["statements"][0]
            response["choices"][0]["message"]["content"] = json.dumps(packet(claim, int(index in (1,2))))
        return response
    report = run(flip)
    assert not report["passed"]
    assert report["controls"]["valid"] == 12
    assert report["calibrated"] == (index == 13)
    assert report["controls"]["correct"] == (12 if index == 13 else 11)
    if index == 13:
        assert report["methods"]["candidate"] == dict(expected=8, valid=8, supported=7)


@pytest.mark.parametrize("error", ["reply", "timeout", "receipt","malformed","wrong_claim","truncated"])
def test_faults(error):
    """TEST-503 / SC-503 · 每次调用单列异常，格式错误和回执缺失均不假设免费或通过。"""
    send = Fake()
    def faulty(prompt):
        response = send(prompt)
        if len(send.jobs) not in (1, 14):
            return response
        choice = response["choices"][0]
        if error == "timeout":
            raise TimeoutError("PRIVATE_TIMEOUT")
        if error == "reply":
            choice["message"]["content"] = "PRIVATE_DATA"
        if error == "receipt":
            response.pop("usage")
        if error == "malformed":
            response["usage"]["total_tokens"] = True
        if error == "wrong_claim":
            choice["message"]["content"] = json.dumps(packet("PRIVATE_OTHER"))
        if error == "truncated":
            choice["finish_reason"] = "length"
        return response
    report = run(faulty)
    assert report["billing"]["calls"] == len(send.jobs) == 28
    assert not report["passed"] and not report["calibrated"]
    assert report["controls"]["valid"] == 11
    assert report["methods"]["candidate"]["valid"] == 7
    assert report["methods"]["agent"]["valid"] == 8
    for row in (report["controls"]["rows"][0], report["results"][1]):
        assert row["verdict"] is None
        assert row["issue"] == ("missing_usage" if error in ("receipt","malformed") else "judge_error")
    assert (report["billing"]["usd"] is None) == (error in ("timeout","receipt","malformed"))


@pytest.mark.parametrize("limit", [1,12,27])
def test_exhaustion(limit):
    """TEST-503 / SC-503 · 次数耗尽时保留缺少的后续位置，不重试。"""
    send = Fake()
    report = run(send, limit=limit)
    assert not report["passed"] and report["billing"]["calls"] == len(send.jobs) == limit
    assert report["calibrated"] is (limit>=12)
    all_positions = report["controls"]["rows"] + report["results"]
    assert len(all_positions) == 28
    assert all(r["issue"]=="judge_budget" and r["verdict"] is None for r in all_positions[limit:])
