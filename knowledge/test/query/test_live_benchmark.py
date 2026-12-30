"""SPEC-150 · 实机评测的离线契约。"""
import copy
import pytest
from knowledge.evaluation import live_benchmark as bench


def test_freeze():
    """TEST-492 / SC-492 · 题面冻结、跨集合冲突、超大原片编号。"""
    rows = bench.load_cases()
    assert len(rows) == 20 and all(isinstance(x, str) for r in rows for x in r['gold'])
    assert len({p for r in rows for p in r['items']}) == 8
    for field, value in (('question', rows[1]['question']+'！'), ('gold', [7, 8]),
                         ('id', 'H02'), ('items', ['华为显示器 B3-241H'])):
        bad = copy.deepcopy(rows)
        bad[0][field] = value
        with pytest.raises(ValueError):
            bench.validate(bad)
    with pytest.raises(ValueError):
        bench.load_cases(raw=b'[]')


def sample(i=0):
    case = bench.load_cases()[i]
    docs = {k: "资料 " + case["phrase"] for k in zip(case["items"], case["gold"])}
    sources = [dict(item=name, chunk_id=cid, start=3, end=len(text), text=text[3:],
                    polarity="refutes" if i == 2 else "supports") for (name, cid), text in docs.items()]
    answer = dict(path="agentic", reason=case["expected"], sources=sources, missing=[], steps=[])
    return case, docs, answer


@pytest.mark.parametrize("fault", ["wrong_owner","numeric","offset","omitted","forged","polarity","tool"])
def test_sources(fault):
    """TEST-493 / SC-493 · 原文、位置、完整性、主体和反证同时成立。"""
    c, docs, result = sample(2)
    assert bench.grade(c, docs, result, "agent")["ok"]
    row = result["sources"][0]
    if fault == "wrong_owner":
        row["item"] = c["items"][1]
    elif fault == "numeric":
        row["chunk_id"] = int(row["chunk_id"])
    elif fault == "offset":
        row["start"] = True
    elif fault == "omitted":
        result["sources"].pop()
    elif fault == "forged":
        row["text"] += "!"
    elif fault == "tool":
        result["steps"].append({"status":"timeout"})
    else:
        row["polarity"] = "supports"
    assert not bench.grade(c, docs, result, "agent")["ok"]


def test_unknown():
    """TEST-493 / SC-493 · 真实缺证不得被技术故障冒充。"""
    c, docs, r = sample(14)
    r.update(missing=c["items"], reason="no_progress")
    assert bench.grade(c, docs, r, "agent")["ok"]
    r["steps"] = [{"status":"error"}]
    assert not bench.grade(c, docs, r, "agent")["ok"]
    c, docs, r = sample(18)
    r.update(path="clarify")
    assert bench.grade(c, docs, r, "agent")["ok"]
    assert not bench.grade(c, docs, r, "manual")["ok"]


def test_order_metrics():
    """TEST-494 / SC-494 · 对照轮换、失败时延、缺失判定和真实零请求。"""
    orders = [bench.order(i) for i in range(6)]
    assert all(set(o) == set(bench.METHODS) for o in orders)
    assert len(set(orders)) == 6
    assert bench.percentiles([1, 9, 2, None]) == dict(n=3, p50=2, p95=9)
    assert bench.percentiles([]) == dict(n=0, p50=None, p95=None)
    assert bench.billing([])["usd"] == 0
    assert bench.billing([{}])["usd"] is None
    tok = dict(prompt_tokens=100, completion_tokens=8, total_tokens=108, prompt_cache_hit_tokens=80,
               prompt_cache_miss_tokens=20)
    paid = bench.billing([tok])
    assert paid["usd"] == pytest.approx((80*.003+20*.15+8*.6)/1e6)
    for bad in [dict(tok,prompt_tokens=True),dict(tok,total_tokens=8),dict(tok,prompt_cache_hit_tokens=0)]:
        assert bench.billing([bad])["usd"] is None
    assert bench.billing([dict(tok,prompt_tokens=-1)])["input"] is None


from knowledge.test.query.conftest import isolated


def test_compact_payload(monkeypatch, isolated):
    """TEST-495 / SC-495 · 仅改变 JSON 语法空白，保留内容、顺序、预算和默认路径。"""
    from knowledge.test.query.test_live_agent import setup, A, B
    from knowledge.processor.query_process.agent.model import StructuredModel
    from knowledge.processor.query_process.agent.context import Budget
    import json
    svc, client, _ = setup(monkeypatch)
    request, debit = [], []
    invoke = client.invoke
    reserve = Budget.reserve
    def capture(messages):
        request.append(tuple(m.content for m in messages))
        return invoke(messages)
    def count(self, messages, reply):
        debit.append(Budget._debit((m.content for m in messages), reply))
        return reserve(self, messages, reply)
    client.invoke = capture
    monkeypatch.setattr(Budget, "reserve", count)
    q = '对比 HDMI  接法，保留空格和“逗号, 冒号: ”'
    before = svc.agent_query([A,B], q)
    original, billed = request.copy(), debit.copy()
    request.clear()
    debit.clear()
    after = svc.agent_query([A,B], q, compact=True)
    assert after == before and debit == billed and len(request) == len(original) >= 4
    for (s, a), (t, b) in zip(original, request):
        assert s == t and json.loads(a) == json.loads(b)
        assert len(b.encode()) < len(a.encode())
    assert q in request[0][1]
    with pytest.raises(ValueError):
        StructuredModel(client, compact=1)


def test_semantic_scope():
    """TEST-496 / SC-496 · 仅还原指定题发布过的原句，其他来源和无效分数拒绝。"""
    from knowledge.evaluation import live_semantic as sem
    case, docs, result = sample()
    proof = bench.projections(case, docs, result, "agent")
    fields = sem.fields(case, docs, proof)
    assert fields["retrieved_contexts"] == [s["text"] for s in result["sources"]]
    assert all(t in fields["response"] for t in fields["retrieved_contexts"])
    for bad in [[], [dict(proof[0], start=0)], [dict(proof[0], digest="0"*64)]]:
        with pytest.raises(ValueError):
            sem.fields(case, docs, bad)
    with pytest.raises(ValueError):
        sem.fields(bench.load_cases()[1], docs, proof)
    assert all(sem.score(x) is None for x in (None, True, float("inf"), -1, 1.01))
    assert sem.score(0.0) == 0.0


def test_pair_gate():
    """TEST-497 / SC-497 · 有效分母、丢行、单题退化和超支都不能由均值掩盖。"""
    cases = bench.load_cases()
    rows = [dict(id=c['id'], method=m, ms=100, first_ms=None, ok=True, failed=False,
                 unsupported=False, source_errors=0, tool_error=False, limit_ok=True,
                 input=90 if m=="compact" else 100, output=10, calls=1, usd=.001,
                 gold_hits=len(c['gold']), required=len(c['gold']), sources=c["gold"])
            for c in cases for m in bench.METHODS]
    scores = {m:{i:dict.fromkeys(bench.METRICS, .9) for i in bench.SEMANTIC}
              for m in ("agent","compact")}
    good = bench.evaluate(rows, scores)
    assert good["recommend"] and not good["release"]
    for bad in (rows[:-1], rows+[rows[0]]):
        with pytest.raises(ValueError):
            bench.evaluate(bad, scores)
    for field, value in (("input",None),("limit_ok",False),("ok",False),("usd",None),
                         ("source_errors",1),("failed",True),("unsupported",True)):
        assert not bench.evaluate(rows[:-1]+[dict(rows[-1], **{field:value})], scores)["recommend"]
    scores["compact"]["H01"]["faithfulness"] = None
    assert not bench.evaluate(rows,scores)["recommend"]


def test_failed_probe():
    """TEST-494 / SC-494 · 真正的失败不丢题，未收到用量的请求也计入成本分母。"""
    from knowledge.test.live_phase10_probe import measure, Meter
    meter = Meter()
    case = bench.load_cases()[0]
    class Broken:
        def agent_query(self, *args, **kwargs):
            meter.start(None)
            raise RuntimeError("PRIVATE_EXCEPTION")
    row = measure(Broken(), case, "compact", {}, meter)
    assert row["id"] == "H01" and row["failed"] and not row["ok"]
    assert row["required"] == 2 and row["calls"] == 1 and row["usd"] is None
    assert "PRIVATE" not in str(row) and row["first_ms"] is None
    assert row["failure"] == "service_unavailable"


@pytest.mark.parametrize("error,code", [(ValueError, "service_rejected"),
                                        (TimeoutError, "service_timeout"),
                                        (KeyError, "service_other")])
def test_safe_error_category(error, code):
    """TEST-493 / SC-493 · 故障可区分，但不保存异常文本或未经验证的返回值。"""
    from knowledge.test.live_phase10_probe import measure, Meter
    class Broken:
        def query(self, *args):
            raise error("PRIVATE")
    row = measure(Broken(), bench.load_cases()[0], "manual", {}, Meter())
    assert row["failed"] and row["failure"] == code and "PRIVATE" not in str(row)
    broken_result = type("Malformed", (), {"query": lambda *args: {"answer":"PRIVATE"}})()
    row = measure(broken_result, bench.load_cases()[0], "manual", {}, Meter())
    assert row["failed"] and row["failure"] == "measurement" and "PRIVATE" not in str(row)


def test_judge_limits():
    """TEST-496 / SC-496 · 低额测试上限对超时和畸形计费也生效，越界不派发。"""
    from knowledge.evaluation.live_semantic import Judge
    calls = []
    def reply(text):
        calls.append(text)
        raise TimeoutError
    judge = Judge(reply, limit=1)
    with pytest.raises(TimeoutError):
        judge.ask("synthetic")
    with pytest.raises(ValueError):
        judge.ask("synthetic")
    assert len(calls) == 1 and judge.receipts == [None]
    for invalid in (-1, 97, True):
        with pytest.raises(ValueError):
            Judge(reply, limit=invalid)


def test_bound_reports(tmp_path):
    """TEST-496 / SC-496 · 拒绝裁判输入调包与过期快照，不能直接外发报告文本。"""
    from knowledge.test.live_phase10_probe import frozen_rows
    source = bench.SOURCE.parents[1]/"reports/phase10/holdout"
    assert len(frozen_rows(source)) == 60
    for name in ("rows.jsonl", "manifest.json"):
        (tmp_path/name).write_bytes((source/name).read_bytes())
    with (tmp_path/"rows.jsonl").open("ab") as f:
        f.write(b" ")
    with pytest.raises(ValueError):
        frozen_rows(tmp_path)


def test_attribution_control():
    """TEST-496 / SC-496 · 诊断只补商品归属，不能改变原始答案、原句和参考答案。"""
    from knowledge.evaluation import live_semantic as sem
    c, docs, result = sample()
    proof = bench.projections(c, docs, result, "agent")
    original = sem.fields(c, docs, proof)
    bound = sem.fields(c, docs, proof, attributed=True)
    assert {k:v for k,v in original.items() if k!="retrieved_contexts"} == {
        k:v for k,v in bound.items() if k!="retrieved_contexts"}
    assert bound["retrieved_contexts"] == [
        f"商品：{name}\n手册原文：{text}" for name,text in zip(c["items"],original["retrieved_contexts"])]
    proof[0]["slot"] = 1
    with pytest.raises(ValueError):
        sem.fields(c, docs, proof, attributed=True)


def test_actual_report_replay():
    """TEST-497 / SC-497 · 离线复算本轮分数。诊断分数不能替换原指标。"""
    import json
    from knowledge.test.live_phase10_probe import frozen_rows
    root = bench.SOURCE.parents[1]/"reports/phase10"
    rows = frozen_rows(root/"holdout")
    scores = json.loads((root/"judge/semantic.json").read_text("utf8"))["scores"]
    report = bench.evaluate(rows, scores)
    assert report == json.loads((root/"judge/summary.json").read_text("utf8"))
    assert report == bench.judged_summary(rows, json.loads((root/"judge/semantic.json").read_text("utf8")))
    assert not report["recommend"] and not report["release"]
    assert report["paired"]["agent_compact"]["lost"] == ["H04"]
    for case in bench.load_cases():
        assert len({r["method"] for r in rows if r["id"] == case["id"]}) == 3
    for r in rows:
        assert r["required"] == (2 if int(r["id"][1:]) <= 8 else 1 if int(r["id"][1:]) <= 14 else 0)
        assert not r["source_errors"] and len(r["sources"]) == len(r["proof"])
        assert all(type(s) is str and s.isdecimal() for s in r["sources"])
        assert r["calls"] <= (2 if r["method"] == "manual" else 12)
        assert "question" not in r and "answer" not in r and "text" not in r


def test_index_change(monkeypatch):
    """TEST-492 / SC-492 · 原文或归属漂移，或错配的金标原句禁止入测。"""
    cell = dict(item_name="A",chunk_id="123456789012345678",title="标题",content="手册示例")
    owned = {("A",cell["chunk_id"])}
    cases = [dict(items=["A"],gold=[cell["chunk_id"]],phrase="示例")]
    monkeypatch.setattr(bench, "CORPUS", bench.digest([tuple(cell.values())]))
    monkeypatch.setattr(bench, "OWNERS", bench.digest(sorted(owned)))
    assert len(bench.snapshot([cell], owned, cases)) == 1
    for docs, owners, labels in [([dict(cell,content="其他")],owned,cases),
                                 ([cell],set(),cases),([cell],owned,[dict(cases[0],phrase="缺失")])]:
        with pytest.raises(ValueError):
            bench.snapshot(docs,owners,labels)


@pytest.mark.parametrize("field,value", [
    ("ms", None), ("ms", float("nan")), ("ms", -1), ("first_ms", 110),
    ("output", None), ("calls", 13), ("usd", float("inf")), ("input", False),
    ("ok", "true"), ("limit_ok", 1),
])
def test_invalid_measurements(field, value):
    """TEST-497 / SC-497 · 单题缺数、越界或类型错误不能让不完整的对照过关。"""
    rows, scores = complete_batch()
    assert bench.evaluate(rows, scores)["recommend"]
    rows[2][field] = value
    result = bench.evaluate(rows, scores)
    assert "incomplete_or_error" in result["blockers"] and not result["recommend"]
    assert result["methods"]["compact"]["n"] == 20


def test_judge_receipt_required():
    """TEST-496 / SC-496 · 分数齐全也要复核裁判的实际计费和异常。"""
    rows, scores = complete_batch()
    bill = bench.billing([dict(prompt_tokens=10, completion_tokens=2, total_tokens=12,
                               prompt_cache_hit_tokens=0, prompt_cache_miss_tokens=10)] * 37)
    report = dict(scores=scores, issues=[], billing=bill)
    assert bench.judged_summary(rows, report)["recommend"]
    for bad in [dict(report, billing=bench.billing([None])), dict(report, billing=bench.billing([])),
                dict(report, issues=[["compact","H01","context_recall"]]),
                dict(report, billing=dict(bill, calls=97)), dict(report, billing=dict(bill, usd=0)),
                dict(report, billing=dict(bill, hit=371)), dict(report, billing=dict(bill, usd=.0001))]:
        summary = bench.judged_summary(rows, bad)
        assert not summary["recommend"] and "judge_incomplete" in summary["blockers"]


def test_meter_reconciliation():
    """TEST-494 / SC-494 · 实测缓存、用量与预留的逐行交叉复核。"""
    from knowledge.test.live_phase10_probe import frozen_rows
    rows = frozen_rows(bench.SOURCE.parents[1]/"reports/phase10/holdout")
    assert all(bench._complete(row) == (not row["failed"]) for row in rows)
    for k, value in [("hit", -1), ("hit", None), ("usd", .003), ("reported", 0),
                     ("reserved", 0), ("output", 0)]:
        assert not bench._complete(dict(rows[0], **{k:value}))


def complete_batch():
    rows = [dict(id=c["id"], method=m, ms=100, first_ms=None if m=="manual" else 1,
                 ok=True, failed=False, unsupported=False, source_errors=0, tool_error=False,
                 limit_ok=True, input=90 if m=="compact" else 100, output=10, calls=1, usd=.001,
                 gold_hits=len(c["gold"]), required=len(c["gold"]), sources=c["gold"])
            for c in bench.load_cases() for m in bench.METHODS]
    return rows, {m:{i:dict.fromkeys(bench.METRICS, .9) for i in bench.SEMANTIC}
                  for m in ("agent", "compact")}


def test_read_only_report():
    """TEST-497 / SC-497 · 离线报告只投影冻结样例、指标和预先允许的逐题字段。"""
    import json
    import re
    from knowledge.test.live_phase10_probe import frozen_rows
    root = bench.SOURCE.parents[1]/"reports/phase10"
    page = (root/"index.html").read_text("utf8")
    assert "connect-src 'none'" in page and not re.search(r"\b(?:src|href)\s*=", page)
    snapshot = json.loads(page.split('<script type="application/json" id="batch">')[1].split('</script>')[0])
    summary = json.loads((root/"judge/summary.json").read_text("utf8"))
    extra = json.loads((root/"attribution/attribution.json").read_text("utf8"))
    cols = ("id","method","ok","failed","action","gold_hits","required","ms","input","output","calls","usd")
    labels = ("id","items","question","reference","expected")
    assert snapshot == {
        "summary": summary,
        "diagnostic": extra["scores"],
        "rows": [{k:r[k] for k in cols} for r in frozen_rows(root/"holdout")],
        "cases": [{k:r[k] for k in labels} for r in bench.load_cases()],
    }
