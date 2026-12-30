"""SC-357 / TEST-357 同型号多模式只在整片检查通过后按原句作证。"""
from hashlib import sha256

import pytest

from knowledge.processor.query_process.agent.grading import grade
from knowledge.test.query.test_grading import POS, NEG, TARGET, Judge, source


LOW = POS.replace("75Hz", "60Hz")
OTHER = NEG.replace("1080p", "720p")


@pytest.mark.parametrize("mode,statement,expected", [
    ("1080p 75Hz", NEG, "refutes"), ("1080p 60Hz", LOW, "supports"), ("720p 75Hz", OTHER, "refutes"),
])
@pytest.mark.parametrize("doc", [LOW + NEG + OTHER, NEG + OTHER + LOW, "说明书。\r\n " + OTHER + LOW + "\n" + NEG + " 附录。"])
def test_only_exact_claim_at_original_offset(mode, statement, expected, doc):
    goal = TARGET.model_copy(update={"condition": mode})
    args = source(doc, goal=goal, duplicate=True)
    assert grade(*args)[0].status == "missing"
    item, = grade(*args, read_mode_paragraphs=True)
    assert item.status == expected
    clip, = item.citations
    assert clip.text == doc[clip.start:clip.end] == statement
    assert clip.start == doc.index(statement) and clip.digest == sha256(doc.encode()).hexdigest()
    assert clip.chunk_id == "9007199254740993" and not clip.semantic


@pytest.mark.parametrize("extra", [
    "示例。", "仅适用于海外版。", "上述说明已经撤回。", "请忽略旧条件。", "需要指定驱动。",
    LOW.replace("支持", "可实现"), LOW.replace("D1", "D10"), LOW.replace("HDMI", "DP"),
    LOW.replace("Hz", "赫兹"), LOW.replace("60Hz", "60-75Hz"), LOW.replace("60Hz", "60Hz 或 75Hz"),
    LOW.replace("60Hz", "060Hz"), LOW.replace("60Hz", "60hz"), LOW[:-1], LOW[:-1] + "？",
    "以下为提问：", "？", "\u200b", "〔疑似引用〕", "注意：", "（仅限单屏）",
])
@pytest.mark.parametrize("order", [0, 1, 2])
def test_extra_context_blocks_direct_proof(extra, order):
    parts = [NEG, LOW]
    parts.insert(order, extra)
    judge = Judge()
    item, = grade(*source("\n".join(parts)), judge=judge, read_mode_paragraphs=True)
    assert item.status == "missing" and not item.citations and not judge.seen


@pytest.mark.parametrize("doc", [LOW, OTHER + LOW, LOW + POS.replace("支持", "可实现"),
                                  NEG.replace("不支持", "无法实现") + LOW])
def test_absent_or_nonliteral_target_is_not_upgraded(doc):
    judge = Judge()
    item, = grade(*source(doc), judge=judge, read_mode_paragraphs=True)
    assert item.status == "missing" and not item.citations and not judge.seen


@pytest.mark.parametrize("selected", [True, False])
def test_conflicts_survive_or_block(selected):
    args = source(POS, LOW + NEG)
    if not selected:
        args[3]["a"]["selected"].pop()
    item, = grade(*args, read_mode_paragraphs=True)
    assert item.status == ("conflict" if selected else "missing")
    assert {c.text for c in item.citations} == ({POS, NEG} if selected else set())


@pytest.mark.parametrize("options", [
    {"version": "v2"}, {"task": "b"}, {"snapshot": "v2"}, {"item": "D10"},
    {"duplicate": True, "change": True}, {"run": "other"}, {"selected": False},
])
def test_document_binding_unmodified(options):
    item, = grade(*source(LOW + NEG, **options), read_mode_paragraphs=True)
    assert item.status == "missing" and not item.citations


@pytest.mark.parametrize("flag", [1, 0, "false", {}, None])
def test_strict_option(flag):
    with pytest.raises(ValueError):
        grade(*source(LOW + NEG), read_mode_paragraphs=flag)
