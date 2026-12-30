"""TEST-284 / SC-284 两页提示明确双屏端口，保留原来的草稿和提交方式。"""
import re

import pytest

from knowledge.test.query.test_followup_page import _page
from knowledge.test.query.test_memory_preview import _template
from knowledge.test.query.test_workbench_form import CATALOG, PAGE, replay


@pytest.mark.parametrize("row,mode", [
    (["H1", "D1", "S1", "S2"], "1080p 75Hz"),
    (["H1", "D2", "S5", "S6"], "1440p 120Hz"),
    (["PC-3", "DOCK_1", "LEFT", "RIGHT"], "2160p 60Hz"),
])
def test_display_port_example(row, mode):
    catalog = dict(CATALOG, layouts=[CATALOG["layouts"][0], row])
    resolution, rate = mode.split("p ")
    steps = f"""
    change('layout','1');
    change('resolution','{resolution}');
    change('rate','{rate[:-2]}');
    const draft=nodes.question.value;
    change('question','  手写问题  ','input');
    result=[nodes.portExample?.textContent,nodes.displayFields.hidden,draft,nodes.question.value,calls];
    """
    example, hidden, draft, typed, calls = replay(steps, catalog)
    host, dock, left, right = row
    assert example == f"{host} 通过 {dock} 同时连接 {right}（HDMI）和 {left}（VGA），{mode} 可行吗？"
    assert not hidden and not calls
    assert draft == f"{host} 通过 {dock} 同时连接 {left} 和 {right}，{mode} 可行吗？"
    assert typed == "  手写问题  "


@pytest.mark.parametrize("kind", ["compare", "single"])
def test_display_port_example_switch(kind):
    page = PAGE.read_text(encoding="utf-8")
    fields = page.split('id="displayFields"', 1)[1].split('id="products"', 1)[0]
    assert 'id="portExample"' in fields
    steps = f"""
    const initial=nodes.portExample.textContent;
    change('kind','{kind}');
    const hidden=nodes.displayFields.hidden;
    change('kind','display');
    result=[initial,hidden,nodes.displayFields.hidden,nodes.portExample.textContent,calls];
    """
    example = "H1 通过 D1 同时连接 S2（HDMI）和 S1（VGA），1080p 75Hz 可行吗？"
    assert replay(steps) == [example, True, False, example, []]
    assert replay("result=[nodes.displayFields.hidden,nodes.portExample.textContent,calls]",
                  dict(CATALOG, layouts=[])) == [True, "", []]


@pytest.mark.parametrize("width", [360, 1280])
def test_display_port_example_home(width):
    page, html = _template()
    home = html.split('id="home"', 1)[1].split("</section>", 1)[0]
    question = "H1 通过 D2 同时连接 S2（HDMI）和 S1（VGA），1080p 75Hz 可行吗？"
    assert f'<span id="portExample">{question}</span>' in home
    assert question not in page.prompts
    assert len(re.findall(r"<button\b", home)) == 4
    # 复用多轮模板脚本验证两种试填操作，不允许因为示例而触发提交或覆盖草稿。
    state = _page(width, [None])
    assert state["requests"] == [[True, "GET"]]
    assert state["clicks"][2:] == [[False, False, "  草稿\n120 Hz ", True]] * 2
