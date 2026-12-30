"""目录内的单品接口事实无需让模型再判断一次。"""
from unittest.mock import Mock

import pytest

from knowledge.processor.query_process.agent.catalog import B1Catalog
from knowledge.processor.query_process.agent.routing import route


CATALOG = B1Catalog(interfaces=("A1", "B2", "P1", "PRO-2_X", "C1"))


@pytest.mark.parametrize("question", [
    "A1 有什么接口？", "请问 A1 的端口有几个？", "B2的接口有哪些",
    "PRO-2_X 的接口有什么", "P1 都有哪些接口？", "B2 有什么端口",
])
def test_interface_route_fast(question):
    """TEST-236 / SC-236 已确认单品与唯一的接口属性直达 fast，不询问模型。"""
    intent = CATALOG.resolve(question)
    assert len(intent.goals) == 1
    model = Mock()
    result = route(intent, model)
    assert (result.path, result.reason) == ("fast", "single_fact")
    model.ask.assert_not_called()


@pytest.mark.parametrize("question,path", [
    ("A1 和 B2 的接口有哪些", "agentic"), ("B2 与 A1 分别有哪些端口？", "agentic"),
    ("A1 和 C1 接口有何区别", "agentic"), ("A1 的接口有什么限制？", "clarify"),
    ("B2 的接口有什么不同", "clarify"), ("A1 或 B2 各有哪些接口", "clarify"),
    ("A1 与 B2 除了接口还有什么区别？", "clarify"), ("A1 有什么接口，能输出视频吗", "clarify"),
])
def test_interface_route_no_shortcut(question, path):
    """TEST-236 / SC-236 多商品不降为单品，型号不全或附加要求不提升为可答。"""
    model = Mock()
    assert route(CATALOG.resolve(question), model).path == path
    model.ask.assert_not_called()


@pytest.mark.parametrize("question", [
    "P 1 的接口", "P1\n接口", "P1 的接口有哪些，另查供电", "P1 有什么接口？还能转接吗？",
    "请问 B2 的接口有哪些？", "P1 的接口有哪些区别", "P1 的接口有什么限制？",
])
def test_interface_route_mismatch(question):
    """TEST-236 / SC-236 错误的已解析目标不得靠合并字符或模型建议变成快速事实。"""
    model = Mock()
    intent = CATALOG.resolve("P1 的接口").model_copy(update={"question": question})
    assert route(intent, model).path != "fast"
    model.ask.assert_not_called()
