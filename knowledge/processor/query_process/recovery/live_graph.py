"""用原生 LangGraph 保存受租约约束的阶段标记。业务数据分开加密。"""
from contextlib import closing
from contextvars import Context
from hashlib import sha256
import json
import sqlite3
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context

from .checkpoint import _saver, Unavailable

STAGES = ("plan", "retrieve", "grade", "verify")

class Marker(TypedDict):
    step: int
    stamp: str


def _marker(lease, entry):
    identity = [lease.run_id, lease.thread_id, lease.scope, entry["answer"]]
    return dict(step=entry["step"], stamp=sha256(json.dumps(identity).encode()).hexdigest())


def advance(store, key, lease, execute, *, pause_after=None):
    # 不继承外层图的 callback、metadata 或父图检查点。
    with tracing_context(enabled=False):
        return Context().run(_advance, store, key, lease, execute, pause_after)


def _advance(store, key, lease, execute, pause_after):
    from langgraph.checkpoint.sqlite import SqliteSaver
    entry, body = store.state(key, lease)
    initial = _marker(lease, entry)
    step = entry["step"]
    flow = StateGraph(Marker)

    def operation(index, name):
        def perform(state):
            nonlocal entry, body
            if state != _marker(lease, entry) or state["step"] != index:
                raise Unavailable
            store.begin(lease, index)
            # 内层 AgentGraph 不可继承外层持久化配置，尤其不能把检索原文写入 pending writes。
            body = Context().run(execute, name, body)
            entry = store.save(key, lease, index + 1, body)
            return _marker(lease, entry)
        return perform

    previous = START
    for index, name in enumerate(STAGES):
        flow.add_node(name, operation(index, name))
        flow.add_edge(previous, name)
        previous = name
    flow.add_edge(previous, END)
    config = {"configurable": {"thread_id": lease.thread_id}}
    pause = pause_after if pause_after and step < pause_after < len(STAGES) else None
    uri = store.path.resolve().as_uri() + "?mode=rw"
    with closing(sqlite3.connect(uri, uri=True, check_same_thread=False)) as db, tracing_context(enabled=False):
        saver = _saver(db, lease, store.clock, SqliteSaver)
        app = flow.compile(checkpointer=saver, interrupt_after=[STAGES[pause-1]] if pause else None)

        def check(expected):
            snapshot = app.get_state(config)
            latest = saver.get_tuple(config)
            if (not latest or latest.pending_writes or snapshot.values != _marker(lease, entry)
                    or snapshot.next != STAGES[expected:expected+1]
                    or latest.metadata.get("step") != expected):
                raise Unavailable("checkpoint_mismatch")
            saver.check_access()

        if step:
            check(step)
        elif saver.get_tuple(config):
            raise Unavailable
        if step < len(STAGES):
            app.invoke(None if step else initial, config, durability="sync")
        check(pause or len(STAGES))
    if pause:
        return store.pause(lease)
    return store.finish(lease, remember=bool(body.get("learn")))
