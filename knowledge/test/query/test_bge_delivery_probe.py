"""TEST-280 / SC-280 显式模式与子进程的离线边界。"""
import json
from pathlib import Path
import subprocess
import sys

import pytest

from knowledge.test.query import bge_probe


@pytest.mark.parametrize("delivery", [False, True])
def test_bge_delivery_probe_mode(monkeypatch, tmp_path, capsys, delivery):
    calls = []

    def worker(stage, root, temp, data=None):
        calls.append((stage, root, data))
        return {"payload": 10} if stage.startswith("encode") else {"release": False}

    monkeypatch.setattr(bge_probe, "worker", worker)
    monkeypatch.setattr(bge_probe, "check_models", lambda root: None)
    monkeypatch.setattr(sys, "argv", ["probe", str(tmp_path)] + (["--delivery"] if delivery else []))
    assert bge_probe.main() == 0
    suffix = "-delivery" if delivery else ""
    assert calls == [("encode" + suffix, tmp_path, None), ("rank" + suffix, tmp_path, {"payload": 10})]
    assert json.loads(capsys.readouterr().out)["release"] is False


def test_bge_delivery_probe_socketpair(tmp_path):
    """直接访问同一个回环地址仍然被拒绝，仅标准库的唤醒管道放行。"""
    path = Path(bge_probe.__file__).resolve()
    code = """
import runpy, socket, sys
offline = runpy.run_path(sys.argv[1])["_offline"]
sys.addaudithook(offline)
a, b = socket.socketpair()
with a, b:
    a.sendall(b"t")
    assert b.recv(1) == b"t"
    with socket.socket() as other:
        try:
            other.connect(("127.0.0.1", 1))
        except RuntimeError as exc:
            assert str(exc) == "offline_only"
        else:
            raise AssertionError("unexpected_connection")
"""
    proc = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", "-c", code, str(path)],
                          cwd=tmp_path, capture_output=True, timeout=20)
    assert proc.returncode == 0, proc.stderr.decode("utf-8", errors="replace")[-500:]


@pytest.mark.parametrize("host", ["127.0.0.1", "::1", "localhost", "example.invalid"])
def test_bge_delivery_probe_no_network(host):
    with pytest.raises(RuntimeError, match="offline_only"):
        bge_probe._offline("socket.connect", (object(), (host, 80)))
