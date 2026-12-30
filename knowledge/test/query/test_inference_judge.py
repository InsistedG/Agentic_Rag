"""SPEC-153 · 合成语义控制与已发布证据的边界。"""
import pytest

from knowledge.evaluation import inference_judge as judge
from knowledge.evaluation.inference_judge import context
from knowledge.test.query.test_constraint_benchmark import mixed

pytestmark = pytest.mark.usefixtures("isolated")


def test_judge_slots():
    """TEST-522 / SC-522 · 只允许预登记的八个新题、两轮三版。"""
    assert judge.TARGETS == ("R01","R02","R03","R04","R07","R08","R10","R12")


@pytest.mark.parametrize("issue", ["swap","wrong_target","wrong_channel"])
def test_judge_ownership(issue):
    """TEST-522 / SC-522 · 即使引文摘要正确，错位、伪造目标或工具失败也不能交给裁判。"""
    case, docs, answer = mixed()
    case["id"] = "R01"
    from knowledge.evaluation.inference_cases import score
    row = dict(score(case,docs,answer,"scoped"), failed=False)
    if issue=="swap":
        row["sources"].reverse()
    if issue=="wrong_target":
        row["proof"][0]["target"]=False
    if issue=="wrong_channel":
        row["tool_error"]=True
    payload, reason = context(case,docs,row)
    assert payload is None and reason in ("invalid_proof","unavailable")


def test_unbound_not_abstention(monkeypatch):
    """TEST-522 / SC-522 · 评测时不能把结构错号算成正确拒答。"""
    from knowledge.test.query.test_live_agent import reply
    from types import SimpleNamespace
    case = next(x for x in judge.counterfactuals() if x["id"]=="C09B" and x["method"]=="scoped")
    data = dict(labels=[dict(id=22,effect="unclear")])
    result = judge.measure_review(SimpleNamespace(invoke=lambda messages:reply(data)),case)
    assert not result["ok"] and result["observed"] == "invalid" and result["failed"]


def test_controls():
    """TEST-522 / SC-522 · 成对条件保持固定资料，交替版本顺序，正反断言独立。"""
    rows = list(judge.counterfactuals())
    assert len(rows)==48 and len({(r["id"],r["method"]) for r in rows}) == 48
    assert len(list(judge.calibration())) == 12
    for i in range(0,48,4):
        a,b,c,d = rows[i:i+4]
        assert a["lines"] == b["lines"] == c["lines"] == d["lines"]
        assert a["method"] == d["method"] != b["method"] == c["method"]
        assert a["question"] != c["question"]
    with pytest.raises(ValueError):
        judge.controls(b"[]")


# 每个控制项指定逐行关系，用于回放业务 reducer。不是语义模型准确率。
FIXED = [
    ("block","allow"), ("block","allow"), ("block outside","outside allow"),
    ("allow","block"), ("block outside","outside allow"), ("allow","block"),
    ("block","block"), ("allow","allow"), ("allow","unclear"), ("allow","block"),
    ("allow block","allow block"), ("allow outside","outside block")
]


@pytest.mark.parametrize("case", list(judge.counterfactuals()), ids=lambda c:c["method"]+c["id"])
def test_fixed_labels(case):
    """TEST-522 / SC-522 · 与模型分开验证 12 对固定标签的应用，实际输入不带方向和预期。"""
    import json
    from types import SimpleNamespace
    from knowledge.test.query.test_live_agent import reply
    keys = case["id"]
    effects = FIXED[int(keys[1:3])-1][int(keys[-1]=="B")].split()
    seen = []
    def invoke(messages):
        seen.append(json.loads(messages[1].content))
        rows = [dict(id=11+i,effect=e) for i,e in enumerate(effects)]
        if case["method"]=="scoped":
            return reply(dict(labels=rows))
        def take(*labels):
            return [r["id"] for r in rows if r["effect"] in labels]
        return reply(dict(grounded=take("allow","block"),allows=take("allow"),blocks=take("block")))
    row = judge.measure_review(SimpleNamespace(invoke=invoke),case)
    assert not row["failed"] and len(seen)==1
    assert set(seen[0]) == {"question","products","review"}
    assert all(set(r)=={"id","slot","text"} for r in seen[0]["review"])
    assert [r["text"] for r in seen[0]["review"]] == case["lines"]
    prior_partial = (case["method"]=="semantic" and "outside" in effects)
    assert row["observed"] == ("rejected" if prior_partial else case["expected"])
    assert row["ok"] is (not prior_partial)


def test_empty_proof_has_no_cost():
    """TEST-522 / SC-522 · 证据空记零，故障不可评。不会把这两类发给外部裁判。"""
    case, docs, _ = mixed()
    case["id"]="R01"
    row=dict(id="R01",sources=[],proof=[],tool_error=False,source_errors=0,failed=False)
    assert judge.evaluate_claim(None,case,docs,row) == dict(verdict=0,issue="no_evidence")
    row["failed"]=True
    assert judge.evaluate_claim(None,case,docs,row) == dict(verdict=None,issue="unavailable")
