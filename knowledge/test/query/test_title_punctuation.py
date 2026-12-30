"""TEST-246 / SC-246 标题的感叹号不能隐藏明确禁用状态，也不能把问题改成结论。"""
import pytest

from knowledge.processor.query_process.agent.grading import grade
from knowledge.processor.query_process.retrieval.evidence import build_pool, excluded_title
from knowledge.test.query.test_evidence_pool import local, result
from knowledge.test.query.test_grading import NEG, POS, source


@pytest.mark.parametrize("title", [
    "D1 手册已作废！", "本节已撤回!", "错误示例！双屏接法", "D1 错误示例!",
    "已撤销! 旧说明", "D1 已失效！", "无效！", "已 作 废 !!", "注意！本章已撤回！",
])
def test_title_punctuation_disabled(title):
    assert excluded_title(title)


@pytest.mark.parametrize("title", [
    "D1 手册未作废！", "尚未失效!", "作废记录！", "如何 撤回！", "非错误示例!",
    "D1 已作废？", "D1 手册已作废?!", "本节已撤回！？", "已作废!!?", "错误示例的处理方式！",
    "本章已作废！ ？",
])
def test_title_punctuation_ordinary(title):
    assert not excluded_title(title)


@pytest.mark.parametrize("text", [POS, NEG])
@pytest.mark.parametrize("marked_first", [False, True])
def test_title_punctuation_same_source(text, marked_first):
    """不同轮次的同一原片只保留一份，禁用声明优先于普通标题。"""
    intent, plan, _, ranking, request = source(text)
    marked = "本节已撤回!"
    titles = [marked, "D1 手册"] if marked_first else ["D1 手册", marked]
    rows = [
        result(channel, local("9007199254740993", text, item_name="D1", title=title),
               task="a", turn=turn)
        for turn, (channel, title) in enumerate(zip(("embedding", "hyde"), titles), 1)
    ]
    pool = build_pool(request, rows)
    assert pool == build_pool(request, rows[::-1])
    doc, = pool.evidence.values()
    assert len(pool.hits) == 2 and doc.content == text and doc.title == marked
    assert list(pool.evidence) == ranking["a"]["selected"]
    decision, = grade(intent, plan, pool, ranking, request)
    assert decision.status == "missing" and not decision.citations
