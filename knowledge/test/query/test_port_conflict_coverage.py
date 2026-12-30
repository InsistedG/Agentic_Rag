"""SPEC-144 · 按可见清单序列化成本核对接口数量冲突。"""
from hashlib import sha256
from itertools import combinations, permutations
from random import Random

import pytest

from knowledge.processor.query_process.agent.context import ContextManager
from knowledge.test.query.test_context_byte_coverage import encoded, review, view
from knowledge.test.query.test_grading import NEG, PORT_GOAL, grade, port_source, source


_ONE = "A1 有1个 HDMI 接口。"
_TWO = "A1 有两个 HDMI 接口。"
_FULL = "2d2afa3368a2336b6d9331ba540b806a3336ef11e5f8e57b2fba7ce9e60cb6b0"


def _cost(*clips):
    return len(encoded([c.public() for c in clips]))


@pytest.mark.parametrize("reverse", [True, False])
def test_equal_support_is_not_the_only_variant(reverse):
    """SC-462 / TEST-462 · 两条相同数量的短引文不能挤出另一项数量。"""
    g, = grade(*port_source(_ONE, _ONE, _TWO))
    if reverse:
        g = g.model_copy(update={"citations": g.citations[::-1]})
    assert g.status == "conflict" and {c.polarity for c in g.citations} == {"supports"}
    shown = view((g,), 578)
    assert {c.text for c in shown.clips} == {_ONE, _TWO}
    assert shown.units == 578 and len(shown.omitted) == 1
    answer = review((g,), shown)
    assert answer.draft and answer.draft.conclusion == "conflict"
    assert answer.answer.count(" · 原片 ") == 2
    assert review((g,), view((g,), 577)).draft is None


@pytest.mark.parametrize("variants", [
    ((_ONE, "A1 有一个 HDMI 接口。"), (_TWO, "A1 有2个 HDMI 接口。")),
    (("A1 有2个 DP 接口。", "A1 有两个 DP 接口。"), (_TWO,)),
    (("A1 有1个 DP 接口和2个 VGA 接口。", "A1 有两个 VGA 接口和一个 DP 接口。"),
     ("A1 有一个 DP 接口和两个 HDMI 接口。",)),
    ((_ONE,), (_TWO,), ("A1 有三个 USB-A 接口。",)),
])
def test_minimum_proof_by_enumeration(variants):
    """SC-462 / TEST-462 · 独立标注等价类，枚举成本，覆盖同总数不同类型及三种主张。"""
    labels = {line: k for k, group in enumerate(variants) for line in group}
    for extra in (0, 4, 36, 127):
        entries = [*labels, "附录。" * extra + variants[0][0]]
        g, = grade(*port_source(*entries))
        assert g.status == "conflict"
        cost = min(_cost(a, b) for a, b in combinations(g.citations, 2)
                   if labels[a.text] != labels[b.text])
        reference = view((g,), cost)
        assert reference.units == cost and len({labels[c.text] for c in reference.clips}) == 2
        assert review((g,), reference).draft.conclusion == "conflict"
        assert review((g,), view((g,), cost - 1)).draft is None
        for order in permutations(g.citations):
            shuffled = g.model_copy(update={"citations": order})
            assert view((shuffled,), cost) == reference


def test_full_output_keeps_history():
    """SC-463 / TEST-463 · 在上版核验的 64 组完整输入和有序输出，不为截断重排足量窗口。"""
    rows = []
    for n in range(1, 65):
        grades = grade(*port_source(_ONE, "附录。" * n + _ONE, _TWO, "A1 有一个 HDMI 接口。"))
        manifest = view(grades, 16384)
        assert not manifest.omitted and view(grades, manifest.units) == manifest
        rows.append([manifest.payload, review(grades, manifest).answer, manifest.units])
    assert sha256(encoded(rows)).hexdigest() == _FULL


@pytest.mark.parametrize("second_conflict", [True, False])
def test_independent_targets(second_conflict):
    """SC-463 / TEST-463 · 各商品各自覆盖两种主张或一条必要陈述。"""
    g, = grade(*port_source(_ONE, _ONE, _TWO, "A1 有三个 HDMI 接口。"))
    other = PORT_GOAL.model_copy(update={"key": "other", "item": "B2"})
    texts = ["B2 有1个 VGA 接口。"] * 2
    if second_conflict:
        texts.append("B2 有2个 USB-A 接口。")
    h, = grade(*source(*texts, goal=other, item="B2"))
    required = [g.citations[0], g.citations[2], h.citations[0]]
    if second_conflict:
        required.append(h.citations[2])
    limit = _cost(*required)
    for grades in ((g, h), (h, g)):
        shown = view(grades, limit)
        assert {c.text for c in shown.clips} == {c.text for c in required}
        assert review(grades, shown).draft.conclusion == "conflict"
        assert review(grades, view(grades, limit - 1)).draft is None


def test_offload_veto_and_scope():
    """SC-463 / TEST-463 · 独立反证先于接口冲突，省略不使错误域的原片可见。"""
    g, = grade(*port_source(_ONE, _ONE, _TWO))
    veto, = grade(*source(NEG))
    now = [1.]
    window = ContextManager("run", deadline=2., clock=lambda: now[0])
    only = window.prepare((g, veto), allowance=_cost(*veto.citations))
    assert only.clips == veto.citations and len(only.omitted) == 3
    assert review((g, veto), only).draft.conclusion == "no"
    shown = window.prepare((g,), allowance=578)
    omitted, = shown.omitted
    assert window.recall(omitted, "other") is None
    hidden = window.recall(omitted, "run")
    assert hidden.text == _ONE and hidden not in shown.clips and omitted not in str(shown.payload)
    now[0] = 2.
    assert window.recall(omitted, "run") is None
    invalid = g.citations[0].model_copy(update={"key": '["other","x"]'})
    with pytest.raises(ValueError, match="invalid_scope"):
        view((g.model_copy(update={"citations": (*g.citations, invalid)}),), 0)


def test_port_conflict_exact_cost_matrix():
    """SC-463 / TEST-463 · 分组标签由生成器提供，枚举与生产排序互相独立。"""
    rng = Random(7104)
    forms = ("1个 HDMI 接口", "2个 HDMI 接口", "2个 USB-A 接口", "1个 VGA 接口和1个 DP 接口")
    missed = []
    total_clips = 0
    for case in range(512):
        grades = []
        minimum = needed = 0
        for slot, name in enumerate(("A1", "B2")[:1 + case % 2]):
            choices = rng.sample(range(len(forms)), rng.randint(1 if slot else 2, 4))
            values = choices + [choices[0]] * rng.randint(1, 3) + [rng.choice(choices)]
            rng.shuffle(values)
            labels, lines = {}, []
            for index in values:
                text = forms[index]
                if rng.random() > .4:
                    text = text.replace("2个", rng.choice(["两个", "二个"])).replace("1个", "一个")
                if rng.random() > .5:
                    text = "和".join(reversed(text.split("和")))
                statement = f"{name} 有{text}。"
                labels[statement] = index
                lines.append("附录。" * rng.choice([0, 1, 7, 31, 80]) + statement)
            goal = PORT_GOAL.model_copy(update={"key": f"g{slot}", "item": name})
            g, = grade(*source(*lines, goal=goal, item=name))
            width = min(2, len(choices))
            assert len(g.citations) == len(lines)
            assert g.status == ("conflict" if width == 2 else "supports")
            needed += width
            minimum += min(_cost(*clips) for clips in combinations(g.citations, width)
                           if len({labels[c.text] for c in clips}) == width)
            grades.append(g)
        total_clips += needed
        shown = view(grades, minimum)
        answer = review(grades, shown)
        if not answer.draft or answer.draft.conclusion != "conflict":
            missed.append(case)
        else:
            assert shown.units == minimum and len(shown.clips) == needed
        shuffled = [g.model_copy(update={"citations": g.citations[::-1]}) for g in grades[::-1]]
        assert shown == view(shuffled, minimum)
        assert review(grades, view(grades, minimum - 1)).draft is None
        full = view(grades, 16384)
        assert not full.omitted and review(grades, full).draft.conclusion == "conflict"
    assert total_clips == 1475
    assert not missed, (len(missed), missed[:5])
