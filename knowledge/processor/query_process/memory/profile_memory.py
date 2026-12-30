"""长期购物偏好。授权及生效指针在本机事务内，偏好内容只存 Mem0。"""
import re
from uuid import uuid4

from .device_memory import StaleVersion, TTL
from .manager import check_version
from .profile_facts import LABELS, normalize, relevant


class ProfileMemory:
    def __init__(self, devices):
        self.devices = devices
        self.db, self.store = devices.db, devices.store
        self.lock, self.clock = devices.lock, devices.clock
        with self.lock:
            self.db.executescript("""
                CREATE TABLE IF NOT EXISTS profiles (
                    owner TEXT PRIMARY KEY, version INTEGER NOT NULL, enabled INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS manual_run_receipts (
                    run TEXT PRIMARY KEY, owner TEXT NOT NULL, version INTEGER NOT NULL, expires INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS profile_fields (
                    owner TEXT NOT NULL, field TEXT NOT NULL, slot TEXT UNIQUE NOT NULL,
                    source TEXT NOT NULL, updated INTEGER NOT NULL, expires INTEGER NOT NULL,
                    PRIMARY KEY(owner,field));
            """)

    def _remove(self, owner, field, slot):
        self.db.execute("INSERT OR IGNORE INTO cleanup VALUES (?,?)", (owner, slot))
        self.db.execute("DELETE FROM profile_fields WHERE owner=? AND field=? AND slot=?", (owner, field, slot))

    def _state(self, owner):
        if type(owner) is not str or not re.fullmatch("[0-9a-f]{64}", owner):
            raise PermissionError("invalid_owner")
        # 同一锁保护设备与偏好两条路径，后台补偿不能碰到未提交的向量。
        with self.db:
            expired = self.db.execute(
                "SELECT owner,field,slot FROM profile_fields WHERE expires<=?", (int(self.clock()),)).fetchall()
            for user, field, slot in expired:
                self._remove(user, field, slot)
            for user in {row[0] for row in expired}:
                self.db.execute("UPDATE profiles SET version=version+1 WHERE owner=?", (user,))
        self.devices._sweep()
        ver, active = self.db.execute("SELECT version,enabled FROM profiles WHERE owner=?",
                                      (owner,)).fetchone() or (0, 0)
        rows = self.db.execute(
            "SELECT field,slot,source,updated,expires FROM profile_fields WHERE owner=? ORDER BY field",
            (owner,)).fetchall() if active else []
        return ver, bool(active), {key: (slot, src, at, exp) for key, slot, src, at, exp in rows}

    @staticmethod
    def _decode(key, data):
        prefix = LABELS[key] + "："
        if (type(data) is not list or len(data) != 1 or type(data[0]) is not str
                or not data[0].startswith(prefix)):
            raise RuntimeError("missing_profile_record")
        value = data[0][len(prefix):]
        if normalize(key, value) != value:
            raise RuntimeError("invalid_profile_record")
        return value

    def overview(self, owner):
        """即使向量读取故障，浏览器仍可凭版本清空或停用，不返回部分结果。"""
        with self.lock:
            try:
                return self.read(owner)
            except Exception:
                version, enabled, _ = self._state(owner)
                return dict(version=version, enabled=enabled, facts=[], unavailable=True)

    def read(self, owner):
        with self.lock:
            version, enabled, fields = self._state(owner)
            facts = []
            for key, (slot, source, updated, expires) in fields.items():
                value = self._decode(key, self.store.get(owner, slot))
                facts.append(dict(key=key, label=LABELS[key], value=value, source=source,
                                  updated=updated, expires=expires))
            if any(row["expires"] <= self.clock() for row in facts):
                return self.read(owner)
            pending = self.db.execute("SELECT 1 FROM cleanup WHERE owner=?", (owner,)).fetchone()
            return dict(version=version, enabled=enabled, facts=facts, pending=bool(pending))

    def receipt(self, owner, run):
        with self.lock, self.db:
            self.db.execute("DELETE FROM manual_run_receipts WHERE expires<=?", (int(self.clock()),))
            row = self.db.execute("SELECT version FROM manual_run_receipts WHERE owner=? AND run=?",
                                  (owner, run)).fetchone()
            return row[0] if row else None

    def change(self, owner, version, action, values=None, *, cancelled=None, run=None):
        def ensure_active():
            if cancelled is not None and cancelled.is_set():
                raise ValueError("cancelled")

        ensure_active()
        check_version(version)
        if action in ("edit", "learn", "forget"):
            if type(values) is not dict or not values or not values.keys() <= LABELS.keys():
                raise ValueError("invalid_fields")
            if action == "forget":
                if any(v is not None for v in values.values()):
                    raise ValueError("invalid_forget")
            else:
                values = {key: normalize(key, value) for key, value in values.items()}
        elif action not in ("enable", "clear", "disable") or values is not None:
            raise ValueError("invalid_action")
        with self.lock:
            current, enabled, fields = self._state(owner)
            if run is not None:
                if action != "learn" or not re.fullmatch(r"r_[0-9a-f]{32}", run):
                    raise ValueError("invalid_run")
                if self.receipt(owner, run) is not None:
                    raise StaleVersion
            if current != version:
                raise StaleVersion
            if not enabled and action != "enable":
                raise PermissionError("no_consent")
            if action == "enable" and enabled:
                return self.read(owner)
            changes = {key: None for key in fields} if action in ("disable", "clear") else (values or {})
            new = {}
            for key, value in changes.items():
                if value is None:
                    if key in fields:
                        new[key] = None
                    continue
                data = [LABELS[key] + "：" + value]
                if key in fields and self.store.get(owner, fields[key][0]) == data:
                    continue
                slot = uuid4().hex
                # 写入前登记补偿。任一字段失败都保留整组旧指针，下一请求回收孤立向量。
                with self.db:
                    self.db.execute("INSERT INTO cleanup VALUES (?,?)", (owner, slot))
                ensure_active()
                self.store.put(owner, slot, data)
                ensure_active()
                if self.store.get(owner, slot) != data:
                    raise RuntimeError("unconfirmed_profile")
                new[key] = slot
            if new or action in ("enable", "disable", "clear"):
                now = int(self.clock())
                with self.db:
                    for key, slot in new.items():
                        if key in fields:
                            self._remove(owner, key, fields[key][0])
                        if slot:
                            source = "dialog" if action == "learn" else "manual"
                            self.db.execute("INSERT INTO profile_fields VALUES (?,?,?,?,?,?)",
                                            (owner, key, slot, source, now, now + TTL))
                            self.db.execute("DELETE FROM cleanup WHERE owner=? AND slot=?", (owner, slot))
                    self.db.execute("INSERT OR REPLACE INTO profiles VALUES (?,?,?)",
                                    (owner, version + 1, int(action != "disable")))
                    if run is not None:
                        self.db.execute("INSERT INTO manual_run_receipts VALUES (?,?,?,?)",
                                        (run, owner, version + 1, now + 1800))
                    # 生效指针与版本一起回滚，暂存的向量仍由原补偿记录回收。
                    ensure_active()
            return self.read(owner)

    def recall(self, owner, version, question):
        check_version(version)
        with self.lock:
            current, enabled, fields = self._state(owner)
            if version != current:
                raise StaleVersion
            if not enabled:
                raise PermissionError("no_consent")
            allowed = relevant(question)
            slots = {fields[key][0]: key for key in allowed if key in fields}
            if not slots:
                return {}
            query = question + " " + " ".join(LABELS[key] for key in allowed)
            hits = self.store.search_profile(owner, query)
            chosen = {}
            for slot, data, score in sorted(hits, key=lambda row: -row[2]):
                if slot not in slots or score < 0.1:
                    continue
                key = slots[slot]
                if data != self.store.get(owner, slot):
                    raise RuntimeError("stale_hit")
                chosen[key] = self._decode(key, data)
                if len(chosen) == 3:
                    break
            return {key: value for key, value in chosen.items() if fields[key][3] > self.clock()}
