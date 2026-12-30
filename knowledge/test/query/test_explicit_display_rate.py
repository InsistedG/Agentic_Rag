"""TEST-320 / SC-320 只在完整双屏模式中允许显式刷新率分隔符。"""
import pytest

from knowledge.processor.query_process.agent.catalog import B1Catalog, CATALOG_FALLBACK
from knowledge.processor.query_process.agent.routing import consistent_request, display_parts, route


_LAYOUT = ("H1", "D2", "S1", "S2")
_CATALOG = B1Catalog(layouts=(_LAYOUT,), interfaces=("A1", "B2"))


def _question(mode):
    return f"H1 通过 D2 同时连接 S1 和 S2，{mode} 可行吗？"


@pytest.mark.parametrize("mark", ["@", "＠"])
@pytest.mark.parametrize("resolution,rate", [("1080", "75"), ("1440", "120"), ("720", "60"), ("2160", "165")])
@pytest.mark.parametrize("pattern", [
    "H1 通过 D2 同时连接 S1 和 S2，{}p{}{}Hz 可行吗？",
    "请问，h1 经 d2 同时接 s2（HDMI）与 s1(VGA) {} P　{}　{} 赫兹 能用吗？",
    "H1经D2同时接S1和S2,{}p {}{} hz",
])
def test_explicit_mode_preserves_goals(mark, resolution, rate, pattern):
    query = pattern.format(resolution, mark, rate)
    assert display_parts(query) == (_LAYOUT, resolution, rate)
    expected = _CATALOG.resolve(_question(f"{resolution}p {rate}Hz"))
    actual = _CATALOG.resolve(query)
    assert actual == expected.model_copy(update={"question": query})
    assert route(actual).path == "agentic" and consistent_request(actual)
    assert len(actual.goals) == 4 and all(g.condition == f"{resolution}p {rate}Hz" for g in actual.goals)
    wrong = _question(f"{resolution}p{mark}{int(rate)+1}Hz")
    assert not consistent_request(actual.model_copy(update={"question": wrong}))


@pytest.mark.parametrize("mode", [
    "1080p@", "1080P ＠ ", "@75Hz", "＠ 75赫兹", "@", "1080@75Hz", "1080p@75", "1080p@7Hz",
    "1080p@075Hz", "1080p@7 5Hz", "1080p@７５Hz", "10 80p@75Hz", "1080p@@75Hz", "1080p@ ＠75Hz",
    "1080p@75 H z", "1080p@75 赫 兹", "1080p@75Hz@60Hz", "1080p @ 75Hz 或 60Hz",
    "1080p@75Hz 仅镜像", "1080p@75.0Hz", "1080p@75fps", "1080p@\n75Hz", "1080p\t@75Hz",
    "1080p@75Hz@D1", "1080p@-75Hz", "1080p@75Hz 60Hz", "1080p @ 0Hz", "1080p@1200Hz",
])
def test_malformed_mode_cannot_be_bound(mode):
    query = _question(mode)
    assert display_parts(query) is None
    bad = _CATALOG.resolve(query)
    assert bad.missing == (CATALOG_FALLBACK,) and not bad.goals
    canonical = _CATALOG.resolve(_question("1080p 75Hz"))
    assert not consistent_request(canonical.model_copy(update={"question": query}))


@pytest.mark.parametrize("query", [
    "H1 通过 D@2 同时连接 S1 和 S2，1080p 75Hz 可行吗？",
    "H1 通过 D2 同时连接 S1@VGA 和 S2@HDMI，1080p 75Hz 可行吗？",
    "H1 通过 D2 同时连接 S1 和 S2@1080p 75Hz 可行吗？",
    "H1 通过 D2 同时连接 S2(HDMI) 和 S1，1080p@75Hz 可行吗？",
    "A1@B2 的接口有哪些？",
])
def test_separator_is_local_to_mode(query):
    assert not _CATALOG.resolve(query).goals


@pytest.mark.parametrize("mode,missing", [("1080p", "刷新率"), ("75 赫兹", "目标分辨率")])
def test_existing_partial_condition(mode, missing):
    assert _CATALOG.resolve(_question(mode)).missing == (missing,)
