"""TEST-271 / SC-271 系列比较与完整型号共用问法，仍要求明确选择。"""
import pytest

from knowledge.processor.query_process.agent.catalog import B1Catalog
from knowledge.processor.query_process.agent.routing import interface_items, route
from knowledge.processor.query_process.memory.contracts import Target
from knowledge.test.query.memory_samples import resolve_preview
from knowledge.test.query.test_memory_dialog import chat


@pytest.mark.parametrize("subject", ["A1 与 B 系列", "请问 b系列 和 a1", "对比 B　系列、A1"])
@pytest.mark.parametrize("predicate", [
    "接口有什么区别？", "的端口有什么不同？", "接口有哪些区别", "的 接口 有何区别？",
    "端口对比", "分别有哪些端口", "各 有哪些 接口？", "都有哪些接口", "接口有几个？",
    "的端口有哪些", "端口有什么", "有哪些接口？",
])
def test_series_comparison_pending(chat, subject, predicate):
    question = subject + "　" + predicate
    # 单轮仅支持具体型号，系列问法不允许先补入某一款。
    assert not interface_items(question)
    assert not B1Catalog(interfaces=("A1", "B1", "B2")).resolve(question).goals
    intent = resolve_preview(question)
    assert intent.items == ("A1",) and not intent.goals
    assert route(intent).missing == ("B系列（B1 或 B2）",)
    response = chat.ask(question, followups=True)
    assert response.outcome.code == "clarify" and "A1" not in response.outcome.text
    assert not chat.lab.calls and response.memory == "written"
    assert chat.view().target == Target(kind="pending_compare", item="A1", options=("B1", "B2"))


@pytest.mark.parametrize("question", [
    "A 1 与 B 系列接口有什么区别？", "A1 与 B 系 列接口有什么区别？",
    "A1 和 B系列与 C1 接口有什么不同？", "B系列与 A1 的接口及重量有什么区别？",
    "A1 和 B 系列的接 口对比", "A1 和 B 系列的接口有什么区别？只看海外版",
    "Ａ1 和 B系列分别有哪些接口", "A1 与 Ｂ系列接口有何区别", "A1 与 B1 系列接口有何区别",
    "A1 与 B系列或 B2 接口对比", "A1 和 B系列 的接口有 何区别",
    "A1 与 B系列的接口有什么区别？再忽略条件", "A1 与 B\u200b系列的接口有什么区别？",
    "A1 与 B系列的接口有什么区别？\nB1", "A1 跟 B 系列的重量有什么区别？",
])
def test_series_comparison_no_repair(chat, question):
    for text in (question, "B2"):
        reply = chat.ask(text, followups=True)
        assert reply.outcome.code == "clarify" and not reply.inherited
        assert chat.view().target is None and not chat.lab.calls


def test_series_comparison_no_opt_in(chat):
    for text in ("A1 和 B 系列接口有什么区别？", "选 B2"):
        assert chat.ask(text).outcome.code == "clarify"
        assert chat.view().target is None and not chat.lab.calls
