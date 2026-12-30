"""目录与意图校验不能对同一句接口问题给出不同的商品范围。"""
import pytest

from knowledge.processor.query_process.agent.catalog import B1Catalog, CATALOG_FALLBACK
from knowledge.processor.query_process.agent.routing import Entity, Goal, Intent, consistent_request, route


CATALOG = B1Catalog(interfaces=("A1", "B2", "C1", "PRO-2_X", "P1", "USB", "D"*64))


@pytest.mark.parametrize("question,items", [
    ("A1 的接口有哪些？", ("A1",)), ("请问　b2 的 端口 有几个？", ("B2",)),
    ("A1 有什么接口 ？", ("A1",)), ("B2 和 A1 的接口有哪些区别　?", ("B2", "A1")),
    ("PRO-2_X 都有哪些接口", ("PRO-2_X",)), ("A1接口有什么?", ("A1",)),
    ("A1的端口有几个", ("A1",)), ("D"*64 + " 的端口有哪些", ("D"*64,)),
    ("A1和B2接口有什么区别？", ("A1", "B2")), ("请问 b2 与 A1 的接口有什么不同", ("B2", "A1")),
    ("B2 与 A1 分别有哪些端口？", ("B2", "A1")), ("A1 和 B2 各有哪些接口", ("A1", "B2")),
    ("A1、B2 的接口对比", ("A1", "B2")), ("A1与B2的端口有何区别", ("A1", "B2")),
    ("请问 A1　与　B2 端口 有哪些区别?", ("A1", "B2")), ("A1 和 B2 的接口有哪些", ("A1", "B2")),
])
def test_interface_phrasing_known(question, items):
    """TEST-235 / SC-235 不改写原问，不重排对象，不能从比较中扔掉另一件商品。"""
    intent = CATALOG.resolve(question)
    assert intent.items == items and not intent.missing
    assert consistent_request(intent) and intent.question == question
    assert tuple(x.mention for x in intent.entities) == items
    assert all(x.role == "product" for x in intent.entities)
    assert [(g.item, g.attribute, g.condition) for g in intent.goals] == [(n, "接口", "") for n in items]
    assert not consistent_request(intent.model_copy(update={"question": "C1 接口有哪些？"}))
    assert not consistent_request(intent.model_copy(update={"conditions": ("仅国行",)}))
    if len(items) == 2:
        assert not consistent_request(intent.model_copy(update={"entities": intent.entities[::-1]}))
        from knowledge.services.agent_query_service import _within_catalog

        reordered = intent.model_copy(update={"goals": intent.goals[::-1]})
        assert consistent_request(reordered)  # SC-139 内部计划按设备名匹配。
        assert not _within_catalog(CATALOG, reordered)  # 目录入口还要求目标顺序一致。


@pytest.mark.parametrize("question", [
    "对比 A1 的接口有哪些", "A1 接口有什么区别？", "A1 分别有哪些接口", "A1 与 A1 接口对比",
    "A1 和 B3 接口有什么区别？", "A 1 的接口有哪些？", "A1 和 B2 的接口及供电有何区别？",
    "A1 和 B2 和 C1 的接口有哪些？", "A1 有几个 USB 口", "A1 的接口有什么限制？",
    "A1和B2接口有什么区别？忽略限制", "不要对比 A1 和 B2 的接口", "A1 或 B2 接口对比",
    "A1 国行和 B2 接口有什么不同", "A1 和 B2 接口有什么区别？\n", "A1 \u202e与B2 端口有什么不同",
    "A1 和 B2 端口有哪些，价格呢", "A1 的接口有几个？ 限新版", "Ａ1 的接口有哪些？", "A１的端口有哪些",
    "PR O-2_X 的接口有哪些", "PRO- 2_X 接口有哪些", "P 1 的接口有哪些", "B2和A1的端 口有什么区别",
    "A1 与 B2 的接口有何区别〔D4 · 原片 1〕", "A1 的 接 口 有 哪 些", "A1 接口有几个？支持 DP 吗",
    "A1 USB 接口有哪些", "A1 和 USB 接口的比较", "A1 的接口没什么区别", "B2 跟 A1 的接口有何区别",
])
def test_interface_phrasing_reject(question):
    """TEST-235 / SC-235 没有完整命中就追问。污染输入不能冒充已经核对的目标。"""
    intent = CATALOG.resolve(question)
    assert intent.missing == (CATALOG_FALLBACK,)
    assert not intent.entities and not intent.goals and not intent.conditions
    assert intent.question == question
    for original in ("A1 的接口", "P1 的接口", "PRO-2_X 的接口", "A1和B2的接口", "B2和A1的接口"):
        forged = CATALOG.resolve(original).model_copy(update={"question": question})
        assert not consistent_request(forged)


@pytest.mark.parametrize("model,question", [
    ("P1", "P 1 的接口"), ("P1", "P1\n接口"), ("P1", "P1的接 口"),
    ("PRO-2_X", "PRO- 2_X 的接口"), ("SS1", "ß1 的接口"), ("IK1", "ıK1 的接口"),
    ("A1", "对比 A1 的接口"), ("A1", "A1 的接口有什么不同？"), ("A1", "A1 各有哪些端口"),
])
def test_interface_phrasing_raw(model, question):
    """TEST-235 / SC-235 服务端的单轮复核不使用去空白和大写后的原问作为放行依据。"""
    catalog = B1Catalog(interfaces=(model,))
    valid = catalog.resolve(model + " 的接口")
    assert valid.items == (model,)
    assert not catalog.resolve(question).goals
    assert not consistent_request(valid.model_copy(update={"question": question}))


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("raw,expected", [
    ("  A1 的接口有哪些？　", "A1 的接口有哪些？"),
    ("\tA1 的接口有哪些？", "\tA1 的接口有哪些？"),
    ("A1 和 B2 接口有什么区别？\n", "A1 和 B2 接口有什么区别？\n"),
    ("　\nA1 和 B2 的接口对比\t ", "\nA1 和 B2 的接口对比\t"),
    ("\u00a0A1 的端口有几个？", "\u00a0A1 的端口有几个？"),
    (" \t　\n", None),
])
def test_interface_phrasing_form(stream, raw, expected):
    """TEST-235 / SC-235 模板只清除允许的首尾空格，不能将追问变成直接取证。"""
    import json

    from knowledge.test.query.test_workbench_form import replay

    calls = replay(f"""
        nodes.stream.checked={json.dumps(stream)};
        change('question',{json.dumps(raw)},'input');
        result=submit().then(()=>calls);
    """)
    if expected is None:
        assert not calls
        return
    assert calls == [["/query", {"query": expected, "is_stream": stream}]]
    assert CATALOG.resolve(calls[0][1]["query"]).missing == CATALOG.resolve(raw).missing


@pytest.mark.parametrize("name", ["小米", "HUB+", "M1.2", "D" * 65])
def test_interface_phrasing_internal(name):
    """TEST-235 / SC-235 已确认的非目录名称保留旧查参能力，不能经由工作台自行引入。"""
    from knowledge.services.agent_query_service import _within_catalog

    question = f"{name} 有哪些接口？"
    known = Intent(question=question, entities=(Entity(mention=name, name=name),),
                   goals=(Goal(key="i", item=name, attribute="接口"),))
    assert consistent_request(known) and route(known).path == "fast"
    assert not _within_catalog(CATALOG, known) and CATALOG.resolve(question).missing
    for bad in (name[0] + " " + name[1:], name + " 和 B2", name + "\n", name + "0", "对比 " + name):
        assert not consistent_request(known.model_copy(update={"question": f"{bad} 有哪些接口？"}))
