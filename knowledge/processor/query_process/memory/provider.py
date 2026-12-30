"""受控候选 Provider，仅使用独立的 SQLite 文件或内存。"""
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from threading import RLock
from typing import Protocol
import sqlite3

from .contracts import Scope, Source, Target


@dataclass(frozen=True)
class Snapshot:
    version: int = 0
    target: Target | None = None
    source: Source | None = None
    expires: int = 0


@dataclass(frozen=True)
class Receipt:
    status: str
    version: int


class Provider(Protocol):
    def suspend(self, scope: Scope) -> None: ...

    def claim(self, scope: Scope, event: str) -> bool: ...

    def forget(self, scope: Scope, expected: int, request_id: str) -> Receipt: ...

    def read(self, scope: Scope, now: int) -> Snapshot: ...

    def write(self, scope: Scope, expected: int, source: Source,
              target: Target, now: int, ttl: int) -> Receipt: ...


class LocalProvider:
    # 连接已关闭时无法在库内记账。同进程按文件和作用域共用失效标记，
    # 由下一次成功的事务推进版本。内存库之间完全独立。
    _offline = set()
    _offline_claims = {}
    _locks = tuple(RLock() for _ in range(64))

    def __init__(self, path=":memory:"):
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        file = self._db.execute("PRAGMA database_list").fetchone()[2]
        self._path = Path(file).resolve() if file else None
        self._suspended = self._offline if file else set()
        self._pending_claims = self._offline_claims if file else {}
        self._lock = RLock()
        self._db.executescript("""
            PRAGMA secure_delete = ON;
            CREATE TABLE IF NOT EXISTS memory_heads (
                scope TEXT PRIMARY KEY, version INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS memory_values (
                scope TEXT NOT NULL, version INTEGER NOT NULL, content TEXT NOT NULL,
                source TEXT NOT NULL, expires INTEGER NOT NULL, PRIMARY KEY(scope, version)
            );
            CREATE TABLE IF NOT EXISTS memory_receipts (
                scope TEXT NOT NULL, event TEXT NOT NULL, digest TEXT NOT NULL,
                version INTEGER NOT NULL, PRIMARY KEY(scope, event)
            );
        """)

    def close(self):
        with self._lock:
            self._db.close()

    def _scope_lock(self, key):
        return self._locks[hash(key) % len(self._locks)]

    def suspend(self, scope):
        with self._scope_lock(scope.key):
            self._suspended.add((self._path, scope.key))

    def claim(self, scope, event):
        """本轮来源只允许解释一次，独立于是否写入目标。"""
        fence = (self._path, scope.key)
        insert = "INSERT INTO memory_receipts VALUES (?, ?, '', 0) ON CONFLICT(scope,event) DO NOTHING"
        with self._scope_lock(scope.key):
            pending = self._pending_claims.get(fence, ())
            if event in pending:
                return False
            try:
                with self._transaction() as db:
                    # 断库降级期间只保留来源指纹，恢复后先补记旧来源。
                    if pending:
                        db.executemany(insert, [(scope.key, "turn:" + key) for key in pending])
                    accepted = db.execute(insert, (scope.key, "turn:" + event)).rowcount == 1
            except sqlite3.Error:
                self._pending_claims.setdefault(fence, set()).add(event)
                raise
            self._pending_claims.pop(fence, None)
            return accepted

    @contextmanager
    def _transaction(self):
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                yield self._db
                self._db.commit()
            except BaseException:
                self._db.rollback()
                raise

    @staticmethod
    def _version(db, key):
        row = db.execute("SELECT version FROM memory_heads WHERE scope=?", (key,)).fetchone()
        return row[0] if row else 0

    @contextmanager
    def _active(self, key, now):
        """先提交到期或失效水位，另起事务清理。清理失败保留版本供下次读写补偿。"""
        fence = (self._path, key)
        with self._scope_lock(key):
            with self._transaction() as db:
                version = self._version(db, key)
                expired = db.execute(
                    "SELECT 1 FROM memory_values WHERE scope=? AND version=? AND expires<=?",
                    (key, version, now)).fetchone()
                if expired or fence in self._suspended:
                    version += 1
                    db.execute("INSERT OR REPLACE INTO memory_heads VALUES (?,?)", (key, version))
                    db.execute("INSERT OR REPLACE INTO memory_receipts VALUES (?, 'cleanup', '', ?)",
                               (key, version))
                pending = db.execute(
                    "SELECT version FROM memory_receipts WHERE scope=? AND event='cleanup'",
                    (key,)).fetchone()
                yield db, version
            self._suspended.discard(fence)
        if pending:
            with self._transaction() as db:
                db.execute("DELETE FROM memory_values WHERE scope=? AND version<?", (key, pending[0]))
                db.execute("DELETE FROM memory_receipts WHERE scope=? AND event='cleanup' AND version=?",
                           (key, pending[0]))

    def read(self, scope, now):
        with self._active(scope.key, now) as (db, version):
            row = db.execute(
                "SELECT content,source,expires FROM memory_values WHERE scope=? AND version=?",
                (scope.key, version)).fetchone()
            if not row:
                return Snapshot(version)
            return Snapshot(version, Target.model_validate_json(row[0]),
                            Source.model_validate_json(row[1]), row[2])

    def write(self, scope, expected, source, target, now, ttl):
        key = scope.key
        data, origin = target.model_dump_json(), source.model_dump_json()
        event = sha256(("write:" + origin).encode()).hexdigest()
        digest = sha256(f"{expected}:{data}".encode()).hexdigest()
        with self._active(key, now) as (db, current):
            old = db.execute("SELECT digest,version FROM memory_receipts WHERE scope=? AND event=?",
                             (key, event)).fetchone()
            if old:
                return Receipt("duplicate" if old[0] == digest else "conflict", old[1])
            if current != expected:
                return Receipt("conflict", current)
            version = current + 1
            db.execute("INSERT OR REPLACE INTO memory_heads VALUES (?,?)", (key, version))
            db.execute("DELETE FROM memory_values WHERE scope=?", (key,))
            db.execute("INSERT INTO memory_values VALUES (?,?,?,?,?)",
                       (key, version, data, origin, now + ttl))
            db.execute("INSERT INTO memory_receipts VALUES (?,?,?,?)", (key, event, digest, version))
            return Receipt("written", version)

    def forget(self, scope, expected, request_id):
        """第一笔事务使旧内容不可见。第二笔仅补偿之前指定的版本。"""
        key = scope.key
        event = sha256(("forget:" + request_id).encode()).hexdigest()
        version = expected + 1
        with self._transaction() as db:
            old = db.execute("SELECT version FROM memory_receipts WHERE scope=? AND event=?",
                             (key, event)).fetchone()
            if old:
                if version != old[0]:
                    return Receipt("conflict", old[0])
            else:
                current = self._version(db, key)
                if current != expected:
                    return Receipt("conflict", current)
                db.execute("INSERT OR REPLACE INTO memory_heads VALUES (?,?)", (key, version))
                db.execute("INSERT INTO memory_receipts VALUES (?,?,?,?)", (key, event, "", version))
        try:
            with self._transaction() as db:
                db.execute("DELETE FROM memory_values WHERE scope=? AND version<?", (key, version))
                if db.execute("SELECT 1 FROM memory_values WHERE scope=? AND version<?",
                              (key, version)).fetchone():
                    return Receipt("pending", version)
        except sqlite3.Error:
            return Receipt("pending", version)
        return Receipt("forgotten", version)

    def purge(self, revoked_scope):
        """仅供会话撤销回调清理已停用的旧代次，参数不得来自请求体。"""
        with self._transaction() as db:
            for table in ("memory_values", "memory_receipts", "memory_heads"):
                db.execute(f"DELETE FROM {table} WHERE scope=?", (revoked_scope,))
                if db.execute(f"SELECT 1 FROM {table} WHERE scope=?", (revoked_scope,)).fetchone():
                    raise RuntimeError("purge_pending")
        with self._scope_lock(revoked_scope):
            self._suspended.discard((self._path, revoked_scope))
            self._pending_claims.pop((self._path, revoked_scope), None)
