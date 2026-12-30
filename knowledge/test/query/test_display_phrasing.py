"""TEST-253 / SC-253 口语接法只扩展表达，四项取证目标与原问必须一致。"""
import pytest

from knowledge.processor.query_process.agent.catalog import B1Catalog, CATALOG_FALLBACK
from knowledge.processor.query_process.agent.routing import consistent_request, route
from knowledge.services.agent_query_service import _within_catalog


LAYOUT = ("H1", "D2", "S5", "S6")
OTHER = ("H1", "D1", "S1", "S2")
CUSTOM = ("PC-1", "HUB", "MON_L", "MON_R")
CATALOG = B1Catalog(layouts=(LAYOUT, OTHER, CUSTOM))
BASE = "H1 通过 D2 同时连接 S5 和 S6，1080p 75Hz 可行吗？"
SPOKEN = "请问，h1 经 d2 同时接 s5 与 s6，1080p 75 赫兹 能用吗？"


@pytest.mark.parametrize("question,layout,mode", [
    (BASE, LAYOUT, "1080p 75Hz"),
    ("请问" + BASE, LAYOUT, "1080p 75Hz"),
    ("请问 " + BASE, LAYOUT, "1080p 75Hz"),
    ("请问，" + BASE, LAYOUT, "1080p 75Hz"),
    ("请问, " + BASE, LAYOUT, "1080p 75Hz"),
    (BASE.replace("和", "与"), LAYOUT, "1080p 75Hz"),
    (BASE.replace("Hz", "赫兹"), LAYOUT, "1080p 75Hz"),
    (BASE.replace("可行吗", "能用吗"), LAYOUT, "1080p 75Hz"),
    (SPOKEN, LAYOUT, "1080p 75Hz"),
    (SPOKEN.replace("与", "和"), LAYOUT, "1080p 75Hz"),
    ("请问H1经D1同时接S1与S2,720P60赫兹能用吗?", OTHER, "720p 60Hz"),
    ("　请问　h1 通过 d1 同时连接 S1 与 s2 2160 p 120 赫兹 可以吗？ ", OTHER, "2160p 120Hz"),
    ("请问, pc-1 经 hub 同时接 mon_l 与 mon_r，1440p 165 赫兹 能用吗？", CUSTOM, "1440p 165Hz"),
])
def test_display_phrasing_complete(question, layout, mode):
    """TEST-253 / SC-253 单独替换和组合替换都保留原问、角色、顺序与实际模式。"""
    intent = CATALOG.resolve(question)
    assert intent.question == question and intent.items == layout
    assert consistent_request(intent) and _within_catalog(CATALOG, intent)
    assert route(intent).path == "agentic" and not intent.missing
    assert intent.conditions == ("同时", mode)
    assert tuple(e.mention for e in intent.entities) == layout
    assert tuple(e.role for e in intent.entities) == ("product", "accessory", "product", "product")
    assert tuple(g.item for g in intent.goals) == layout
    assert tuple(g.attribute for g in intent.goals) == (
        "双路输出", "HDMI 与 VGA 同时输出", "VGA 输入", "HDMI 输入",
    )
    assert all(g.condition == mode for g in intent.goals)


def _clarify(question, missing, catalog=CATALOG):
    intent = catalog.resolve(question)
    assert intent.question == question and intent.missing == missing
    assert not intent.entities and not intent.goals and not intent.conditions
    assert consistent_request(intent) and _within_catalog(catalog, intent)
    assert route(intent).path == "clarify" and route(intent).missing == missing


@pytest.mark.parametrize("dock,mode,missing", [
    ("扩展坞", "，1080p 75 赫兹", ("扩展坞型号",)),
    ("D2", "，75赫兹", ("目标分辨率",)),
    ("D2", "，1080p", ("刷新率",)),
    ("D2", "", ("目标分辨率", "刷新率")),
    ("扩展坞", "，75 赫兹", ("扩展坞型号", "目标分辨率")),
    ("扩展坞", " 1080P", ("扩展坞型号", "刷新率")),
    ("扩展坞", "", ("扩展坞型号", "目标分辨率", "刷新率")),
])
def test_display_phrasing_missing(dock, mode, missing):
    """TEST-253 / SC-253 目录只有一条可能接法也不得代填扩展坞、刷新率或分辨率。"""
    question = f"请问, H1 经 {dock} 同时连接 S5 与 S6{mode} 能用吗？"
    _clarify(question, missing)
    assert not consistent_request(CATALOG.resolve(BASE).model_copy(update={"question": question}))


@pytest.mark.parametrize("old,new", [
    ("请问", "请 问"), ("请问", "请问，请问"), ("请问", "不要"),
    ("h1", "h 1"), ("d2", "d 2"), ("s5", "s 5"), ("s6", "s　6"),
    ("同时接", "同 时接"), ("同时接", "分别接"), ("同时接", "不同时接"),
    ("能用吗", "不能用吗"), ("能用吗", "能 用吗"),
    ("1080p", "10 80p"), ("75 赫兹", "7 5赫兹"), ("赫兹", "赫 兹"),
    ("1080p 75", "1080p7 5"), ("75 赫兹", "75 H z"), ("75 赫兹", "75Hz 或 60赫兹"),
    ("1080p", "1080p 或 720p"), ("d2", "d2 或 d1"), ("s6", "s6 与 s2"),
    ("s5 与 s6", "s6 与 s5"), ("s6", "s2"), ("s5", "s5 或 s1"),
    ("d2", "d1"), ("d2", "d２"), ("h1 经 d2", "d2 经 h1"),
    ("能用吗？", "能用吗？再查 HDR"), ("能用吗？", "能用吗？〔D1 · 原片 1〕"),
    ("d2", "d2 国行"), ("请问", "\t请问"), ("？", "？\n"),
    ("经", "经\u202e"), ("s5", "s\u200b5"), ("赫兹", "赫\t兹"),
])
def test_display_phrasing_reject(old, new):
    """TEST-253 / SC-253 目录和意图复核都不能删掉否定、夹带要求、拆词或额外型号。"""
    question = SPOKEN.replace(old, new)
    _clarify(question, (CATALOG_FALLBACK,))
    assert not consistent_request(CATALOG.resolve(BASE).model_copy(update={"question": question}))


@pytest.mark.parametrize("catalog", [B1Catalog(interfaces=LAYOUT), B1Catalog(layouts=(OTHER,))])
def test_display_phrasing_permission(catalog):
    """TEST-253 / SC-253 查询格式合法不代表目录允许。缺坞接法也必须先核对两屏。"""
    _clarify(SPOKEN, (CATALOG_FALLBACK,), catalog)
    _clarify(SPOKEN.replace("d2", "扩展坞"), (CATALOG_FALLBACK,), catalog)
    permitted = CATALOG.resolve(BASE).model_copy(update={"question": SPOKEN})
    assert consistent_request(permitted) and not _within_catalog(catalog, permitted)


@pytest.mark.parametrize("field,index,delta", [
    ("entities", 0, {"role": "accessory"}), ("entities", 1, {"role": "product"}),
    ("entities", 2, {"role": "accessory"}), ("entities", 3, {"mention": "S5"}),
    ("goals", 0, {"attribute": "单路输出"}), ("goals", 1, {"attribute": "HDMI 与 VGA 分别输出"}),
    ("goals", 2, {"attribute": "HDMI 输入"}), ("goals", 3, {"attribute": "VGA 输入"}),
    ("goals", 0, {"condition": "720p 75Hz"}), ("goals", 2, {"condition": "1080p 120Hz"}),
    ("goals", 3, {"condition": ""}),
])
def test_display_phrasing_binding(field, index, delta):
    """TEST-253 / SC-253 替换任一角色、口径或单个目标模式均不能通过核对。"""
    intent = CATALOG.resolve(BASE)
    rows = list(getattr(intent, field))
    rows[index] = rows[index].model_copy(update=delta)
    forged = intent.model_copy(update={"question": SPOKEN, field: tuple(rows)})
    assert not consistent_request(forged) and not _within_catalog(CATALOG, forged)


@pytest.mark.parametrize("conditions", [(), ("1080p 75Hz",), ("同时", "1080p 60Hz"),
                                        ("同时", "1080p 75Hz", "HDR")])
def test_display_phrasing_conditions(conditions):
    """TEST-253 / SC-253 问句中的并用、分辨率与频率须和整组目标同时相符。"""
    intent = CATALOG.resolve(BASE).model_copy(update={"question": SPOKEN, "conditions": conditions})
    assert not consistent_request(intent) and not _within_catalog(CATALOG, intent)


@pytest.mark.parametrize("change", ["lookalike", "glued", "split", "control", "mention"])
def test_display_phrasing_raw_before_tool(isolated, monkeypatch, change):
    """TEST-253 / SC-253 即便解析层错交了四个合法目标，复核也必须在规划和检索前拒绝。"""
    from knowledge.processor.query_process.agent.service import DecisionService
    from knowledge.test.query.agent_samples import SamplePlanner
    from knowledge.test.query.decision_samples import DecisionLab, chain
    from knowledge.test.query.test_agent_tools import run

    lab = DecisionLab()
    lab.install(monkeypatch)
    original = chain("D2")
    catalog = B1Catalog(layouts=(original.items,))
    if change == "mention":
        left = original.entities[2].model_copy(update={"mention": "ſ1"})
        forged = original.model_copy(update={"entities": (*original.entities[:2], left, original.entities[3])})
    else:
        before, after = {
            "lookalike": ("S1", "ſ1"), "glued": ("S2，1080p", "S21080p"),
            "split": ("同时", "同 时"), "control": ("H1", "H1\n"),
        }[change]
        raw = original.question.replace(before, after)
        _clarify(raw, (CATALOG_FALLBACK,), catalog)
        forged = original.model_copy(update={"question": raw})
    service = DecisionService(run(), SamplePlanner())
    result = service.respond(forged)
    assert result.code == "failed" and result.reason == "invalid_intent"
    assert not result.attempts and not result.citations and not lab.calls and not service.budget.calls
    assert not consistent_request(forged) and not _within_catalog(catalog, forged)


def test_display_non_catalog_remains_internal():
    """TEST-253 / SC-253 内部已确认的非目录名称仍只接受原有接法，不获得单轮目录许可。"""
    original = CATALOG.resolve(BASE)
    dock = original.entities[1].model_copy(update={"name": "配件甲", "mention": "配件甲"})
    goal = original.goals[1].model_copy(update={"item": "配件甲"})
    known = original.model_copy(update={
        "question": BASE.replace("D2", "配件甲"),
        "entities": (original.entities[0], dock, *original.entities[2:]),
        "goals": (original.goals[0], goal, *original.goals[2:]),
    })
    assert consistent_request(known) and not _within_catalog(CATALOG, known)
    assert not consistent_request(known.model_copy(update={"question": "请问，" + known.question}))


def test_display_partial_ambiguous_boundary():
    """TEST-253 / SC-253 末尾型号边界模糊时不能进入仅补刷新率的分支。"""
    prefix = "PC-1 经 HUB 同时接 MON_L 和 MON_R"
    _clarify(prefix + " 2160p", (CATALOG_FALLBACK,))
    _clarify(prefix + "，2160p", ("刷新率",))


@pytest.mark.parametrize("conditions", [
    ("同 时", "1080p 75Hz"), ("同时", "1080p 75Hz", "1080p 75Hz"), ("同时", "1080p 75 H z"),
])
def test_display_normalized_constraints(conditions):
    """TEST-253 / SC-253 输入可带空格，目录向下游交付的两个条件不可丢失、重复或拆分。"""
    forged = CATALOG.resolve(BASE).model_copy(update={"conditions": conditions})
    assert not consistent_request(forged) and not _within_catalog(CATALOG, forged)
