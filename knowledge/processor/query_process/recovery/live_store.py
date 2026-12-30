"""独立手册任务库。只有持有本轮浏览器凭据的调用者能打开任务数据。"""
import base64
from contextlib import closing
from hashlib import sha256
import json
import re
import sqlite3
from uuid import uuid4

from .store import Conflict, Missing, TaskStore


def scope(key):
    if type(key) is not str or not re.fullmatch("[0-9a-f]{64}", key):
        raise Missing
    return sha256(bytes.fromhex(key)).hexdigest()


class LiveStore(TaskStore):
    def __init__(self, path, *, ttl=1800, capacity=64, **opts):
        super().__init__(path, ttl=ttl, lease_seconds=60, **opts)
        # 在允许订阅前完成日志模式切换，避免首次 Saver.setup 与并发快照争抢排他锁。
        with closing(sqlite3.connect(self.path)) as db:
            if db.execute("PRAGMA journal_mode=WAL").fetchone() != ("wal",):
                raise sqlite3.OperationalError("wal_unavailable")
        self.capacity = capacity

    @staticmethod
    def _box(key):
        from cryptography.fernet import Fernet
        return Fernet(base64.urlsafe_b64encode(bytes.fromhex(key)))

    @classmethod
    def _seal(cls, key, rid, step, body):
        raw = json.dumps([1, rid, step, body], ensure_ascii=False, allow_nan=False).encode()
        if len(raw) > 2_000_000:
            raise ValueError("capacity")
        return cls._box(key).encrypt(raw).decode()

    @classmethod
    def _open(cls, key, row):
        entry = json.loads(cls._payload(row))
        version, rid, step, body = json.loads(cls._box(key).decrypt(entry["answer"].encode()))
        if version != 1 or rid != row["run_id"] or step != entry["step"]:
            raise Conflict
        return body

    def reserve(self, key, body):
        self.purge()
        owner, rid, thread = scope(key), "r_" + uuid4().hex, "t_" + uuid4().hex
        box = self._seal(key, rid, 0, body)
        with self._transaction() as db:
            if db.execute("SELECT count(*) FROM runs").fetchone()[0] >= self.capacity:
                raise Conflict
            db.execute("INSERT INTO runs(run_id,thread_id,scope,expires) VALUES (?,?,?,?)",
                       (rid, thread, owner, self._time(db) + self.ttl))
            self._write(db, self._get(db, owner, rid), dict(answer=box, step=0, active=False))
        return rid

    def _write(self, db, row, data):
        payload = json.dumps(data)
        db.execute("UPDATE runs SET payload=?, digest=?, revision=revision+1 WHERE run_id=?",
                   (payload, self._digest(row, payload), row["run_id"]))

    def view(self, key, rid):
        with self._transaction() as db:
            row = self._get(db, scope(key), rid)
            status = row["status"]
            if status == "running" and row["deadline"] <= self._time(db):
                status = "interrupted"
            entry = json.loads(self._payload(row)) if row["payload"] else {}
            result = dict(run_id=rid, status=status, revision=row["revision"], step=entry.get("step", 0))
            if status == "completed":
                body = self._open(key, row)
                result.update(data=body["result"], items=body["items"])
            return result

    def completed(self, key, rid):
        with self._transaction() as db:
            row = self._get(db, scope(key), rid)
            if row["status"] != "completed":
                raise Conflict
            return self._open(key, row), row["effect"]

    def check(self, lease):
        with self._transaction() as db:
            self._current(db, lease)

    def claim(self, key, rid):
        status = self.view(key, rid)["status"]
        return self.acquire(scope(key), rid, resume=status != "queued")

    def begin(self, lease, step):
        with self._transaction() as db:
            row = self._current(db, lease)
            data = json.loads(self._payload(row))
            if data["active"] or data["step"] != step:
                raise Conflict
            self._write(db, row, dict(data, active=True))

    def stop(self, key, rid):
        self.cancel(scope(key), rid)
        return self.view(key, rid)

    def state(self, key, lease):
        with self._transaction() as db:
            row = self._current(db, lease)
            data = json.loads(self._payload(row))
            if scope(key) != lease.scope or data["active"]:
                raise Conflict
            return data, self._open(key, row)

    def save(self, key, lease, step, body):
        box = self._seal(key, lease.run_id, step, body)
        with self._transaction() as db:
            row = self._current(db, lease)
            data = json.loads(self._payload(row))
            if scope(key) != lease.scope or not data["active"] or data["step"] + 1 != step:
                raise Conflict
            data = dict(answer=box, step=step, active=False)
            self._write(db, row, data)
            return data
