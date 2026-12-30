"""SC-384 / TEST-384 完整公开引用的 UTF-8 序列化开销。"""
from hashlib import sha256
import json

import pytest

from knowledge.processor.query_process.agent.answer import review
from knowledge.processor.query_process.agent.context import ContextManager
from knowledge.test.query.test_grading import NEG, POS, TARGET, grade, source


def encoded(value):
    return json.dumps(value, ensure_ascii=False).encode("utf8")


def view(grades, limit):
    manager = ContextManager("run", deadline=5., clock=lambda: 0.)
    manifest = manager.prepare(grades, allowance=limit)
    assert manifest.units == (len(encoded(manifest.payload)) if manifest.clips else 0)
    assert manifest.units <= limit
    return manifest


def pair(n):
    other = TARGET.model_copy(update={"key": "also", "item": "D2"})
    return (grade(*source(POS, "附录。" * n + POS)) +
            grade(*source(POS.replace("D1", "D2"), goal=other, item="D2")))


def test_two_required_targets_at_exact_limit():
    missed = []
    for n in range(1, 129):
        grades = pair(n)
        assert sum(min(len(encoded([c.public()])) for c in g.citations) for g in grades) == 636
        manifest = view(grades, 636)
        answer = review(grades, manifest)
        if not answer.draft or answer.draft.conclusion != "yes":
            missed.append(n)
        else:
            assert manifest.units == 636 and {c.goal for c in manifest.clips} == {"dock", "also"}
            assert len(manifest.omitted) == 1 and answer.answer.count(" · 原片 ") == 2
    assert not missed, (len(missed), missed[:5])


def test_full_byte_output_frozen():
    full = []
    for n in range(1, 129):
        grades = pair(n)
        manifest = view(grades, 16384)
        assert len(manifest.clips) == 3 and not manifest.omitted
        full.append([manifest.payload, review(grades, manifest).answer])
    # 7.78 的完整有序公开清单和最终正文。不得用重排完整清单的办法优化截断。
    assert sha256(encoded(full)).hexdigest() == "6ae6391acc029efbfb743cc2a87e7cfbcbf116b39ff43143de2c1751dd20cad6"


# SC-385 / TEST-385 缺一个字节不扩大窗口，保留原有否决与核验规则。
def test_one_byte_short():
    for n in range(1, 129):
        grades = pair(n)
        manifest = view(grades, 635)
        assert manifest.omitted and len(manifest.clips) == 1
        answer = review(grades, manifest)
        assert not answer.draft and "原片" not in answer.answer


@pytest.mark.parametrize("n", [6, 10, 12, 31, 127])
@pytest.mark.parametrize("reverse", [False, True])
def test_source_permutations_and_omitted_identity(n, reverse):
    grades = pair(n)
    if reverse:
        grades = tuple(g.model_copy(update={"citations": g.citations[::-1]}) for g in grades[::-1])
    now = [0.]
    manager = ContextManager("run", deadline=5., clock=lambda: now[0])
    manifest = manager.prepare(grades, allowance=636)
    assert manifest == view(pair(n), 636)
    omitted, = manifest.omitted
    assert manager.recall(omitted, "other") is None
    assert manager.recall(omitted, "run").start == 3 * n
    assert all(c.start == 0 for c in manifest.clips)
    assert omitted not in str(manifest.payload)
    now[0] = 5.
    assert manager.recall(omitted, "run") is None


@pytest.mark.parametrize("n", [6, 12, 30, 80, 126])
def test_protect_conflict_and_independent_veto(n):
    conflict, = grade(*source("附录。" * n + POS, NEG, POS, "附录。" * n + NEG))
    assert conflict.status == "conflict" and len(conflict.citations) == 4
    both = view((conflict,), 638)
    assert [c.text for c in both.clips] == [NEG, POS]
    assert review((conflict,), both).draft.conclusion == "conflict"
    half = view((conflict,), 637)
    assert [c.text for c in half.clips] == [NEG]
    assert review((conflict,), half).draft is None
    other = TARGET.model_copy(update={"key": "also", "item": "D2"})
    veto, = grade(*source(NEG.replace("D1", "D2"), goal=other, item="D2"))
    for grades in ((veto, conflict), (conflict, veto)):
        single = view(grades, 320)
        assert single.clips == veto.citations
        assert review(grades, single).draft.conclusion == "no"
        assert "D1 · 原片" not in review(grades, single).answer


@pytest.mark.parametrize("budget", [0, 636, 16384])
def test_scope_is_validated_even_for_dropped_clips(budget):
    first, second = pair(6)
    foreign = first.citations[1].model_copy(update={"key": '["foreign","x"]'})
    bad = first.model_copy(update={"citations": (*first.citations, foreign)})
    with pytest.raises(ValueError, match="invalid_scope"):
        view((second, bad), budget)
