"""SPEC-138 · 全称显示条款只用于阻止指定模式下的单侧结论。"""
from functools import partial

import pytest

from knowledge.processor.query_process.agent.grading import grade
from knowledge.test.query.decision_samples import chain
from knowledge.processor.query_process.retrieval.evidence import build_pool
from knowledge.test.query.test_evidence_pool import local, result
from knowledge.test.query.test_grading import Judge, NEG, POS, TARGET, source
from knowledge.test.query.test_manual_dissent import _check
from knowledge.test.query.test_manual_table_dissent import _split_table


@pytest.mark.parametrize("goal", chain().goals, ids=lambda g: g.item)
@pytest.mark.parametrize("visible", [True, False])
@pytest.mark.parametrize("positive", [True, False])
@pytest.mark.parametrize("mode,template", [
    ("1080p 75Hz", "{item} 在所有显示模式下{verb} {attribute}。"),
    ("720p 60Hz", "在任何分辨率和刷新率下，{item} 均{verb} {attribute}。"),
    ("2160p 120Hz", "提示：{item} 在任意显示模式下，都{verb} {attribute}。"),
])
def test_explicit_scope(goal, visible, positive, mode, template):
    """TEST-444 / SC-444 · 已选或落选，首轮与补查命中同一原片，四角色双向核对。"""
    current = goal.model_copy(update={"condition": mode})
    rows = partial(source, goal=current, item=goal.item, duplicate=True)
    first, other = ("支持", "不支持") if positive else ("不支持", "支持")
    literal = f"{goal.item} 在 {mode} 下{first} {goal.attribute}。"
    extra = template.format(item=goal.item, attribute=goal.attribute, verb=other)
    _check(rows, literal, extra, visible, "missing")


@pytest.mark.parametrize("literal,verb", [(POS, "不能"), (NEG, "可以")])
@pytest.mark.parametrize("template", [
    "D1 在所有显示模式下 HDMI 和 VGA {verb}同时工作。",
    "在任意分辨率与刷新率下，D1 的 VGA 口和 HDMI 口均{verb}同时使用。",
    "D1 在任何显示模式下都{verb}同时输出 HDMI 与 VGA。",
])
def test_dock_claim_order(literal, verb, template):
    """TEST-444 / SC-444 · 端口、动词与原片顺序不决定优先级。"""
    note = template.format(verb=verb)
    _check(source, literal, note, True, "missing")
    assert grade(*source(note, literal))[0].status == "missing"


_NOTE = "D1 在所有显示模式下 HDMI 和 VGA 不能同时工作。"


@pytest.mark.parametrize("visible", [True, False])
def test_markdown_table(visible):
    """TEST-445 / SC-445 · 真实分块器保留标题、全称互斥、示例与撤回的适用边界。"""
    rows = [("注意", "在所有显示模式下，D1 的 HDMI 口与 VGA 口只能二选一。")]
    _check(source, POS, _split_table(rows, caption="连接限制"), visible, "missing")
    _check(source, POS, _split_table(rows, caption="示例"), visible, "supports")
    _check(source, POS, _split_table(rows + [("备注", "上述说明已撤回。")]), visible, "supports")


@pytest.mark.parametrize("visible", [True, False])
@pytest.mark.parametrize("old,new", [
    ("在所有显示模式下", ""), ("所有显示模式", "所有分辨率"), ("所有显示模式", "所有刷新率"),
    ("所有显示模式", "部分显示模式"), ("所有显示模式", "海外版所有显示模式"),
    ("所有显示模式", "任何分辨率或刷新率"), ("所有显示模式", "1080p 60Hz"),
    ("D1", "D10"), ("D1", "D2"), ("D1", "D 1"), ("D1", "D\n1"),
    ("D1 在所有显示模式下", "在所有显示模式下，D 1 的"),
    ("HDMI", "DP"), ("工作", "输入"), ("同时", "分别"), ("不能", "可以"),
    ("。", "，仅限海外版。"), ("。", "（固件 V2）。"), ("。", "吗？"),
    ("。", "。上述结论已经作废。"), ("D1", "以下示例。D1"), ("D1", "假设：D1"),
])
def test_no_scope_inference(visible, old, new):
    """TEST-445 / SC-445 · 断开的型号、不同设备、条件、动作及例外均不应泛化。"""
    _check(source, POS, _NOTE.replace(old, new), visible, "supports")


@pytest.mark.parametrize("scope", ["version", "snapshot", "item", "title", "matched"])
def test_source_boundary(scope):
    """TEST-445 / SC-445 · 包含相同设备原文但来源不适用时保留合格引文及坐标。"""
    intent, plan, _, _, request = source(POS)
    own = dict(item_name="D1", version="rev1", snapshot=request.snapshot)
    other = {"version": dict(version="rev2"), "snapshot": dict(snapshot="v2"),
             "item": dict(item_name="D2"), "title": dict(title="错误示例"), "matched": {}}[scope]
    text = "说明书。\n  " + POS
    docs = local(1, text, **own), local(2, _NOTE, **(own | other))
    pool = build_pool(request, [result("embedding", *docs, task="a")])
    ranking = {"a": {"selected": list(pool.evidence)}}
    row, = grade(intent, plan, pool, ranking, request, versions={"D1": "rev1"})
    if scope == "matched":
        assert row.status == "missing" and not row.citations
    else:
        assert row.status == "supports"
        clip, = row.citations
        assert clip.chunk_id == "1" and clip.text == text[clip.start:clip.end] == POS


def test_specific_conflict_and_non_display():
    """TEST-445 / SC-445 · 具体模式已有直接冲突时完整保留，非显示目标沿用原判据。"""
    judge = Judge()
    both, = grade(*source(NEG, POS, _NOTE), judge=judge)
    assert both.status == "conflict" and {c.text for c in both.citations} == {POS, NEG}
    assert not judge.seen
    for field in ({"attribute": "供电"}, {"condition": "1080p 75Hz 海外版"}):
        goal = TARGET.model_copy(update=field)
        literal = f"D1 在 {goal.condition} 下支持 {goal.attribute}。"
        extra = f"D1 在所有显示模式下不支持 {goal.attribute}。"
        _check(partial(source, goal=goal), literal, extra, True, "supports")


@pytest.mark.parametrize("template", [
    "D1 在所有显示模式下，\n均不支持 HDMI 与 VGA 同时输出。",
    "在任意分辨率及刷新率下，D1 的 HDMI 和 VGA\n都不能同时工作。",
    "在任何显示模式下，D1　均无法实现 HDMI 与 VGA 同时输出。",
])
def test_claim_line_wrap(template):
    """TEST-445 / SC-445 · 允许谓语折行，不能越过问号或撤回声明。"""
    _check(source, POS, template, False, "missing")
    _check(source, POS, template[:-1] + "吗？", False, "supports")
    _check(source, POS, template + "上述说明已撤回。", False, "supports")


@pytest.mark.parametrize("note", [
    _NOTE[:-1] + "\n吗？", _NOTE[:-1] + "\n，仅限海外版。", "仅限海外版，\n" + _NOTE,
    "并非\n" + _NOTE, "假设：\n" + _NOTE,
])
def test_bound_restrictions(note):
    """TEST-445 / SC-445 · 不能通过逐行检查去除前置或后置限制。"""
    _check(source, POS, note, True, "supports")


@pytest.mark.parametrize("note", [
    _NOTE.replace("D1 ", "D1　"),
    _NOTE.replace("所有显示", "所有　显示"),
    _NOTE.replace("不能", "可以")[:-1] + "\n" + _NOTE,
])
def test_layout_spacing(note):
    """TEST-445 / SC-445 · 全角排版空格及另一行的独立说明保留异议。"""
    _check(source, POS, note, False, "missing")
