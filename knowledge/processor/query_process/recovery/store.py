"""单机 Task Store。参数 scope 仅由宿主在授权后提供。"""
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from hashlib import sha256
import json
import re
import sqlite3
import time
from uuid import uuid4


class Missing(LookupError):
    """调用方不得区分不存在和未经授权。"""


class Conflict(RuntimeError):
    """只有当前租约持有者可以提交。"""


@dataclass(frozen=True)
class Snapshot:
    run_id: str
    status: str
    revision: int
    answer: str = ""


@dataclass(frozen=True)
class Lease:
    run_id: str
    thread_id: str
    scope: str
    epoch: int


class TaskStore:
    def __init__(self, path, *, clock=time.time, ttl=3600, lease_seconds=45):
        self.path = Path(path)
        self.clock, self.ttl, self.lease_seconds = clock, ttl, lease_seconds

        if not all(type(n) is int and 0 < n <= 86400 for n in (ttl, lease_seconds)):
            raise ValueError("invalid_lifetime")
        with self._transaction(initialize=True) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS runs(
                run_id TEXT PRIMARY KEY, thread_id TEXT UNIQUE NOT NULL, scope TEXT NOT NULL,
                schema_version INTEGER NOT NULL DEFAULT 1, status TEXT NOT NULL DEFAULT 'queued',
                epoch INTEGER NOT NULL DEFAULT 0, revision INTEGER NOT NULL DEFAULT 0,
                deadline INTEGER NOT NULL DEFAULT 0, expires INTEGER NOT NULL,
                payload TEXT, digest TEXT, effect TEXT)""")

    @contextmanager
    def _transaction(self, *, initialize=False):
        db = sqlite3.connect(self.path, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA secure_delete = ON")
            db.execute("BEGIN IMMEDIATE")
            tables = {row[0] for row in db.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name IN ('runs','run_clock_watermark')")}
            if initialize and not tables:
                db.execute("""CREATE TABLE run_clock_watermark(
                               id INTEGER PRIMARY KEY, observed INTEGER NOT NULL)""")
                db.execute("INSERT INTO run_clock_watermark VALUES(1,0)")
            elif len(tables) != 2:
                raise Missing
            if initialize:
                self._time(db)
            else:
                self._sync_time(db, self.clock)
            with db:
                yield db
        finally:
            db.close()

    @classmethod
    def _sync_time(cls, db, clock):
        """仅在业务开始前的 IMMEDIATE 事务调用，返回时仍持有写锁。"""
        # RAISE(ROLLBACK) 会撤销整个事务，包括保存点。先单独提交新秒数，
        # 重新取得写锁后再核对时间。若时钟持续跳变，拒绝这次操作。
        floor = 0
        for _ in range(4):
            observed = cls._time(db)
            now = clock()
            if (observed < floor or type(now) not in (int, float)
                    or not 0 <= now < 2 ** 63):
                raise Missing
            floor = int(now)
            if floor <= observed:
                return observed
            db.execute("UPDATE run_clock_watermark SET observed=? WHERE id=1", (floor,))
            if cls._time(db) != floor:
                raise Missing
            db.commit()
            db.execute("BEGIN IMMEDIATE")
        raise Missing

    @staticmethod
    def _time(db):
        rows = db.execute("SELECT id,observed FROM run_clock_watermark LIMIT 2").fetchall()
        if (len(rows) != 1 or rows[0][0] != 1 or type(rows[0][1]) is not int
                or rows[0][1] < 0):
            raise Missing
        return rows[0][1]

    def create(self, scope):
        if not isinstance(scope, str) or not re.fullmatch("[0-9a-f]{64}", scope):
            raise ValueError("invalid_scope")
        run_id = "r_" + uuid4().hex
        with self._transaction() as db:
            db.execute("INSERT INTO runs(run_id,thread_id,scope,expires) VALUES (?,?,?,?)",
                       (run_id, "t_" + uuid4().hex, scope, self._time(db) + self.ttl))
        return Snapshot(run_id, "queued", 0)

    def _get(self, db, scope, run_id):
        row = db.execute("""SELECT * FROM runs WHERE scope=? AND run_id=?
                            AND schema_version=1 AND expires>?
                            AND typeof(expires)='integer' AND typeof(deadline)='integer'
                            AND typeof(epoch)='integer' AND typeof(revision)='integer'
                            AND revision BETWEEN 0 AND 9007199254740991
                            AND epoch BETWEEN 0 AND revision""",
                         (scope, run_id, self._time(db))).fetchone()
        if not row:
            raise Missing
        return row

    @staticmethod
    def _digest(row, payload):
        # 防止意外错配，不作为对不可信存储的认证。
        data = [row["run_id"], row["thread_id"], row["scope"], payload]
        return sha256(json.dumps(data).encode()).hexdigest()

    @classmethod
    def _payload(cls, row):
        payload = row["payload"]
        if not payload or row["digest"] != cls._digest(row, payload):
            raise ValueError("invalid_delivery")
        return payload

    def load(self, lease):
        with self._transaction() as db:
            return self._payload(self._current(db, lease))

    @classmethod
    def _view(cls, row):
        answer = json.loads(cls._payload(row))["answer"] if row["status"] == "completed" else ""
        return Snapshot(row["run_id"], row["status"], row["revision"], answer)

    def snapshot(self, scope, run_id):
        with self._transaction() as db:
            return self._view(self._get(db, scope, run_id))

    def acquire(self, scope, run_id, *, resume=False):
        with self._transaction() as db:
            row = self._get(db, scope, run_id)
            now = self._time(db)
            resumable = row["status"] == "paused" or (
                row["status"] == "running" and row["deadline"] <= now)
            if not (resumable if resume else row["status"] == "queued"):
                raise Conflict
            db.execute("""UPDATE runs SET status='running',epoch=epoch+1,revision=revision+1,
                          deadline=? WHERE run_id=?""", (now + self.lease_seconds, run_id))
            return Lease(run_id, row["thread_id"], scope, row["epoch"] + 1)

    def receipt(self, lease, status):
        """只返回与本次操作相符的已提交结果。"""
        with self._transaction() as db:
            row = self._get(db, lease.scope, lease.run_id)
            if (row["thread_id"] != lease.thread_id or row["epoch"] != lease.epoch
                    or row["status"] != status):
                raise Conflict
            return self._view(row)

    def _current(self, db, lease):
        row = self._get(db, lease.scope, lease.run_id)
        if (row["status"] != "running" or row["thread_id"] != lease.thread_id
                or type(lease.epoch) is not int or row["epoch"] != lease.epoch or row["deadline"] <= self._time(db)):
            raise Conflict
        return row

    def pause(self, lease):
        with self._transaction() as db:
            self._current(db, lease)
            db.execute("UPDATE runs SET status='paused',revision=revision+1 WHERE run_id=?",
                       (lease.run_id,))
            return self._view(self._get(db, lease.scope, lease.run_id))

    def stage(self, lease, payload):
        with self._transaction() as db:
            row = self._current(db, lease)
            if row["payload"] is not None:
                raise Conflict
            db.execute("UPDATE runs SET payload=?,digest=? WHERE run_id=?",
                       (payload, self._digest(row, payload), lease.run_id))

    def _terminal(self, db, row, status, effect=None):
        payload = row["payload"] if status == "completed" else None
        if status == "completed" and not payload:
            raise Conflict
        db.execute("UPDATE runs SET status=?,revision=revision+1,payload=?,effect=? WHERE run_id=?",
                   (status, payload, effect, row["run_id"]))
        return self._view(self._get(db, row["scope"], row["run_id"]))

    def cancel(self, scope, run_id):
        with self._transaction() as db:
            row = self._get(db, scope, run_id)
            if row["status"] in ("queued", "running", "paused"):
                return self._terminal(db, row, "cancelled")
            return self._view(row)

    def finish(self, lease, *, failed=False, remember=False):
        with self._transaction() as db:
            row = self._current(db, lease)
            effect = "pending" if remember and not failed else None
            return self._terminal(db, row, "failed" if failed else "completed", effect)

    def effect(self, scope, run_id):
        with self._transaction() as db:
            row = self._get(db, scope, run_id)
            if row["status"] != "completed":
                return None, None
            return row["effect"], self._payload(row) if row["effect"] == "pending" else None

    def acknowledge(self, scope, run_id, *, applied):
        with self._transaction() as db:
            row = self._get(db, scope, run_id)
            if row["status"] != "completed" or row["effect"] != "pending":
                return row["effect"]
            state = "applied" if applied else "rejected"
            db.execute("UPDATE runs SET effect=? WHERE run_id=?", (state, run_id))
            return state

    def purge(self):
        """同库小批次实验。无插件环境没有检查点表。"""
        with self._transaction() as db:
            now = self._time(db)
            for name in ("checkpoints", "writes"):
                if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                              (name,)).fetchone():
                    db.execute(f"DELETE FROM {name} WHERE thread_id IN "
                               "(SELECT thread_id FROM runs WHERE expires<=?)", (now,))
            return db.execute("DELETE FROM runs WHERE expires<=?", (now,)).rowcount
