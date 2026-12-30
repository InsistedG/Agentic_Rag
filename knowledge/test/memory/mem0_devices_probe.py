"""TEST-469 / SC-469 · 真实 Mem0 双进程重启及删除探测。只操作临时合成资料。"""
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
from tempfile import TemporaryDirectory


def stage(root, action, marker):
    from langchain_core.embeddings import Embeddings
    from knowledge.processor.query_process.memory.device_memory import DeviceMemory
    from knowledge.processor.query_process.memory.mem0_devices import Mem0Devices
    import socket

    class Fixed(Embeddings):
        def embed_query(self, text):
            return [1.0, 0.1, 0.2, 0.3]

        def embed_documents(self, texts):
            return [self.embed_query(x) for x in texts]

    def block(*args, **kwargs):
        raise AssertionError("unexpected network")

    socket.socket.connect = socket.getaddrinfo = block
    store = Mem0Devices(root, Fixed(), dimensions=4)
    items = ["SYNTHETIC_DEVICE_" + marker + suffix for suffix in ("_A", "_B", "_C")]
    m = DeviceMemory(root / "heads.db", store, items)
    a, b = "1" * 64, "2" * 64
    try:
        if action == "save":
            assert m.change(a, 0, items[:1])["items"] == items[:1]
            assert m.change(b, 0, items[2:])["items"] == items[2:]
        elif action == "correct":
            assert m.read(a)["items"] == items[:1]
            assert m.change(a, 1, items[1:2])["items"] == items[1:2]
            assert m.read(b)["items"] == items[2:]
        elif action == "forget":
            assert m.read(a)["items"] == items[1:2]
            assert not m.change(a, 2, [])["pending"]
            assert not m.read(a)["items"]
        else:
            assert m.read(a) == dict(items=[], version=3, expires=0, pending=False)
            assert m.read(b)["items"] == items[2:]
    finally:
        m.close()


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("assertions required")
    if sys.argv[1:] == ["--synthetic"]:
        with TemporaryDirectory(prefix="manual-mem0-") as folder:
            root = Path(folder)
            marker = secrets.token_hex(12)
            env = dict(os.environ, MEM0_DIR=str(root / "sdk"), MEM0_TELEMETRY="False")
            for action, expected in (("save", "AC"), ("correct", "BC"), ("forget", "C"), ("reopen", "C")):
                subprocess.run([sys.executable, "-B", "-m", "knowledge.test.memory.mem0_devices_probe",
                                action, folder, marker], check=True, env=env, timeout=70)
                files = [p for p in root.rglob("*") if p.is_file()]
                hits = "".join(x for x in "ABC" if any((marker + "_" + x).encode() in p.read_bytes() for p in files))
                assert hits == expected, (action, hits)
                assert not any(p.name == "history.db" for p in files)
                print(json.dumps({"stage": action, "present": hits, "files": len(files)}))
    elif len(sys.argv) == 4 and sys.argv[1] in ("save", "correct", "forget", "reopen"):
        folder = Path(sys.argv[2])
        if not folder.name.startswith("manual-mem0-") or folder / "sdk" != Path(os.environ["MEM0_DIR"]):
            raise SystemExit("isolated directory required")
        stage(folder, sys.argv[1], sys.argv[3])
    else:
        raise SystemExit("use --synthetic")
