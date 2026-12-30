"""TEST-472 / SC-472，TEST-473 / SC-473。真实 SDK、多次重开和撤销，固定嵌入。"""
import os
from pathlib import Path
import secrets
import socket
import sys
from tempfile import TemporaryDirectory


def probe(root):
    from langchain_core.embeddings import Embeddings
    from knowledge.processor.query_process.memory.device_memory import DeviceMemory
    from knowledge.processor.query_process.memory.mem0_devices import Mem0Devices
    from knowledge.processor.query_process.memory.profile_memory import ProfileMemory

    class Fixed(Embeddings):
        def embed_query(self, text):
            return [0.5, 0.8, 0.1, 0.3]

        def embed_documents(self, texts):
            return [self.embed_query(text) for text in texts]

    attempts = []

    def deny(*args, **kwargs):
        attempts.append(1)
        raise RuntimeError("offline")

    socket.socket.connect = socket.getaddrinfo = deny
    a, b = secrets.token_hex(32), secrets.token_hex(32)
    question = "按我的接口偏好怎么连接电脑？"
    for stage in range(3):
        store = Mem0Devices(root, Fixed(), dimensions=4)
        devices = DeviceMemory(root / "db", store, ())
        try:
            p = ProfileMemory(devices)
            if stage == 0:
                for owner, value in ((a, "HDMI"), (b, "DP")):
                    p.change(owner, 0, "enable")
                    p.change(owner, 1, "learn", {"port": value, "budget": "2500"})
            elif stage == 1:
                assert p.recall(a, 2, question) == {"port": "HDMI"}
                p.change(a, 2, "learn", {"port": "VGA"})
                assert p.recall(a, 3, question) == {"port": "VGA"}
                assert p.recall(b, 2, question) == {"port": "DP"}
                assert not p.change(a, 3, "clear")["pending"]
            else:
                assert p.read(a)["facts"] == [] and p.recall(a, 4, question) == {}
                assert not store.search_profile(a, question)
                assert p.recall(b, 2, question) == {"port": "DP"}
                assert not p.change(b, 2, "disable")["pending"]
        finally:
            devices.close()
        print("profile stage", stage, "ok")
    assert not attempts and not any(root.rglob("history.db"))
    for path in root.rglob("*"):
        if path.is_file():
            assert all(marker not in path.read_bytes() for marker in (b"HDMI", b"VGA", b"2500"))
    print("PROFILE PROBE OK")


if __name__ == "__main__":
    if not __debug__ or sys.argv[1:] != ["--synthetic"]:
        raise SystemExit("use --synthetic")
    with TemporaryDirectory(prefix="profile-probe-") as folder:
        os.environ.update(MEM0_TELEMETRY="False", MEM0_DIR=str(Path(folder) / "sdk"))
        probe(Path(folder))
