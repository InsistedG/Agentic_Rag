"""SPEC-135 · 显示模式中的 @ 只参与反向异议检查。"""
from functools import partial
from hashlib import sha256

import pytest

from knowledge.processor.query_process.agent.grading import grade
from knowledge.test.query.decision_samples import chain
from knowledge.test.query.test_grading import Judge, NEG, POS, TARGET, source
from knowledge.test.query.test_manual_dissent import _check
from knowledge.test.query.test_manual_table_dissent import _split_table


@pytest.mark.parametrize("goal", chain().goals, ids=lambda g: g.item)
@pytest.mark.parametrize("visible", [True, False])
@pytest.mark.parametrize("positive", [True, False])
@pytest.mark.parametrize("mode,notation", [
    ("1080p 75Hz", "1080p@75Hz"), ("1080p 75Hz", "1080P ＠ 75 赫兹"),
    ("720p 60Hz", "720p @60 HZ"), ("2160p 120Hz", "2160P＠120hz"),
])
def test_same_mode_opposite(goal, visible, positive, mode, notation):
    """TEST-435 / SC-435 · 四个角色、两向异议及跨轮重复，不能错认作独立引用。"""
    current = goal.model_copy(update={"condition": mode})
    rows = partial(source, item=current.item, goal=current, duplicate=True)
    first, other = ("支持", "不支持") if positive else ("不支持", "支持")
    literal = f"{goal.item} 在 {mode} 下{first} {goal.attribute}。"
    note = f"{goal.item} 在 {notation} 下{other} {goal.attribute}。"
    _check(rows, literal, note, visible, "missing")


@pytest.mark.parametrize("literal,status", [(POS, "supports"), (NEG, "refutes")])
def test_exact_clip_and_conflict(literal, status):
    """TEST-435 / SC-435 · 原文与原片完整保留，异写不能替换可直接证明的原句。"""
    variant = literal.replace("p ", "p＠")
    text = "说明书。\n  " + literal + "\n附录。"
    judge = Judge()
    row, = grade(*source(text, variant), judge=judge)
    assert row.status == status
    clip, = row.citations
    assert text[clip.start:clip.end] == literal == clip.text
    assert clip.digest == sha256(text.encode()).hexdigest()
    both, = grade(*source(POS, NEG, variant), judge=judge)
    assert both.status == "conflict" and {c.text for c in both.citations} == {POS, NEG}
    assert not judge.seen


@pytest.mark.parametrize("visible", [True, False])
@pytest.mark.parametrize("separator", ["@", "＠"])
@pytest.mark.parametrize("note", [
    "D1 在 1080p@75 Hz 下不支持 HDMI 与 VGA 同时输出。",
    "在 1080P @ 75 赫兹 模式下，D1 的 VGA 口和 HDMI 口不能同时工作。",
    "D1 在 1080p@75Hz 下，HDMI 与 VGA 只能二选一。",
])
def test_real_table_notice(visible, separator, note):
    """TEST-436 / SC-436 · 用实际表格切片器核对首行及撤回范围。"""
    notice = note.replace("@", separator)
    _check(source, POS, _split_table([("注意", notice)], caption="设备参数"), visible, "missing")
    _check(source, POS, _split_table([("注意", notice)], caption="示例"), visible, "supports")
    _check(source, POS, _split_table([("注意", notice), ("备注", "上述说明已撤回。")]),
           visible, "supports")


@pytest.mark.parametrize("visible", [True, False])
@pytest.mark.parametrize("change", [
    ("D1", "D10"), ("D1", "D2"), ("1080p", "720p"), ("75Hz", "175Hz"),
    ("75Hz", "075Hz"), ("75Hz", "75kHz"), ("75Hz", "７５Hz"), ("75Hz", "75.0Hz"),
    ("1080p", "1 080p"), ("75Hz", "7 5Hz"), ("75Hz", "75 H Z"), ("75Hz", "75赫 兹"),
    ("75Hz", "60Hz 或 75Hz"), ("@", "@@"), ("@", "＠ @"), ("@", "/"), ("@", "#"),
    ("@", "至"), ("p@", "@p"), ("VGA", "DP"), ("同时输出", "同时输入"),
    ("。", "吗？"), ("。", "，仅限海外版。"), ("D1", "以下示例。D1"), ("。", "。上述结论已撤回。"),
])
def test_out_of_scope(visible, change):
    """TEST-436 / SC-436 · 分隔符不能让不同数值、破损数字、单位或限定跨过边界。"""
    extra = NEG.replace("p ", "p@").replace(*change)
    _check(source, POS, extra, visible, "supports")


@pytest.mark.parametrize("attribute,condition", [
    ("供电", "1080p 75Hz"), ("接口", "1080p 75Hz"),
    (TARGET.attribute, "1080p 75kHz"), (TARGET.attribute, "1080p 75Hz 海外版"),
])
def test_non_display_target(attribute, condition):
    actual = TARGET.model_copy(update={"attribute": attribute, "condition": condition})
    rows = partial(source, goal=actual)
    literal = f"D1 在 {condition} 下支持 {attribute}。"
    note = literal.replace("p ", "p＠").replace("支持", "不支持")
    _check(rows, literal, note, True, "supports")


def test_same_snapshot_different_edition():
    from knowledge.test.query.test_evidence_pool import local, result
    from knowledge.processor.query_process.retrieval.evidence import build_pool

    intent, plan, _, _, req = source(POS)
    other = NEG.replace("p ", "p@")
    docs = [local(301, POS, item_name="D1", snapshot="v1", version="rev1"),
            local(302, other, item_name="D1", snapshot="v1", version="rev2")]
    pool = build_pool(req, [result("embedding", *docs, task="a")])
    rank = {"a": {"selected": list(pool.evidence)}}
    current, = grade(intent, plan, pool, rank, req, versions={"D1": "rev1"})
    assert current.status == "supports" and [x.chunk_id for x in current.citations] == ["301"]
    other_only, = grade(intent, plan, pool, rank, req, versions={"D1": "rev2"})
    assert other_only.status == "missing" and not other_only.citations


@pytest.mark.parametrize("note,expected", [
    ("D 1 在 1080p@75Hz 下不支持 HDMI 与 VGA 同时输出。", "supports"),
    ("在 1080p＠75Hz 下，D 1 不支持 HDMI 与 VGA 同时输出。", "supports"),
    ("在 1080p＠75Hz 下，D1 不支持 HDMI 与 VGA 同时输出。", "missing"),
    ("D1 在 1080 P　＠　75 赫兹 模式下，不支持 HDMI 与 VGA 同时输出。", "missing"),
    ("D1 在 1080p@75Hz 下不支持 HDMI 与 VGA 同时输出。上述说明已经撤销。", "supports"),
    ("D1 在 1080p@75Hz 下不支持 HDMI 与 VGA 同时输出吗？", "supports"),
    ("D1 在 1080p@75Hz 下不支持 HDMI 与 VGA 同时输出。D1 在 1080p@60Hz 下支持 HDMI 与 VGA 同时输出。", "missing"),
])
def test_raw_boundaries(note, expected):
    """TEST-436 / SC-436 · 分隔符前后，型号必须连续。"""
    _check(source, POS, note, True, expected)
