"""SC-377 / TEST-377 确认前只允许缩小受信目录，不创建查询任务。"""
from itertools import product

import pytest

from knowledge.processor.query_process.agent.catalog import B1Catalog
from knowledge.test.query.bge_markdown import questions
from knowledge.test.query.workbench_catalog import LIVE_LAYOUTS


CATALOG = B1Catalog(layouts=LIVE_LAYOUTS)
CHOICES = tuple(questions().values())
DOCKS = ("D1", "D2", "D3", "D5")
CONDITIONS = list(product((*DOCKS, None), ("1080", None), ("60", "75", None)))


def sentence(dock, resolution, rate, reverse=False):
    screens = "s2（HDMI）与 s1 (VGA)" if reverse else "S1 和 S2"
    values = " ".join(x for x in (resolution and resolution+"P", rate and rate+"赫兹") if x)
    suffix = "，" + values if values else ""
    return f"请问，h1 经 {dock or '扩展坞'} 同时接 {screens}{suffix} 能用吗？"


@pytest.mark.parametrize("dock,resolution,rate", CONDITIONS)
@pytest.mark.parametrize("reverse", [False, True])
def test_only_matching_cases(dock, resolution, rate, reverse):
    text = sentence(dock, resolution, rate, reverse)
    matches = CATALOG.display_options(text, CHOICES)
    assert matches == tuple(q for q in CHOICES if (not dock or q.items[1] == dock)
                            and (not rate or q.conditions[1].endswith(rate+"Hz")))
    assert len(matches) == (1 if dock else 4) * (1 if rate else 2)
    assert all(q.question != text for q in matches)


@pytest.mark.parametrize("bad", [
    "H1 经 D4 同时接 S1 和 S2", "H1 经 D2 同时接 S1 和 S2，1080p@",
    "H1 经 扩展坞 同时接 S1 和 S2，144Hz", "H1 经 D1 同时接 S1 和 S2，2160p",
    "H1 经 D1 同时接 S1(HDMI) 和 S2(VGA)，1080p 60Hz", "H1 经 D1 同时接 S2 和 S1",
    "H1 经 D1 同时接 S1 (VGA) 和 S2", "H1 经 D 1 同时接 S1 和 S2", "H1 经 D1 同时接 S1 和 S2，60 Hz 或 75 Hz",
    "H1 经 D1 同时接 S1 和 S2，然后更换 D2", "H1 经 扩展坞 同时接 S1 和 S3", "请问 A1 的接口", "你好",
])
def test_outside_scope(bad):
    assert CATALOG.display_options(bad, CHOICES) == ()


def test_candidate_must_agree_with_catalog():
    text = sentence(None, None, None)
    good, other, *_ = CHOICES
    for bad in (good.model_copy(update={"question": other.question}),
                good.model_copy(update={"goals": other.goals}), CATALOG.resolve(text)):
        assert CATALOG.display_options(text, (bad,)) == ()
    assert CATALOG.display_options(text, ()) == ()
    assert CATALOG.display_options(text, (other,)) == (other,)
    assert B1Catalog(layouts=LIVE_LAYOUTS[:1]).display_options(text, (other,)) == ()
