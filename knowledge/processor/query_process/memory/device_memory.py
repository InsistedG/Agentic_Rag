"""手册页只保存显式设备选择。SQLite 保管签发密钥、版本、撤销标记和记录指针。"""
import hmac
import re
import sqlite3
from threading import RLock
from time import time
from uuid import uuid4

from .manager import check_version

TTL = 30 * 86400


class StaleVersion(Exception):
    pass


class DeviceMemory:
    def __init__(self, path, store, catalog, *, clock=time):
        self.store, self.catalog, self.clock = store, frozenset(catalog), clock
        self.lock = RLock()
        self.db = sqlite3.connect(path, check_same_thread=False, timeout=1)
        self.db.executescript("""
            PRAGMA secure_delete=ON;
            PRAGMA locking_mode=EXCLUSIVE;
            BEGIN EXCLUSIVE;
            CREATE TABLE IF NOT EXISTS heads (
                owner TEXT PRIMARY KEY, version INTEGER, slot TEXT, expires INTEGER);
            CREATE TABLE IF NOT EXISTS cleanup (
                owner TEXT, slot TEXT, PRIMARY KEY(owner,slot));
            CREATE TABLE IF NOT EXISTS issuer (
                id INTEGER PRIMARY KEY CHECK(id=1), secret BLOB NOT NULL);
            INSERT OR IGNORE INTO issuer VALUES (1, randomblob(32));
            COMMIT;
        """)
        self._secret = self.db.execute("SELECT secret FROM issuer WHERE id=1").fetchone()[0]

    def issue(self, profile, *, purpose=b''):
        payload = f"{profile}.{int(self.clock()) + TTL}"
        signature = hmac.digest(self._secret, purpose + payload.encode("ascii"), "sha256").hex()
        return f"{payload}.{signature}"

    def verify(self, token, *, purpose=b''):
        if not re.fullmatch(r"[a-f0-9]{64}\.[0-9]{1,12}\.[a-f0-9]{64}", token):
            return None
        profile, expiry, signature = token.split(".")
        expected = hmac.digest(self._secret, purpose + f"{profile}.{expiry}".encode("ascii"), "sha256").hex()
        if hmac.compare_digest(signature, expected) and self.clock() < int(expiry):
            return profile
        return None

    def _valid(self, items):
        return (type(items) is list and 1 <= len(items) <= 2
                and all(type(item) is str and item in self.catalog for item in items)
                and len(set(items)) == len(items))

    def _retire(self, owner, slot):
        self.db.execute("INSERT OR IGNORE INTO cleanup VALUES (?,?)", (owner, slot))
        self.db.execute("UPDATE heads SET version=version+1,slot='',expires=0 WHERE owner=? AND slot=?",
                        (owner, slot))

    def _sweep(self):
        with self.db:
            for owner, slot in self.db.execute(
                    "SELECT owner,slot FROM heads WHERE slot!='' AND expires<=?", (int(self.clock()),)).fetchall():
                self._retire(owner, slot)
        for owner, slot in self.db.execute("SELECT owner,slot FROM cleanup LIMIT 32").fetchall():
            try:
                self.store.remove(owner, slot)
            except Exception:
                continue  # 保留补偿任务，不恢复旧版，也不妨碍其他浏览器。
            with self.db:
                self.db.execute("DELETE FROM cleanup WHERE owner=? AND slot=?", (owner, slot))

    def _head(self, owner):
        if type(owner) is not str or not re.fullmatch("[0-9a-f]{64}", owner):
            raise PermissionError("invalid_owner")
        self._sweep()
        return self.db.execute("SELECT version,slot,expires FROM heads WHERE owner=?",
                               (owner,)).fetchone() or (0, "", 0)

    def read(self, owner):
        with self.lock:
            version, slot, expires = self._head(owner)
            items = self.store.get(owner, slot) if slot else []
            if slot and (not self._valid(items) or expires <= self.clock()):
                with self.db:
                    self._retire(owner, slot)
                version, _, expires = self._head(owner)
                items = []
            pending = self.db.execute("SELECT 1 FROM cleanup WHERE owner=?", (owner,)).fetchone()
            return {"version": version, "items": items, "expires": expires, "pending": bool(pending)}

    def change(self, owner, expected, items):
        check_version(expected)
        if type(items) is not list or (items and not self._valid(items)):
            raise ValueError("invalid_devices")
        with self.lock:
            version, old, _ = self._head(owner)
            if version != expected:
                raise StaleVersion
            slot = ""
            if items:
                slot = uuid4().hex
                # 先记录悬挂写入。写成功但进程崩溃时，可按此唯一批次补偿。
                with self.db:
                    self.db.execute("INSERT INTO cleanup VALUES (?,?)", (owner, slot))
                self.store.put(owner, slot, items)
                if self.store.get(owner, slot) != items:
                    raise RuntimeError("unconfirmed_memory")
            with self.db:
                if old:
                    self._retire(owner, old)
                self.db.execute("INSERT OR REPLACE INTO heads VALUES (?,?,?,?)",
                                (owner, version + 1, slot, int(self.clock()) + TTL if slot else 0))
                self.db.execute("DELETE FROM cleanup WHERE owner=? AND slot=?", (owner, slot))
            return self.read(owner)

    def close(self):
        with self.lock:
            self.db.close()
