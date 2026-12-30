"""TEST-219 / SC-219 完成后补偿发生故障，只有可复核的终态能交付。"""
from contextlib import closing
from dataclasses import replace
import sqlite3

import pytest

from knowledge.api import query_access
from knowledge.processor.query_process.memory.contracts import Access
from knowledge.test.query.test_recovery_api import BASE, _post, api, read, start


def _owner():
    row, = query_access._controls().docs.values()
    return Access(query_access.session_for(row["actor"], row["_id"]))


@pytest.mark.parametrize("paused", [False, True])
@pytest.mark.parametrize("fault", ["provider_before", "provider_after", "ack_before", "ack_after"])
def test_effect_delivery_committed(api, monkeypatch, paused, fault):
    """TEST-219 / SC-219 首次和恢复后丢失确认，调用方仍能取得运行号，待办最多生效一次。"""
    state = api.app.state
    manager = state.manager
    store, memory = manager.store, manager.memory
    previous = start(api, "a1") if paused else None
    provider_write, acknowledge = memory.provider.write, store.acknowledge
    writes = []

    def write(scope, expected, source, *args):
        writes.append((scope, expected, source))
        if fault == "provider_before" and len(writes) == 1:
            raise RuntimeError("PRIVATE_PROVIDER")
        receipt = provider_write(scope, expected, source, *args)
        if fault == "provider_after" and len(writes) == 1:
            raise RuntimeError("PRIVATE_RECEIPT")
        return receipt

    def ack(*args, **kwargs):
        if fault == "ack_before":
            raise RuntimeError("PRIVATE_ACK")
        receipt = acknowledge(*args, **kwargs)
        if fault == "ack_after":
            raise RuntimeError("PRIVATE_COMMIT")
        return receipt

    monkeypatch.setattr(memory.provider, "write", write)
    with monkeypatch.context() as patch:
        patch.setattr(store, "acknowledge", ack)
        if paused:
            done = _post(api, BASE + "/" + previous["run_id"] + "/resume", {})
            assert done["run_id"] == previous["run_id"]
        else:
            done = start(api, "a1", False)
    rid = done["run_id"]
    assert done["status"] == "completed" and "原片" in done["answer"]
    access = _owner()
    assert store.effect(access.session.scope, rid)[0] == ("applied" if fault == "ack_after" else "pending")
    assert memory.read(access).version == (0 if fault == "provider_before" else 1)
    path = BASE + "/" + rid
    assert read(api, path) == _post(api, path + "/resume", {}) == done
    assert len(writes) == 1
    assert manager.compensate(access, rid) == manager.compensate(access, rid) == "applied"
    assert len(writes) == (1 if fault == "ack_after" else 2) and len(set(writes)) == 1
    assert memory.read(access).version == 1 and memory.read(access).source == writes[0][2]
    assert state.lab.calls["embedding"] == 1 and len(state.advances) == 1 + paused


@pytest.mark.parametrize("damage,status", [
    ("revoked", 404), ("expired", 404), ("scope", 404), ("epoch", 409), ("thread", 409),
    ("wrong_answer", 409), ("wrong_id", 409), ("wrong_revision", 409), ("wrong_status", 409),
    ("lost_receipt", 503), ("timeout_expiry", 404), ("after_ack_expiry", 404),
])
def test_effect_delivery_refuses_invalid_receipt(api, monkeypatch, damage, status):
    """TEST-219 / SC-219 补偿异常不能扩大权限，也不能把无法复核的另一笔收据交给调用方。"""
    state = api.app.state
    manager = state.manager
    store = manager.store
    now = [100]
    store.clock = lambda: now[0]
    receipt, acknowledge = store.receipt, store.acknowledge

    def read_receipt(lease, expected):
        original = receipt(lease, expected)
        if damage == "lost_receipt":
            raise sqlite3.OperationalError("PRIVATE_RECEIPT")
        changes = {
            "wrong_answer": dict(answer="PRIVATE_ANSWER"), "wrong_id": dict(run_id="r_" + "0" * 32),
            "wrong_revision": dict(revision=original.revision + 1), "wrong_status": dict(status="paused"),
        }
        return replace(original, **changes[damage]) if damage in changes else original

    def fail(*args, **kwargs):
        if damage == "revoked":
            row, = query_access._controls().docs.values()
            row["generation"] += 1
        elif damage in ("expired", "timeout_expiry"):
            now[0] += store.ttl
            if damage == "timeout_expiry":
                raise TimeoutError("PRIVATE_TIMEOUT")
        elif damage in ("scope", "epoch", "thread"):
            with closing(sqlite3.connect(store.path)) as db, db:
                db.execute({
                    "scope": "UPDATE runs SET scope='other'",
                    "epoch": "UPDATE runs SET epoch=epoch+1",
                    "thread": "UPDATE runs SET thread_id='other'",
                }[damage])
        raise RuntimeError("PRIVATE_PROVIDER")

    def expire_after_ack(*args, **kwargs):
        value = acknowledge(*args, **kwargs)
        now[0] += store.ttl
        return value

    monkeypatch.setattr(store, "receipt", read_receipt)
    if damage == "after_ack_expiry":
        monkeypatch.setattr(store, "acknowledge", expire_after_ack)
    else:
        monkeypatch.setattr(manager.memory.provider, "write", fail)
    response = api.post(BASE, json={"sample": "a1", "pause": False})
    assert response.status_code == status and set(response.json()) == {"detail"}
    assert "PRIVATE" not in response.text and "原片" not in response.text
    assert state.lab.calls["embedding"] == 1 and len(state.advances) == 1
