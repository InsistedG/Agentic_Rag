"""TEST-322 / SC-322 两套单轮宿主的显式刷新率。仅用进程内请求、合成手册和分数替身。"""
import re

import pytest

from knowledge.test.query.test_bge_live_preview import host
from knowledge.test.query.test_display_port_delivery import plans
from knowledge.test.query.test_workbench_origins import FIELD, _post, preview


@pytest.fixture(params=["preview", "host"], ids=["simulated", "bge"])
def workbench(request):
    if request.param == "host":
        client, model, _ = request.getfixturevalue("host")
        return client, None, model
    app, client, _ = request.getfixturevalue("preview")
    return client, app.state.lab, None


def _ask(client, question, stream):
    row = _post(client, stream, question)
    assert row["status"] == "completed" and not row["error"] and not row["running_list"]
    return {key: row.get(key) for key in ("outcome", "answer", FIELD, "done_list")}


def _question(dock, screens, mode):
    return f"H1 通过 {dock} 同时连接 {screens}，{mode} 可行吗？"


@pytest.mark.parametrize("dock,code,refs", [
    ("D1", "no", 4), ("D2", "yes", 4), ("D3", "unknown", 3), ("D5", "conflict", 5),
])
@pytest.mark.parametrize("screens,mode", [
    ("S1 和 S2", "1080p@75Hz"),
    ("S1（VGA）和 S2（HDMI）", "1080 P ＠ 75 赫兹"),
    ("S2( hdmi ) 与 S1（vGa）", "1080p　@　75hz"),
])
def test_explicit_rate_delivery(workbench, plans, dock, code, refs, screens, mode):
    """同一接法的空格基线、显式同步及 SSE 需交付完全相同的答案、来源和步骤。"""
    client, lab, model = workbench
    control = _ask(client, _question(dock, "S1 和 S2", "1080p 75Hz"), False)
    assert control["outcome"] == code and "答案已核验" in control["done_list"]
    assert ("定向补查 1" in control["done_list"]) == (dock == "D3")
    labels = re.findall(r"〔(\w+) · 原片 (-?[0-9]+)〕", control["answer"])
    assert len(labels) == len(control[FIELD]) == refs
    assert control[FIELD] == [dict(item=item, chunk_id=key, hits=[dict(channel="embedding", round=1)])
                              for item, key in sorted(labels)]
    baseline, = plans
    assert [(g["item"], g["attribute"], g["condition"]) for g in baseline["goals"]] == [
        ("H1", "双路输出", "1080p 75Hz"), (dock, "HDMI 与 VGA 同时输出", "1080p 75Hz"),
        ("S1", "VGA 输入", "1080p 75Hz"), ("S2", "HDMI 输入", "1080p 75Hz"),
    ]
    question = _question(dock, screens, mode)
    plans.clear()
    sync, sse = (_ask(client, question, stream) for stream in (False, True))
    assert (sync["outcome"], sse["outcome"]) == (code, code)
    assert sync == sse == control
    assert plans == [{**baseline, "question": question}] * 2
    if lab is not None:
        assert lab.calls["embedding"] == 12
        assert lab.calls["hyde"] == (3 if dock == "D3" else 0)
    else:
        assert model.compute_score.call_count == (15 if dock == "D3" else 12)


@pytest.mark.parametrize("mode,standard", [
    ("1080p@120Hz", "1080p 120Hz"), ("1080 P ＠ 60 赫兹", "1080p 60Hz"),
    ("1440p@75Hz", "1440p 75Hz"), ("2160P＠120Hz", "2160p 120Hz"),
])
def test_rate_outside_manual(workbench, plans, mode, standard):
    """模拟目录可查但无证据，本机目录在模型调用前拒绝。两边都不能改为 1080p 75Hz。"""
    client, lab, model = workbench
    screens = "S2（HDMI）和 S1（VGA）"
    control = _ask(client, _question("D2", screens, standard), False)
    question = _question("D2", screens, mode)
    sync, sse = (_ask(client, question, stream) for stream in (False, True))
    assert sync == sse == control
    assert not sync[FIELD] and "原片" not in sync["answer"] and "1080p 75Hz" not in sync["answer"]
    if lab is not None:
        assert sync["outcome"] == "unknown" and standard in sync["answer"]
        assert lab.calls["embedding"] == 12
        assert len(plans) >= 3
        initial = [p for p in plans if "allowed" not in p]
        assert [p["question"] for p in initial] == [_question("D2", screens, standard), question, question]
        assert all(len(p["goals"]) == 4 and {g["condition"] for g in p["goals"]} == {standard}
                   for p in initial)
    else:
        assert sync["outcome"] == "clarify"
        assert sync["answer"] == "请补充或确认目录内的型号与完整查询条件。"
        assert not plans
        model.compute_score.assert_not_called()


@pytest.mark.parametrize("screens,mode", [
    ("S2 和 S1", "1080p@75Hz"), ("S1(HDMI)和S2(VGA)", "1080p＠75Hz"),
    ("S1 和 S2", "1080p@@75Hz"), ("S1 和 S2", "1080p＠ @75Hz"), ("S1 和 S2", "1080p@"),
    ("S1 和 S2", "@75Hz"), ("S1 和 S2", "1080p@7 5Hz"), ("S1 和 S2", "1080p@75Hz 或 60Hz"),
    ("S1 和 S2", "1080p@75Hz HDR"), ("S1 和 S2", "1080p@75"), ("S1 和 S2", "1080p#75Hz"),
    ("S1 和 S2", "1080@p75Hz"), ("S1 和 S2", "1080p75@Hz"), ("S1 和 S6", "1080p@75Hz"),
])
def test_invalid_rate_no_dispatch(workbench, plans, screens, mode):
    """模式残缺、分隔符位置错误与未知接法均不能触发取证或返回原片。"""
    client, lab, model = workbench
    question = _question("D2", screens, mode)
    sync, sse = (_ask(client, question, stream) for stream in (False, True))
    assert sync == sse and sync["outcome"] == "clarify"
    assert sync["answer"] == "请补充或确认目录内的型号与完整查询条件。"
    assert not sync[FIELD] and "答案已核验" not in sync["done_list"] and not plans
    if lab is not None:
        assert not lab.calls
    else:
        model.compute_score.assert_not_called()
