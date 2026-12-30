"""TEST-256 / SC-256 禁网调用 RAGAS 的数据集、执行器和 DataFrame。分数是本地常量。"""
import json
import os
from pathlib import Path
import subprocess
import sys


def _probe():
    import socket
    from importlib.metadata import version
    from unittest.mock import patch

    base = Path.cwd()
    attempts = []

    def audit(event, args):
        if event in {"socket.connect", "socket.bind", "socket.getaddrinfo", "socket.gethostbyname",
                     "socket.getnameinfo", "socket.sendto"}:
            frame = sys._getframe(1).f_code
            if frame is getattr(socket.socketpair, "__code__", None):
                return  # Windows asyncio 内部唤醒。
            if event == "socket.bind" and args[1] == ("::1", 0) and frame.co_name == "_has_ipv6":
                raise OSError("offline")
            attempts.append(event)
            raise OSError("offline")
        if event == "open" and isinstance(args[0], str):
            path = Path(args[0])
            write = args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT)
            if (write or path.name.lower() in {".env", ".netrc", "_netrc", "uuid.json"}):
                if path != Path(os.devnull) and not path.resolve().is_relative_to(base):
                    raise PermissionError("profile_disabled")

    sys.addaudithook(audit)
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
    with patch("appdirs.user_data_dir", return_value=str(base / "profile")):
        from knowledge.evaluation.retrieval_evaluator import RetrievalEvaluator
        from knowledge.evaluation.recall_optimizer import _TrialBatch
        from ragas import evaluate, EvaluationDataset
        from ragas._analytics import do_not_track, _analytics_batcher
        from ragas.metrics.base import SingleTurnMetric

        class FixedScore(SingleTurnMetric):
            def init(self, run_config):
                pass

            async def _single_turn_ascore(self, sample, callbacks):
                return 0.2 if sample.user_input == "FIXTURE-0" else 0.9

        assert version("ragas") == "0.4.3" and do_not_track()
        metric = "faithfulness"
        inputs = [dict(user_input=f"FIXTURE-{i}", retrieved_contexts=["FIXTURE-a", "FIXTURE-b"],
                       reference="FIXTURE-ref", response="FIXTURE-res") for i in (0, 1)]
        records = [dict(row, query_id=i, action="answer", error=None) for i, row in enumerate(inputs)]
        try:
            dataset = EvaluationDataset.from_list(inputs)
            result = evaluate(dataset=dataset, metrics=[FixedScore(name=metric)], batch_size=4,
                              raise_exceptions=True, show_progress=False)
            frame = result.to_pandas().to_dict(orient="records")
            assert [row[metric] for row in frame] == [0.2, 0.9]
            assert all(inputs[i].items() <= row.items() for i, row in enumerate(frame))
            changed = dict(frame[1], retrieved_contexts=frame[1]["retrieved_contexts"][::-1])
            cases = {
                "normal": frame,
                "swapped": frame[::-1],
                "duplicate": [frame[0], frame[0]],
                "partial": [frame[0], {metric: 0.9}],
                "contexts": [frame[0], changed],
            }
            observations = {}
            for case, scores in cases.items():
                rows, summary, coverage = RetrievalEvaluator._aggregate(records, scores)
                report = dict(group="trial", snapshot="test", dataset_sha256="a" * 64, num_queries=2,
                              per_query=rows, summary=summary, coverage=coverage)
                assert "FIXTURE" not in json.dumps(report, allow_nan=False)
                try:
                    _TrialBatch(metric).score(report)
                    ranked = True
                except ValueError:
                    ranked = False
                observations[case] = [coverage[metric]["valid"], [r["scores"][metric] for r in rows], ranked]
        finally:
            _analytics_batcher.shutdown()
    print(json.dumps(dict(network_attempts=len(attempts), observations=observations, semantic=None)))


def test_ragas_result_frame(tmp_path):
    """TEST-256 / SC-256 整行交换、重复、缺列与逆序上下文不得进入调参排名。"""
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
    observed = json.loads(child.stdout.splitlines()[-1])
    print(observed)
    assert observed["network_attempts"] == 0 and observed["semantic"] is None
    assert observed["observations"] == {
        "normal": [2, [0.2, 0.9], True],
        "swapped": [0, [None, None], False],
        "duplicate": [1, [0.2, None], False],
        "partial": [1, [0.2, None], False],
        "contexts": [1, [0.2, None], False],
    }


if __name__ == "__main__":
    _probe()
