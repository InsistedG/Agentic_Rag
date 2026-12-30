"""RAGAS 0.4.3 的 ID 评分只在隔离子进程执行，不配置外部模型。"""
import json
import os
from pathlib import Path
import subprocess
import sys


def _probe():
    import math
    import socket
    from importlib.metadata import version
    from unittest.mock import patch

    base = Path.cwd()
    requests = []

    def audit(event, args):
        if event in {"socket.connect", "socket.bind", "socket.getaddrinfo", "socket.gethostbyname",
                     "socket.getnameinfo", "socket.sendto"}:
            frame = sys._getframe(1).f_code
            if frame is getattr(socket.socketpair, "__code__", None):
                return  # Windows asyncio 自唤醒使用标准库回环对。
            if event == "socket.bind" and args[1] == ("::1", 0) and frame.co_name == "_has_ipv6":
                raise OSError("offline")  # urllib3 探测本机能力。
            requests.append(event)
            raise OSError("offline")
        if event == "open" and isinstance(args[0], str):
            name = Path(args[0])
            write = args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT)
            profile = name.name.lower() in {".env", "_netrc", ".netrc", "uuid.json"}
            if (write or profile) and name != Path(os.devnull) and not name.resolve().is_relative_to(base):
                raise PermissionError("profile_disabled")

    sys.addaudithook(audit)
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
    with patch("appdirs.user_data_dir", return_value=str(base / "profile")):
        from knowledge.evaluation.agent_id_metrics import IdCase, evaluate_ids
        from ragas import SingleTurnSample
        from ragas._analytics import do_not_track, _analytics_batcher
        from ragas.metrics import IDBasedContextPrecision, IDBasedContextRecall

        assert version("ragas") == "0.4.3" and do_not_track()
        metrics = IDBasedContextPrecision(), IDBasedContextRecall()
        calls = 0

        def score(ids, gold):
            nonlocal calls
            calls += 1
            sample = SingleTurnSample(retrieved_context_ids=ids, reference_context_ids=gold)
            raw = (metric.single_turn_score(sample) for metric in metrics)
            return tuple(float(value) if math.isfinite(value) else None for value in raw)

        try:
            a, b, c = "9007199254740993", "9007199254740992", "9223372036854775807"
            cases = [
                ([a, b], [a, b], (1., 1.)),
                ([a, c], [a, b], (.5, .5)),
                ([a, a, c], [a], (.5, 1.)),
                ([a, b, c], [a, b], (2 / 3, 1.)),
                ([a], [b], (0., 0.)),
                ([c, a, b], [a, b], (2 / 3, 1.)),
                ([a], [a, a], (1., 1.)),
                (["0041"], ["41"], (0., 0.)),
                ([], [a], (None, 0.)),
                ([a], [], (0., None)),
                ([], [], (None, None)),
            ]
            raw = [score(ids, gold) for ids, gold, _ in cases]
            assert raw == [expected for _, _, expected in cases]
            batch = [IdCase(ids, gold, gold) for ids, gold, _ in cases]
            report = evaluate_ids(batch, scorer=score)
            measured = [(row["precision"], row["recall"]) for row in report["rows"]]
            assert measured[:-3] == raw[:-3]
            assert measured[-3:] == [(0., 0.), (None, None), (None, None)]
            assert report == evaluate_ids(batch)
            assert report["expected"] == 11
            assert report["precision"]["valid"] == report["recall"]["valid"] == 9
            assert report["counts"] == {"scored": 8, "empty": 1, "no_gold": 2}
            assert calls == 11 + 8
            assert math.isclose(report["precision"]["mean"], 13 / 27)
            assert math.isclose(report["recall"]["mean"], 11 / 18)
            assert report["precision"]["fixed_mean"] is report["recall"]["fixed_mean"] is None
            assert all(value is None for value in report["semantic"].values())
        finally:
            _analytics_batcher.shutdown()
    assert not requests
    print(json.dumps({"version": version("ragas"), "raw_cases": len(cases), "valid": 9,
                      "paired_calls": calls,
                      "network_attempts": len(requests), "semantic": None}))


def test_agent_id_metrics_ragas(tmp_path):
    """TEST-127 / SC-127 真实 SDK 与封装口径分列，禁用跟踪并重定向本地 UUID。"""
    env = {k: os.environ[k] for k in ("SYSTEMROOT", "PATH", "PATHEXT", "COMSPEC", "WINDIR")
           if k in os.environ}
    for key in ("TEMP", "TMP", "HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA",
                "HF_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME"):
        env[key] = str(tmp_path)
    env.update(PYTHON_DOTENV_DISABLED="1", LANGSMITH_TRACING="false", LANGCHAIN_TRACING_V2="false",
               LANGCHAIN_TRACING="false", HF_HUB_OFFLINE="1", HF_DATASETS_OFFLINE="1",
               HF_HUB_DISABLE_TELEMETRY="1", RAGAS_DO_NOT_TRACK="true", DO_NOT_TRACK="1")
    child = subprocess.run([sys.executable, "-B", "-I", Path(__file__).resolve()],
                           cwd=tmp_path, env=env, capture_output=True, timeout=90, check=False)
    assert child.returncode == 0, child.stderr[-1200:]
    result = json.loads(child.stdout.splitlines()[-1])
    assert result == {"version": "0.4.3", "raw_cases": 11, "valid": 9, "paired_calls": 19,
                      "network_attempts": 0, "semantic": None}
    print(result)


if __name__ == "__main__":
    _probe()
