"""隔离交付图。仅使用本次租约专属的 SQLite 连接。"""
from contextlib import closing, contextmanager
from contextvars import Context
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from typing import TypedDict

from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context

from ..base import BaseNode
from .store import Missing, TaskStore


class Unavailable(RuntimeError):
    """无法核对进度，调用方只能中断。"""


def _check(db):
    if db.execute("SELECT 1 FROM permitted").fetchone() is None:
        raise Unavailable("checkpoint_unavailable")


def _fence(db, lease, clock, setup=None, *, managed_batch=False):
    # 参数只绑定到本连接，避免拼接来自运行的值。授权在每条实际写入时重新求值。
    if type(lease.epoch) is not int or lease.epoch < 1:
        raise Unavailable
    # 同一连接内还要记住本批写入过程中观察到的时间。
    latest = 0

    def effective_time(observed):
        nonlocal latest
        now = clock()
        if type(now) not in (int, float) or not 0 <= now < 2 ** 63:
            return None
        latest = max(latest, now)
        if type(observed) is not int or observed < 0:
            return None
        latest = max(latest, observed)
        return latest

    has_watermark = db.execute(
        "SELECT 1 FROM main.sqlite_master WHERE type='table' AND name='run_clock_watermark'"
    ).fetchone()
    if not has_watermark:
        raise Unavailable
    watermark = """(SELECT observed FROM main.run_clock_watermark
                    WHERE id=1 AND (SELECT count(*) FROM main.run_clock_watermark)=1
                   )"""
    db.create_function("run_clock", 1, effective_time)
    for name in ("run_id", "thread_id", "scope", "epoch"):
        db.create_function("bound_" + name, 0, lambda value=getattr(lease, name): value)
    db.execute(f"""
        CREATE TEMP VIEW permitted AS
        SELECT thread_id FROM main.runs
        WHERE run_id=bound_run_id() AND thread_id=bound_thread_id()
          AND scope=bound_scope() AND epoch=bound_epoch()
          AND schema_version=1 AND status='running'
          AND typeof(deadline)='integer' AND typeof(expires)='integer'
          AND min(deadline, expires)>run_clock({watermark})
    """)

    @contextmanager
    def authorized():
        # 读写都先固定已观察的整秒，串行化与接管、撤销的竞争。
        with db:
            db.execute("BEGIN IMMEDIATE")
            try:
                floor = TaskStore._sync_time(db, clock)
            except Missing:
                raise Unavailable from None
            db.execute("SAVEPOINT checkpoint_io")
            try:
                _check(db)
                yield
                # 包括批次的最后一行写入后、提交前恰好到期的情况。
                _check(db)
            except BaseException:
                if db.in_transaction:
                    db.execute("ROLLBACK TO checkpoint_io")
                if int(latest) > floor:
                    # 保留写锁撤回整批，仅提交触发器新观察到的时间。
                    if not db.in_transaction:
                        db.execute("BEGIN IMMEDIATE")
                    db.execute("UPDATE run_clock_watermark SET observed=max(observed,?) WHERE id=1",
                               (int(latest),))
                    db.commit()
                raise
            if int(latest) > floor:
                db.execute("UPDATE run_clock_watermark SET observed=? WHERE id=1", (int(latest),))

    with authorized():
        pass
    if setup is not None:
        setup()
    # 原生连接没有外层保存点保护，必须整批回滚。受控 Saver 拦截异常后在
    # 原锁内回滚批次，保留时间并再抛出，避免旧主在两次事务间隙继续写入。
    failure = "ABORT" if managed_batch else "ROLLBACK"
    for name in ("checkpoints", "writes"):
        db.execute(f"""
            CREATE TEMP TRIGGER guard_{name} BEFORE INSERT ON main.{name}
            WHEN NOT EXISTS (SELECT 1 FROM permitted
                             WHERE thread_id=NEW.thread_id AND NEW.checkpoint_ns='')
            BEGIN SELECT RAISE({failure}, 'forbidden'); END
        """)
    return authorized


class Marker(TypedDict):
    stamp: str
    version: int
    step: int


class _Advance(BaseNode):
    """只推进交付标记，原问题、答案、凭据与工具不进入图。"""

    def __init__(self, name, expected):
        super().__init__()
        self.name = name
        self.expected = expected

    def process(self, state):
        if state != self.expected:
            raise ValueError("invalid_progress")
        return {"step": state["step"] + 1}


def _saver(db, lease, clock, plugin):
    def authorize(config):
        options = (config or {}).get("configurable", {})
        if options.get("thread_id") != lease.thread_id or options.get("checkpoint_ns"):
            raise Unavailable
        return options.get("checkpoint_id")

    class GuardedSaver(plugin):
        def get_tuple(self, config):
            # put 返回的收据仅用于核对最新值，不能指定历史行。
            expected = authorize(config)
            latest = super().get_tuple({"configurable": {"thread_id": lease.thread_id}})
            if expected and (not latest or latest.checkpoint["id"] != expected):
                raise Unavailable
            return latest

        def list(self, config, *, filter=None, before=None, limit=None):
            if authorize(config) or before or filter:
                raise Unavailable
            return super().list(config, limit=limit)

        def put_writes(self, config, writes, task_id, task_path=""):
            # 原生插件默认会保存 repr(exception)。
            safe = [(k, "failed" if k == "__error__" else v) for k, v in writes]
            return super().put_writes(config, safe, task_id, task_path)

        @contextmanager
        def cursor(self, transaction=True):
            # 原生 saver 的 finally 会提交半批写入；这里在本连接的同一事务内校验并回滚。
            with self.lock, authorized(), closing(self.conn.cursor()) as cur:
                yield cur

        def check_access(self):
            with self.lock, authorized():
                pass

    saver = GuardedSaver(db, serde=JsonPlusSerializer(allowed_msgpack_modules=[]))
    authorized = _fence(db, lease, clock, saver.setup, managed_batch=True)
    return saver


def _progress(saver, config, initial):
    """只认可这张固定双节点图的完整提交。已写分支而缺失对应快照时禁止倒退。"""
    history = list(saver.list(config, limit=5))
    # list 只返回归属已知快照的 writes。独立核对总数以识别孤立行及非预期的子图。
    with saver.cursor(transaction=False) as cur:
        for table, count in (("checkpoints", len(history)),
                             ("writes", sum(len(item.pending_writes) for item in history))):
            sql = f"SELECT count(*) FROM {table} WHERE thread_id=bound_thread_id()"
            if cur.execute(sql).fetchone()[0] != count:
                raise Unavailable
    if not history:
        return 0
    if len(history) not in (3, 4):
        raise Unavailable
    history.reverse()
    frames = ({"__start__": initial},
              {**initial, "branch:to:seal": None},
              {**initial, "step": 1, "branch:to:deliver": None},
              dict(initial, step=2))
    parent = None
    for index, item in enumerate(history):
        step = index - 1
        data = item.checkpoint
        expected = {"source": "input" if index == 0 else "loop", "step": step, "parents": {}}
        if (data["v"] != 4 or data["id"] != item.config["configurable"]["checkpoint_id"]
                or item.parent_config != parent or item.metadata != expected):
            raise Unavailable
        values = frames[index]
        # JSON 比较严格区分整数与布尔值。
        if json.dumps(data["channel_values"], sort_keys=True) != json.dumps(values, sort_keys=True):
            raise Unavailable
        following = frames[index + 1] if index + 1 < len(history) else {}
        expected_writes = {k: v for k, v in following.items() if k not in values or values[k] != v}
        writes = {k: v for _, k, v in item.pending_writes}
        if (len(writes) != len(item.pending_writes)
                or json.dumps(writes, sort_keys=True) != json.dumps(expected_writes, sort_keys=True)):
            raise Unavailable
        parent = item.config
    return len(history) - 2


def _run(path, lease, clock, resume, pause):
    from langgraph.checkpoint.sqlite import SqliteSaver

    token = json.dumps([lease.run_id, lease.thread_id, lease.scope]).encode()
    initial = Marker(stamp=sha256(token).hexdigest(), version=1, step=0)
    config = {"configurable": {"thread_id": lease.thread_id}}
    graph = StateGraph(Marker)
    graph.add_node("seal", _Advance("seal", initial))
    graph.add_node("deliver", _Advance("deliver", dict(initial, step=1)))
    graph.add_edge(START, "seal")
    graph.add_edge("seal", "deliver")
    graph.add_edge("deliver", END)
    uri = Path(path).resolve().as_uri() + "?mode=rw"
    with closing(sqlite3.connect(uri, uri=True, check_same_thread=False)) as db:
        saver = _saver(db, lease, clock, SqliteSaver)
        app = graph.compile(checkpointer=saver, interrupt_after=["seal"] if pause else None)
        step = _progress(saver, config, initial)
        if resume:
            if not step:
                raise Unavailable
            snapshot = app.get_state(config)
            if snapshot.next != (("deliver",) if step == 1 else ()):
                raise Unavailable
            if step == 2:
                saver.check_access()
                return True
        elif step:
            raise Unavailable
        # 只传服务端 thread_id；传入 checkpoint_id 会重放已经完成的步骤。
        app.invoke(None if resume else initial, config, durability="sync")
        if _progress(saver, config, initial) != (1 if pause else 2):
            raise Unavailable
        saver.check_access()
        return not pause


def advance(path, lease, *, clock, resume=False, pause=False):
    """只接续最新完整标记。无法判断时由宿主终止任务，绝不重算。"""
    def call():
        with tracing_context(enabled=False):
            return _run(path, lease, clock, resume, pause)
    try:
        if type(pause) is not bool or type(resume) is not bool or (resume and pause):
            raise Unavailable
        # 隔离父链中可被原生 Saver 写入 metadata 的配置。
        return Context().run(call)
    except Exception:
        raise Unavailable("checkpoint_unavailable") from None
