"""TEST-281 / SC-281 端口标注决定角色，能否调查由服务端目录决定。"""
from itertools import product

import pytest

from knowledge.processor.query_process.agent.catalog import B1Catalog, CATALOG_FALLBACK, DISPLAY_MISSING
from knowledge.processor.query_process.agent.routing import consistent_request, display_parts, route
from knowledge.services.agent_query_service import _within_catalog


LAYOUT = ("H1", "D2", "S1", "S2")
OTHER = ("PC-1", "HUB", "MON_L", "MON_R")
CATALOG = B1Catalog(layouts=(LAYOUT, OTHER))


def _question(pair, *, mode="，1080p 75Hz", dock="D2"):
    return f"请问，H1 经 {dock} 同时接 {pair}{mode} 能用吗？"


@pytest.mark.parametrize("pair", [
    "S1（VGA）和 S2（HDMI）", "S2(HDMI) 与 S1(VGA)", "s2 (hDmI) 和 s1（vGa）",
    "s1　（　vga　）与S2( Hdmi )", "S2（HDMI）与s1(VGA)", "S2 ( HDMI ) 和 S1 ( VGA )",
])
@pytest.mark.parametrize("mode", ["，1080p 75Hz", " 1080 P 75 赫兹"])
def test_display_ports_same_roles(pair, mode):
    text = _question(pair, mode=mode)
    exact = CATALOG.resolve(_question("S1 和 S2"))
    intent = CATALOG.resolve(text)
    assert intent.question == text
    assert intent == exact.model_copy(update={"question": text})
    assert route(intent).path == "agentic" and _within_catalog(CATALOG, intent)
    assert display_parts(text) == (LAYOUT, "1080", "75")
    assert tuple((g.item, g.attribute) for g in intent.goals[2:]) == (("S1", "VGA 输入"), ("S2", "HDMI 输入"))


def test_display_ports_catalog_controls_orientation():
    # 不把演示中的 S1 写死为 VGA 屏。目录可以允许其中一种或两种方向。
    swapped = ("H1", "D2", "S2", "S1")
    both = B1Catalog(layouts=(LAYOUT, swapped))
    question = _question("S1 (HDMI) 与 S2（VGA）")
    allowed = both.resolve(question)
    assert allowed.items == swapped and consistent_request(allowed)
    assert not _within_catalog(CATALOG, allowed)
    assert CATALOG.resolve(question).missing == (CATALOG_FALLBACK,)
    assert not consistent_request(both.resolve(_question("S1 和 S2")).model_copy(update={"question": question}))
    assert CATALOG.resolve("pc-1通过Hub同时连接MON_R(HDMI)和mon_l（VGA），2160p120Hz").items == OTHER


@pytest.mark.parametrize("dock,mode,expected", [
    ("扩展坞", "，1080p 75赫兹", DISPLAY_MISSING[:1]),
    ("D2", "，75 Hz", DISPLAY_MISSING[1:2]), ("D2", " 1080p", DISPLAY_MISSING[2:]),
    ("扩展坞", "，75赫兹", DISPLAY_MISSING[:2]), ("扩展坞", "", DISPLAY_MISSING),
    ("D2", "", DISPLAY_MISSING[1:]),
])
def test_display_ports_missing(dock, mode, expected):
    text = _question("S2（HDMI）和S1(VGA)", mode=mode, dock=dock)
    pending = CATALOG.resolve(text)
    assert pending.question == text and pending.missing == expected
    assert not pending.goals and not pending.items and route(pending).path == "clarify"


@pytest.mark.parametrize("pair", [
    "S1(VGA) 和 S2", "S1 与 S2(HDMI)", "S1(HDMI) 和 S2(VGA)", "S1(VGA) 和 S2(VGA)",
    "S2(HDMI) 和 S1(HDMI)", "S2(HDMI) 和 S2(VGA)", "S2 和 S1", "S1（VGA) 和 S2(HDMI）",
    "S1((VGA)) 和 S2(HDMI)", "S1(VGA/DP) 与 S2(HDMI)", "S1(VGA) 和 S2(HD MI)",
    "S1(VGA) 和 S2(HDMİ)", "S1(VＧA) 和 S2(HDMI)", "S1(VGA) 和 S2(HDMI) 和 S5",
    "S1(VGA)(HDMI) 与 S2(HDMI)", "S 1(VGA) 和 S2(HDMI)", "S1(VGA) 和 S2(HDMI)但不要同时",
    "S1(VGA) 和 S2(HDMI 2.0)", "S1(VGA) 和 S2(HDMI 转 VGA)", "S1(VGA) 和 S2(非 HDMI)",
    "S1(VGA) 和 S2(HDMI)且支持 HDR", "S1(VGA) 和 S2(HDMI)\n", "S1(VGA) 和 S2(HDMI)\u202e",
])
def test_display_ports_must_not_drop_annotation(pair):
    text = _question(pair)
    intent = CATALOG.resolve(text)
    assert intent.missing == (CATALOG_FALLBACK,) and not intent.goals
    forged = CATALOG.resolve(_question("S1 和 S2")).model_copy(update={"question": text})
    assert not consistent_request(forged) and not _within_catalog(CATALOG, forged)


def test_display_ports_finite_matrix():
    """枚举两种顺序与各侧五种标注，只有原顺序不标和两种正确标注获准。"""
    allowed = []
    for left, right in (("S1", "S2"), ("S2", "S1")):
        for a, b in product(("", "(VGA)", "(HDMI)", "(DP)", "(VGA或HDMI)"), repeat=2):
            pair = f"{left}{a} 和 {right}{b}"
            intent = CATALOG.resolve(_question(pair))
            if intent.goals:
                assert intent.items == LAYOUT and consistent_request(intent)
                allowed.append(pair)
    assert allowed == ["S1 和 S2", "S1(VGA) 和 S2(HDMI)", "S2(HDMI) 和 S1(VGA)"]
