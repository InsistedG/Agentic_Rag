"""SC-542 / TEST-542 · 实现冻结后的对照、盲测、记录和重放。"""
import ast
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest
from knowledge.evaluation import clause_benchmark as bench
from knowledge.evaluation.split_audit import _normalize

METHODS = ("scoped","bound","clause")
DATA = Path(__file__).parents[2]/"evaluation/data/clause_pairs_v1.json"


def test_locked_pairs_and_changed_bytes():
    raw = DATA.read_bytes().replace(b"\r\n",b"\n")
    rows = bench.controls()
    assert len(rows)==24
    assert [c["id"] for c in rows]==[f"K{i:02}" for i in range(1,25)]
    assert bench.controls(raw.replace(b"\n",b"\r\n"))==rows
    with pytest.raises(ValueError):
        bench.controls(raw+b" ")
    assert Counter(c["group"] for c in rows)==dict.fromkeys("数值 量词 状态 事实 前提 冲突".split(),4)
    assert Counter(t["expected"] for c in rows for t in c["tests"])==dict(
        supports=18,refutes=13,rejected=13,conflict=4)


def test_development_questions_are_disjoint():
    seen = set()
    for kind in ("policy","limits","review","agent"):
        file = Path(__file__).with_name(f"test_clause_{kind}.py")
        for node in ast.walk(ast.parse(file.read_text("utf8"))):
            if isinstance(node,ast.Constant) and isinstance(node.value,str):
                seen.add(_normalize(node.value))
    questions = {_normalize(t["question"]) for c in bench.controls() for t in c["tests"]}
    assert len(questions)==48
    assert questions.isdisjoint(seen)


def test_rotation_by_position():
    rows = list(bench.counterfactuals())
    assert len(rows)==144
    for n in range(48):
        cases = rows[n*3:n*3+3]
        assert {j["id"] for j in cases}=={f"K{n//2+1:02}{'AB'[n%2]}"}
        assert tuple(j["method"] for j in cases)==METHODS[n%3:]+METHODS[:n%3]
        assert len({(j["question"],tuple(j["lines"]),j["expected"]) for j in cases})==1


@pytest.mark.parametrize("mutation",[
    lambda rows:rows.pop(), lambda rows:rows.reverse(),
    lambda r:r[0].update(extra=True),lambda r:r[0].update(group="前提"),
    lambda r:r[0].update(lines=[]),lambda r:r[0].update(lines=["注"]*4),
    lambda r:r[0].update(lines=[r[1]["lines"][0]]),
    lambda r:r[0].update(lines=["未完"]),lambda r:r[0].update(title=" "),
    lambda r:r[0].update(tests=r[1]["tests"]),lambda r:r[0]["tests"].pop(),
    lambda r:r[0]["tests"][0].update(guess="ok"),lambda r:r[0]["tests"][0].update(expected="other"),
    lambda r:r[0]["tests"][0].update(expected="refutes"),
    lambda r:r[0]["tests"][1].update(question="联系我 test@example.org"),
    lambda r:r[0]["tests"][1].update(question="   "),
])
def test_validation_before_dispatch(mutation):
    rows = bench.controls()
    mutation(rows)
    with pytest.raises(ValueError):
        bench.validate_controls(rows)


@pytest.mark.parametrize("method",METHODS)
def test_historical_question_exclusion(method):
    from knowledge.evaluation import bound_cases as prior, inference_judge
    rows = bench.controls()
    q = {"bound":prior.controls()[0]["tests"][0]["question"],"scoped":inference_judge.controls()[0]["tests"][0]["question"],
         "clause":prior.load_cases()[0]["question"]}[method]
    rows[2]["tests"][1]["question"] = q+"？"
    with pytest.raises(ValueError):
        bench.validate_controls(rows)


def test_same_inputs_no_answers_and_deterministic_replay():
    requests = []
    def ask(prompt,data,schema):
        requests.append(data)
        labels = tuple(dict(id=r["id"],effect="unclear") for r in reversed(data["review"]))
        return schema.model_validate(dict(labels=labels))

    for job in bench.counterfactuals():
        result = bench.assess(job,SimpleNamespace(ask=ask))
        assert requests[-1]==dict(question=job["question"],products=["测试设备"],
            review=[dict(slot=1,id=i,text=t) for i,t in enumerate(job["lines"],11)])
        assert result["votes"]==["unclear"]*len(job["lines"])
        assert not result["failed"]
        assert result==bench.replay(job,result["votes"])
        assert result["ok"] is (result["observed"]==job["expected"])
        assert not {"expected","lines","question","prompt"} & result.keys()
    assert len(requests)==144


@pytest.mark.parametrize("method",METHODS)
@pytest.mark.parametrize("mode",["duplicate","omit","extra","invalid","unknown","error"])
def test_bad_reply_not_scored_as_rejection(method,mode):
    job = dict(id="fake",lines=["可以开机。","禁止开机。"],method=method,question="能开机吗？",expected="rejected")
    def ask(prompt,data,schema):
        if mode=="error":
            raise ValueError("bad_reply")
        ids = dict(duplicate=[11,11],omit=[11],extra=[11,12,13],invalid=[11,12],unknown=[11,13])[mode]
        return schema.model_validate(dict(labels=tuple(dict(id=i,effect="oops" if mode=="invalid" else "allow") for i in ids)))
    row = bench.assess(job,SimpleNamespace(ask=ask))
    assert row==dict(id="fake",method=method,observed="invalid",votes=[],audit=[],ok=False,failed=True)


@pytest.mark.parametrize("method",METHODS)
def test_reverse_order_by_id(method):
    job = dict(id="fake",lines=["允许启动照明。","禁止启动照明。"],method=method,question="能启动照明吗？",expected="conflict")
    def ask(prompt,data,schema):
        return schema.model_validate(dict(labels=(dict(id=12,effect="block"),dict(id=11,effect="allow"))))
    result = bench.assess(job,SimpleNamespace(ask=ask))
    assert result["votes"]==["allow","block"]
    assert result["observed"]=="conflict"
    assert bench.replay(job,result["votes"])==result


@pytest.mark.parametrize("votes",[[],["unknown"],["allow","block"],"allow",None,["deny"],[True]])
def test_impossible_replay(votes):
    job = next(bench.counterfactuals())
    with pytest.raises(ValueError):
        bench.replay(job,votes)
