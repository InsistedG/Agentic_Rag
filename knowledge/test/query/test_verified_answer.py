"""对抗不可见引用、错条件、越过反证与没有出口的修正。"""
import json

import pytest

from knowledge.processor.query_process.agent.answer import AnswerDraft, compose, review, verify
from knowledge.processor.query_process.agent.context import ContextManager
from knowledge.processor.query_process.agent.grading import grade
from knowledge.test.query.test_grading import source, POS, NEG, TARGET, UNCLEAR, Judge


def sample(*texts, allowance=8000, judge=None):
    grades = grade(*source(*texts), judge=judge)
    manifest = ContextManager("run", deadline=10., clock=lambda: 0.).prepare(grades, allowance=allowance)
    return grades, manifest


@pytest.mark.parametrize(("texts", "conclusion", "phrase"), [
    ((POS,), "yes", "指定条件下可行"), ((NEG,), "no", "指定接法不可行"),
    ((POS, NEG), "conflict", "资料冲突"), ((), "unknown", "尚无法确认"),
])
def test_answer_draft_render(texts, conclusion, phrase):
    """TEST-095 / SC-095 结论与必要前提、精确 ID、冲突原句同时保留。"""
    grades, manifest = sample(*texts)
    draft = compose(grades, manifest)
    assert draft.conclusion == conclusion and verify(draft, grades, manifest)
    result = review(grades, manifest)
    assert result.draft == draft and phrase in result.answer
    assert result.corrections == 0
    for clip in manifest.clips:
        assert clip.text in result.answer and clip.chunk_id in result.answer
        assert clip.ref not in result.answer and clip.key not in result.answer
    assert "D1" in result.answer


@pytest.mark.parametrize("bad", ["item", "condition", "attribute", "status", "goal", "ref",
                                 "duplicate", "missing", "conclusion", "invisible", "tamper"])
def test_answer_draft_invalid(bad):
    """TEST-095 / SC-095 程序逐项核对，连同 Pydantic 的未验证副本也要拒绝。"""
    grades, manifest = sample(NEG)
    draft = compose(grades, manifest)
    c, = draft.claims
    if bad in ("item", "condition", "attribute", "goal"):
        c = c.model_copy(update={"target": c.target.model_copy(update={
            "key" if bad == "goal" else bad: "other"})})
        draft = draft.model_copy(update={"claims": (c,)})
    elif bad == "status":
        draft = draft.model_copy(update={"claims": (c.model_copy(update={"status": "supports"}),)})
    elif bad == "ref":
        draft = draft.model_copy(update={"claims": (c.model_copy(update={"refs": ("alien",)}),)})
    elif bad in ("duplicate", "missing"):
        draft = draft.model_copy(update={"claims": (c, c) if bad == "duplicate" else ()})
    elif bad == "conclusion":
        draft = draft.model_copy(update={"conclusion": "yes"})
    elif bad == "invisible":
        manifest = sample(NEG, allowance=0)[1]
    else:
        manifest = manifest.model_copy(update={"clips": (manifest.clips[0].model_copy(update={"text": POS}),)})
    assert not verify(draft, grades, manifest)
    with pytest.raises(ValueError):
        AnswerDraft.model_validate_json(json.dumps({**draft.model_dump(mode="json"), "free_text": "换个扩展坞"}))


def test_answer_draft_half_conflict():
    """TEST-095 / SC-095 省略一侧时禁止把剩余半侧当成已核验结论。"""
    grades, manifest = sample(POS, NEG)
    _, tiny = sample(POS, NEG, allowance=manifest.units - 1)
    out = review(grades, tiny)
    assert out.draft is None and "尚无法确认" in out.answer
    assert "不可行" not in out.answer and "条件下可行" not in out.answer
    for text in (POS, NEG):
        out = review(*sample(text, allowance=0))
        assert out.draft is None and text not in out.answer


class Writer:
    def __init__(self, *answers):
        self.calls = []
        self.answers = iter(answers)

    def ask(self, task, data, schema):
        self.calls.append(data)
        result = next(self.answers)
        if isinstance(result, Exception):
            raise result
        return result


@pytest.mark.parametrize("repair", ["fixed", "still_bad", "timeout", "truncated"])
def test_answer_repair_once(repair):
    """TEST-096 / SC-096 草稿只能修一次，修后整稿复查。失败不得露出残稿。"""
    grades, manifest = sample(NEG)
    good = compose(grades, manifest)
    bad = good.model_copy(update={"conclusion": "yes"})
    writer = Writer(bad, {"fixed": good, "still_bad": bad, "timeout": TimeoutError("SECRET"),
                          "truncated": ValueError("SECRET")}[repair])
    result = review(grades, manifest, writer=writer)
    assert result.corrections == 1 and len(writer.calls) == 2
    assert writer.calls[0]["evidence"] == manifest.payload == writer.calls[1]["evidence"]
    assert "SECRET" not in result.answer and "条件下可行" not in result.answer
    if repair == "fixed":
        assert result.draft == good and "不可行" in result.answer
    else:
        assert result.draft is None and NEG not in result.answer


@pytest.mark.parametrize("mode", ["ok", "reject", "timeout", "wrong_ref", "absent"])
def test_answer_repair_verifier(mode):
    """TEST-096 / SC-096 语义引用需独立复核，验证器超时不能退回未核验草稿。"""
    grades, manifest = sample(UNCLEAR, judge=Judge())
    calls = []
    class Verifier:
        def ask(self, task, data, schema):
            calls.append(data)
            if mode == "timeout":
                raise TimeoutError
            return schema(ref="wrong" if mode == "wrong_ref" else data["ref"], supported=mode != "reject")
    model = None if mode == "absent" else Verifier()
    result = review(grades, manifest, verifier=model)
    assert (result.draft is not None) is (mode == "ok")
    assert (UNCLEAR in result.answer) is (mode == "ok")
    assert len(calls) == (0 if model is None else 1)
    review(*sample(NEG), verifier=model)
    assert len(calls) == (0 if model is None else 1)


@pytest.mark.parametrize("other", ["supports", "refutes", "conflict", "missing"])
def test_answer_draft_decisive(other):
    """TEST-095 / SC-095 有独立可见反证时省略其余放不下的项，不能暴露半侧冲突。"""
    view = ContextManager("run", deadline=10., clock=lambda: 0.)
    decisive, = grade(*source(NEG))
    extra = TARGET.model_copy(update={"key": "also", "item": "D2"})
    sentences = {"supports": [POS], "refutes": [NEG], "conflict": [POS, NEG], "missing": []}[other]
    second, = grade(*source("附录。", *(s.replace("D1", "D2") for s in sentences),
                            item="D2", goal=extra))
    grades = (decisive, second)
    # 仅保留一个独立反证，冲突场景额外保留一半，不能据此断言 D2。
    shown = (*decisive.citations, *(second.citations[:1] if other == "conflict" else ()))
    manifest = view.prepare(grades, allowance=8192).model_copy(update={
        "clips": shown, "omitted": tuple(c.ref for c in second.citations if c not in shown)})
    out = review(grades, manifest)
    assert out.draft and out.draft.conclusion == "no" and "不可行" in out.answer
    assert verify(out.draft, grades, manifest)
    assert NEG in out.answer and "D2" in out.answer
    assert not any(c.text in out.answer or c.chunk_id in out.answer for c in second.citations)
    assert out.draft.claims[1].refs == ()
    if other == "missing":
        assert "未找到" in out.answer and "省略" not in out.answer
    else:
        assert "省略" in out.answer and "未找到" not in out.answer
    assert not verify(out.draft.model_copy(update={"conclusion": "yes"}), grades, manifest)


@pytest.mark.parametrize("failure", ["reject", "wrong_ref", "timeout", "error"])
def test_answer_repair_repeat(failure):
    """TEST-132 / SC-132 独立复核失败后不能通过重送相同草稿获取肯定。"""
    grades, manifest = sample(UNCLEAR, judge=Judge())
    good = compose(grades, manifest)
    writer = Writer(good, good)
    calls = []

    class Flip:
        def ask(self, task, data, schema):
            calls.append(data)
            if len(calls) == 1:
                if failure == "timeout":
                    raise TimeoutError
                if failure == "error":
                    raise RuntimeError
                return schema(ref="wrong" if failure == "wrong_ref" else data["ref"],
                              supported=failure == "wrong_ref")
            return schema(ref=data["ref"], supported=True)

    result = review(grades, manifest, writer=writer, verifier=Flip())
    assert not result.draft and UNCLEAR not in result.answer
    assert result.corrections == 0 and len(calls) == len(writer.calls) == 1


@pytest.mark.parametrize("change", ["visible", "reverse", "repeat", "replace", "omit", "cross", "swap_claims"])
def test_b1_writer_visible(isolated, monkeypatch, change):
    """TEST-145 / SC-145 完整经过模型消息边界，只能重排同一目标的全部引用。"""
    from types import SimpleNamespace

    from knowledge.processor.query_process.agent.service import DecisionService
    from knowledge.test.query.agent_samples import SamplePlanner
    from knowledge.test.query.decision_samples import DecisionLab, chain
    from knowledge.test.query.test_agent_tools import run

    lab = DecisionLab()
    lab.install(monkeypatch)
    sent = []

    class VisibleWriter:
        def invoke(self, messages):
            data = json.loads(messages[-1].content)
            sent.append(data)
            claims = []
            for goal in data["goals"]:
                clips = [c for c in data["evidence"] if c["goal"] == goal["key"]]
                signs = {c["polarity"] for c in clips}
                claims.append({"target": goal, "status": "conflict" if len(signs) > 1 else signs.pop(),
                               "refs": [c["ref"] for c in clips]})
            pair = claims[1]["refs"]
            if change == "reverse":
                pair.reverse()
            elif change == "repeat":
                pair.append(pair[0])
            elif change == "replace":
                pair[1] = pair[0]
            elif change == "omit":
                pair.pop()
            elif change == "cross":
                other = claims[0]["refs"]
                other[0], pair[0] = pair[0], other[0]
            elif change == "swap_claims":
                claims.reverse()
            body = {"conclusion": "conflict", "claims": claims}
            return SimpleNamespace(content=json.dumps(body, ensure_ascii=False),
                                   response_metadata={"finish_reason": "stop"})

    baseline = DecisionService(run(), SamplePlanner()).respond(chain("D5"))
    result = DecisionService(run(), SamplePlanner(), writer=VisibleWriter()).respond(chain("D5"))
    evidence = [c for c in sent[0]["evidence"] if c["goal"] == "g2"]
    assert [c["polarity"] for c in evidence] == ["refutes", "supports"]
    assert not result.eligible
    if change in ("visible", "reverse"):
        assert baseline.code == result.code == "conflict"
        assert result.text == baseline.text and len(result.citations) == 5
        assert all(c["text"] in result.text and c["chunk_id"] in result.text for c in evidence)
        assert result.corrections == 0 and len(sent) == 1
    else:
        assert result.code == "unknown" and not result.citations and "原片" not in result.text
        assert result.corrections == 1 and [d["revision"] for d in sent] == [0, 1]


def test_b1_writer_permutations():
    """TEST-145 / SC-145 同方向的多片也能任意排列，核验和最终展示采用原有顺序。"""
    from itertools import permutations

    grades, manifest = sample(POS, POS, POS)
    canonical = compose(grades, manifest)
    original = review(grades, manifest)
    claim, = canonical.claims
    assert len(set(claim.refs)) == 3
    for refs in permutations(claim.refs):
        changed = claim.model_copy(update={"refs": refs})
        draft = canonical.model_copy(update={"claims": (changed,)})
        assert verify(draft, grades, manifest)
        assert review(grades, manifest, writer=Writer(draft)) == original


@pytest.mark.parametrize("failure", ["reject", "wrong_ref", "timeout"])
def test_b1_writer_denied(failure):
    """TEST-145 / SC-145 改变排列不能让独立语义否决触发第二次写作或复核。"""
    grades, manifest = sample(UNCLEAR, POS, judge=Judge())
    canonical = compose(grades, manifest)
    claim, = canonical.claims
    assert len(claim.refs) == 2
    reversed_claim = claim.model_copy(update={"refs": claim.refs[::-1]})
    draft = canonical.model_copy(update={"claims": (reversed_claim,)})
    writer = Writer(draft, canonical)
    seen = []

    class Verifier:
        def ask(self, task, data, schema):
            seen.append(data)
            if len(seen) > 1:
                return schema(ref=data["ref"], supported=True)
            if failure == "timeout":
                raise TimeoutError
            return schema(ref="alien" if failure == "wrong_ref" else data["ref"],
                          supported=failure != "reject")

    result = review(grades, manifest, writer=writer, verifier=Verifier())
    assert result.draft is None and UNCLEAR not in result.answer and POS not in result.answer
    assert len(seen) == len(writer.calls) == 1 and result.corrections == 0


def test_b1_writer_duplicate_source():
    """TEST-145 / SC-145 上游误传完全相同的回执时，草稿与其相同也不能重复引用。"""
    grades, manifest = sample(POS)
    proof, = grades[0].citations
    repeated = (grades[0].model_copy(update={"citations": (proof, proof)}),)
    forged = compose(repeated, manifest)
    assert not verify(forged, repeated, manifest)
    assert review(repeated, manifest, writer=Writer(forged, forged)).draft is None
