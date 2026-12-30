"""商品角色、待澄清项与故障边界。"""
import pytest
from knowledge.processor.query_process.nodes.item_name_confirm import ItemNameConfirmNode
from knowledge.tools import mongo_history_utils as history


def configure(node, monkeypatch, options, names=("A", "B")):
    monkeypatch.setattr(node, "_extract_item_names", lambda *a, **kw: {
        "item_names": list(names), "accessories": ["Dock"], "rewritten_query": "comparison",
        "resolves_previous": True,
    })
    monkeypatch.setattr(node, "_vector_search", lambda items: [
        {"extracted_name": "A", "matches": [{"item_name": "A", "score": .98}]},
        *([{"extracted_name": "B", "matches": options}] if "B" in items else [])
    ])


@pytest.mark.parametrize("options", [[], [{"item_name": "B2", "score": .65}]])
def test_ask_only_b(replay, monkeypatch, options):
    """TEST-022 / SC-022 保留 A，只问 B。"""
    node = ItemNameConfirmNode()
    configure(node, monkeypatch, options)
    state = node.process({"original_query": "A+B", "session_id": "s"})
    assert state.get("item_names") == ["A"] and "B" in state.get("answer", "")
    assert "A" not in state["answer"] and state["outcome"] == "clarification"
    assert state["entities"][1]["status"] == ("ambiguous" if options else "missing")
    assert replay.writes.count("assistant") == 1


def test_related_only(replay, monkeypatch):
    """TEST-023 / SC-023 上下文配件不强行作为主体，只回填相关问题。"""
    node = ItemNameConfirmNode()
    configure(node, monkeypatch, [], ("A",))
    updates = []
    old = [{"_id": "older"}, {"_id": "question", "role": "user"},
           {"_id": "clarify", "role": "assistant", "clarifies_message": "question"}]
    monkeypatch.setattr(node, "_get_history", lambda sid: old)
    monkeypatch.setattr(history, "update_message_item_names",
                        lambda ids, names, **kw: updates.append((ids, kw)))
    result = node.process({"original_query": "A", "session_id": "mine"})
    assert updates == [(["question"], {"session_id": "mine"})]
    assert not result.get("answer") and result["accessories"] == ["Dock"]
    assert result["item_names"] == ["A"]


def test_extraction_failure(replay, monkeypatch):
    """TEST-024 / SC-024 客户端不可用和真实无匹配不同。"""
    node = ItemNameConfirmNode()
    monkeypatch.setattr(node, "_vector_search", lambda names: [])
    state = node.process({"original_query": "D", "session_id": "s"})
    assert state.get("outcome") == "failed" and state.get("error_code")
    assert not replay.writes.count("assistant")
    monkeypatch.setattr(node, "_vector_search", lambda names: [
        {"extracted_name": "D", "matches": []}])
    assert node.process({"original_query": "D", "session_id": "s"})["outcome"] == "clarification"


def test_follow_up_preserves_objects(replay, monkeypatch):
    """TEST-023 / SC-023 本轮只给 B，也不能覆盖 A 或之前的配件条件。"""
    node = ItemNameConfirmNode()
    previous = [{"role": "user", "_id": "q1", "item_names": ["A"], "accessories": ["Dock"]},
                {"role": "assistant", "clarifies_message": "q1"}]
    monkeypatch.setattr(node, "_get_history", lambda sid: previous)
    monkeypatch.setattr(node, "_extract_item_names", lambda *a, **kw:
                        {"item_names": ["B"], "rewritten_query": "B", "resolves_previous": True})
    monkeypatch.setattr(node, "_vector_search", lambda names: [
        {"extracted_name": name, "matches": [{"item_name": name, "score": .97}]} for name in names])
    writes = []
    monkeypatch.setattr(history, "update_message_item_names",
                        lambda ids, names, **kw: writes.append((ids, names, kw["session_id"])))
    state = node.process({"original_query": "B", "session_id": "mine"})
    assert state["item_names"] == ["A", "B"] and state["accessories"] == ["Dock"]
    assert all(value in state["rewritten_query"] for value in ("A", "B", "Dock"))
    assert writes == [(["q1"], ["A", "B"], "mine")]
    previous[-1]["clarifies_message"] = "someone-else"
    assert node.process({"original_query": "B", "session_id": "mine"})["item_names"] == ["B"]
    assert len(writes) == 1


def test_partial_graph(replay, monkeypatch):
    """TEST-022 / SC-022 经真实条件边直接追问，四路均不执行。"""
    from knowledge.processor.query_process.main_graph import query_app
    monkeypatch.setattr(ItemNameConfirmNode, "_extract_item_names",
                        lambda *a, **kw: {"item_names": ["A", "B"]})
    monkeypatch.setattr(ItemNameConfirmNode, "_vector_search", lambda *a: [
        {"extracted_name": "A", "matches": [{"item_name": "A", "score": .99}]},
        {"extracted_name": "B", "matches": []}])
    result = query_app.invoke({"session_id": "mine", "original_query": "A+B"})
    assert result["outcome"] == "clarification" and result["item_names"] == ["A"]
    assert not replay.count and not replay.prompts and replay.writes == ["user", "assistant"]
