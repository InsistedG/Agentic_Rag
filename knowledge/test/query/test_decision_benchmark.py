"""SPEC-151 固定新题和重复评测口径。"""
import copy

import pytest

from knowledge.evaluation import live_benchmark as old


def test_new_cohort():
    """TEST-498 / SC-498 · 只核查分组与泄漏，不把题面写入测试输出。"""
    from knowledge.evaluation import decision_benchmark as bench
    cases = bench.load_cases()
    assert len(cases) == 20
    assert {n for c in cases for n in c["items"]}.isdisjoint(
        {n for c in old.load_cases() for n in c["items"]})
    for field, value in (("id", "N02"), ("phrase", ""), ("question", old.load_cases()[1]["question"]),
                         ("items", old.load_cases()[0]["items"]), ("gold", [1, 2]),
                         ("question", cases[2]["question"]+"！"), ("expected", "unknown")):
        wrong = copy.deepcopy(cases)
        wrong[0][field] = value
        with pytest.raises(ValueError):
            bench.validate(wrong)
    with pytest.raises(ValueError):
        bench.load_cases(b'[]')


def test_snapshot(monkeypatch):
    """TEST-498 / SC-498 · 只读快照拒绝缺失归属及原文不一致。"""
    from knowledge.evaluation import decision_benchmark as bench
    key = ("A", "124554665456677601")
    row = dict(item_name="A", chunk_id=key[1], title="标题", content="配 件")
    case = dict(items=["A"], gold=[key[1]], phrase="配件")
    monkeypatch.setattr(bench, "CORPUS", old.digest([tuple(row.values())]))
    monkeypatch.setattr(bench, "OWNERS", old.digest([key]))
    assert bench.snapshot([row], {key}, [case]) == {key:"配 件"}
    for r, owned, c in [([row], set(), [case]), ([dict(row, content="配")], {key}, [case]),
                        ([row], {key}, [dict(case, phrase="主机")])]:
        with pytest.raises(ValueError):
            bench.snapshot(r, owned, c)


def test_plan_and_meter():
    """TEST-504 / SC-504 · 轮换、付费派发位置和脱敏失败分类。"""
    from knowledge.test import live_phase11_probe as probe
    from knowledge.evaluation import decision_benchmark as bench
    plan = list(probe.schedule(False))
    assert len(plan) == 80
    assert [m for _,m,_ in plan[:4]] == ["agent","candidate","candidate","agent"]
    for first, second in zip(plan[:40:2], plan[40::2]):
        assert first[0] == second[0] and first[1] != second[1] and (first[2],second[2]) == (1,2)
    dev = list(probe.schedule(True))
    assert len(dev) == 13 and [c["id"] for c,m,_ in dev if m=="manual"] == ["H07"]*3

    class Failed:
        def agent_query(self, *args, **kwargs):
            assert kwargs["optimized"] is True
            raise TimeoutError("NEVER_PUBLISH")
    r = probe.measure(Failed(), bench.load_cases()[0], "candidate", 2, {}, probe.previous.Meter())
    assert r["failure"]=="service_timeout" and r["repeat"]==2 and "NEVER_PUBLISH" not in str(r)
    assert r["trace"] == [] and r["failed"] and not r["ok"]


def test_immutable_judge_input(tmp_path, monkeypatch):
    """TEST-503 / SC-503 · 裁判仅能基于完整业务批次，清单与数据一起换掉也拒绝。"""
    import json
    from hashlib import sha256
    from knowledge.test import live_phase11_judge as judge
    from knowledge.test import live_phase11_probe as probe
    from knowledge.evaluation import decision_benchmark as bench
    rows = [dict(id=c["id"], method=m, repeat=i) for c,m,i in probe.schedule(False)]
    def freeze(records):
        raw = "".join(json.dumps(x)+"\n" for x in records).encode()
        (tmp_path/"rows.jsonl").write_bytes(raw)
        digest = sha256(raw).hexdigest()
        data = dict(stage="holdout", complete=True, model="deepseek-flash", positions=80,
                    cases=bench.FINGERPRINT, corpus=bench.CORPUS, ownership=bench.OWNERS, sha256=digest)
        (tmp_path/"manifest.json").write_text(json.dumps(data), encoding="utf8")
        return digest
    monkeypatch.setattr(judge, "FROZEN", freeze(rows))
    assert judge.frozen(tmp_path) == rows
    wrong = rows[:-1] + [rows[0]]
    forged = freeze(wrong)
    with pytest.raises(ValueError):
        judge.frozen(tmp_path)
    monkeypatch.setattr(judge, "FROZEN", forged)
    with pytest.raises(ValueError):
        judge.frozen(tmp_path)


def test_masked_transport(monkeypatch):
    """TEST-503 / SC-503 · 固定模型和裁判地址，禁止把任意请求发往重定向目标。"""
    import httpx
    from knowledge.test import live_phase11_judge as judge
    monkeypatch.setenv("DEEPSEEK_API_KEY","SYNTHETIC")
    sent = []
    def redirect(request):
        sent.append(request.url.host)
        return httpx.Response(307,headers={"location":"https://example.invalid"})
    with httpx.Client(transport=httpx.MockTransport(redirect),follow_redirects=True) as client:
        with pytest.raises(httpx.HTTPStatusError):
            judge.invoke(client, "synthetic")
    assert sent == ["api.deepseek.com"]


def test_frozen_report():
    """TEST-505 / SC-505 · 页面与受信行、归属诊断、两轮逐题与裁判一致，离线不外联。"""
    import json
    import re
    from knowledge.test import live_phase11_judge as report
    from knowledge.evaluation import decision_benchmark as bench
    rows = report.frozen(report.ROOT/"holdout")
    judge = json.loads((report.ROOT/"judge/semantic.json").read_bytes())
    summary = json.loads((report.ROOT/"judge/summary.json").read_bytes())
    assert judge["batch"] == report.FROZEN and report.evaluate(rows, judge) == summary
    assert not summary["release"] and not summary["recommend"]
    assert all(row["action"] == "clarify" or len(row["trace"]) ==
               (row["rounds"]+1)*len(bench.load_cases()[int(row["id"][1:])-1]["items"]) for row in rows)
    page = (report.ROOT/"index.html").read_text("utf8")
    assert "connect-src 'none'" in page and not re.search(r"\b(?:src|href)\s*=", page)
    data = json.loads(page.split('<script type="application/json" id="snapshot">')[1].split('</script>')[0])
    def project(items, names):
        return [{k:r[k] for k in names.split()} for r in items]
    assert data == dict(summary=summary,
                       cases=project(bench.load_cases(),"id items question reference expected"),
                       rows=project(rows,"id method repeat ok action calls input ms rounds trace"),
                       controls=judge["controls"]["rows"])
