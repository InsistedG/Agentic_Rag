"""SPEC-153 · 新事实不得重复历史片号，逐槽方向不能相互抵消。"""
from copy import deepcopy

import pytest

from knowledge.evaluation import constraint_benchmark as old
from knowledge.evaluation import inference_cases as subject
from knowledge.test.query.test_constraint_benchmark import mixed

pytestmark = pytest.mark.usefixtures("isolated")


def test_historical_reuse():
    """TEST-523 / SC-523 · 已揭晓的原题必须不能作为本次新事实。"""
    with pytest.raises(ValueError):
        subject.validate(old.load_cases())


def test_rotation():
    """TEST-523 / SC-523 · 新两轮要比较真实默认、上个语义候选和独立条件候选。"""
    order = list(subject.schedule([dict(id="R01"),dict(id="R02")], 2))
    assert [m for _,m,_ in order] == ["agent","semantic","scoped","semantic","scoped","agent",
                                        "scoped","semantic","agent","agent","scoped","semantic"]


def test_conflicting_support():
    """TEST-523 / SC-523 · 已命中目标时不能忽略同一款的反向发布。"""
    case,docs,answer = mixed()
    answer["sources"].append({**answer["sources"][1], "polarity":"supports"})
    result = subject.score(case,docs,answer,"scoped")
    assert not result["ok"] and result["gold_hits"] == 1


@pytest.mark.parametrize("field,value", [
    ("id","R02"),("items",[]),("items",["unregistered"]),("expected","facts"),
    ("gold",[123,234]),("gold",["012","012"]),("gold",["१२३","123"]),
    ("directions",["supports","supports"]),("directions",["refutes","false"]),
    ("question",""),("reference"," "),("phrases",["短","短"]),("unexpected",True),
])
def test_invalid_split(field,value):
    """TEST-523 / SC-523 · 题型、编号、方向与片号校验。"""
    group = subject.load_cases()
    group[0][field] = value
    with pytest.raises(ValueError):
        subject.validate(group)


@pytest.mark.parametrize("kind", ["source","dev","old","near","same","overlap","reused_target"])
def test_exposure(kind):
    """TEST-523 / SC-523 · 不得将近重复问题、旧片、已用商品或模板作为增量收益。"""
    cases = subject.load_cases()
    if kind=="source":
        cases[1]["gold"] = [next(iter(subject.exposed()))]
    if kind=="dev":
        cases[1]["items"] = [subject.development()[1]["items"][0]]
    if kind=="old":
        cases[1]["question"] = old.base.load_cases()[3]["question"]
    if kind=="near":
        cases[1]["question"] = "请问" + cases[0]["question"] + "？"
    if kind=="same":
        cases[1]["question"] = cases[0]["question"]
    if kind=="overlap":
        cases[1]["phrases"] = [cases[0]["phrases"][1]]
    if kind=="reused_target":
        cases[1]["gold"] = [cases[0]["gold"][1]]
    with pytest.raises(ValueError):
        subject.validate(cases)


def test_digest_schedule():
    """TEST-523 / SC-523 · 三版两轮顺序与完整文件校验。"""
    with pytest.raises(ValueError):
        subject.load_cases(subject.SOURCE.read_bytes()+b" ")
    group = subject.load_cases()
    plan = [(c["id"],m,r) for c,m,r in subject.schedule(group)]
    assert len(plan) == len(set(plan)) == 120
    assert len(list(subject.schedule(subject.development(),1))) == 20
    assert len(subject.exposed()) == 70
    assert sum(len(c["gold"]) for c in group)==18
    for i in range(0,60,3):
        assert [p[:2] for p in plan[i:i+3]] == [p[:2] for p in reversed(plan[60+i:63+i])]
