"""TEST-318 / SC-318 本机工作台的入口、预热等待和复用。仅使用合成文件和进程替身。"""
from contextlib import nullcontext
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from knowledge.test.query import preview_launcher as launcher


def test_bge_double_click():
    original = (launcher.ROOT / "start-agent-preview.cmd").read_text(encoding="ascii")
    path = launcher.ROOT / "start-bge-preview.cmd"
    assert path.is_file(), "缺少本机 BGE 双击入口"
    assert path.read_text(encoding="ascii") == original.replace('launcher.py" %*', 'launcher.py" --live-bge %*')


@pytest.fixture
def cli(tmp_path, monkeypatch):
    local = tmp_path / "knowledge/temp_data/preview"
    local.mkdir(parents=True)
    models = tmp_path / "合成 权重"
    for folder, files in (("bge-m3", ["pytorch_model.bin", "sparse_linear.pt", "colbert_linear.pt"]),
                          ("bge-reranker-large", ["model.safetensors"])):
        (models / folder).mkdir(parents=True)
        for f in files + ["config.json", "tokenizer.json", "tokenizer_config.json", "sentencepiece.bpe.model"]:
            (models / folder / f).write_bytes(b"fake")
    config = local / "bge.txt"
    config.write_text(str(models) + "\n", encoding="utf-8-sig")
    env = SimpleNamespace(models=models, config=config, lock=Mock(return_value=nullcontext(True)),
                          open=Mock(), inspect=Mock(return_value="free"), start=Mock())
    env.start.return_value.poll.return_value = None
    monkeypatch.setattr(launcher, "ROOT", tmp_path)
    monkeypatch.setattr(launcher, "LOCAL", local)
    monkeypatch.setattr(launcher, "choose_python", lambda root: Path(sys.executable))
    monkeypatch.setattr(launcher, "single_start", env.lock)
    monkeypatch.setattr(launcher, "sqlite_ok", lambda *_: pytest.fail("实时工作台不读取恢复插件"))
    monkeypatch.setattr(launcher.os, "startfile", env.open, raising=False)
    monkeypatch.setattr(launcher.subprocess, "Popen", env.start)
    # 隔离启动器的钟，避免把本进程其他线程的 sleep 计入模型预热。
    monkeypatch.setattr(launcher, "time", SimpleNamespace(monotonic=launcher.time.monotonic, sleep=lambda _: None))
    monkeypatch.setattr(sys, "path", sys.path.copy())
    monkeypatch.setitem(sys.modules, "preview_owner", SimpleNamespace(inspect_preview=env.inspect))
    monkeypatch.setenv("QUERY_SIGNING_KEY", "SYNTH_PRIVATE")
    monkeypatch.setenv("PYTHONPATH", "SYNTH_PRIVATE")

    def run(*flags):
        monkeypatch.setattr(sys, "argv", ["launcher", "--live-bge", *flags])
        return launcher.main()

    env.run = run
    return env


@pytest.mark.parametrize("mode", ["--check", "--no-open", "open"])
@pytest.mark.parametrize("status", ["free", "starting", "ready", "blocked", "locked", "lost", "race", "exited"])
def test_bge_command(cli, capsys, mode, status):
    check = mode == "--check"
    if status == "locked":
        cli.lock.return_value = nullcontext(False)
    if status == "exited":
        cli.start.return_value.poll.return_value = 1
    first = dict(locked="ready", lost=OSError("SYNTH_PRIVATE"), race="ready", exited="free").get(status, status)
    cli.inspect.side_effect = [first, "blocked" if status == "race" else "ready", "ready"]
    result = cli.run(*([] if mode == "open" else [mode]))
    success = (status not in ("blocked", "lost", "exited") and not (check and status in ("free", "starting"))
               and not (not check and status == "locked") and not (mode == "open" and status == "race"))
    assert result == int(not success)
    if check:
        cli.lock.assert_not_called()
    else:
        cli.lock.assert_called_once_with(launcher.LOCAL / "start-bge.lock")
    assert all(c.args == (18770, launcher.ROOT, Path(sys.executable)) for c in cli.inspect.call_args_list)
    assert cli.start.call_count == int(not check and first == "free")
    if cli.start.called:
        args, options = cli.start.call_args
        assert args[0] == [sys.executable, "-I", "-B", "-X", "utf8", "knowledge/test/query/bge_live_preview.py",
                           str(cli.models), "--lifetime", "28800"]
        assert options["cwd"] == launcher.ROOT and options["creationflags"] & 0x08000000
        assert not options.get("shell")
        env = options["env"]
        assert "SYNTH_PRIVATE" not in env.values() and "PYTHONPATH" not in env
        assert env["HF_HUB_OFFLINE"] == env["PYTHON_DOTENV_DISABLED"] == env["TRANSFORMERS_OFFLINE"] == "1"
    if mode == "open" and success:
        cli.open.assert_called_once_with("http://127.0.0.1:18770/front/chat.html")
    else:
        cli.open.assert_not_called()
    output = capsys.readouterr()
    assert "SYNTH_PRIVATE" not in output.out + output.err
    assert ("http://127.0.0.1:18770/front/chat.html" in output.out) == success
    if check and first == "free":
        assert "尚未监听" in output.out and "预热" in output.out


@pytest.mark.parametrize("flag", ["--workbench", "--live", "--port", "--bge"])
def test_conflicting_flags(cli, flag):
    with pytest.raises(SystemExit) as caught:
        cli.run(flag)
    assert caught.value.code == 2
    cli.lock.assert_not_called()
    cli.start.assert_not_called()


@pytest.mark.parametrize("missing", ["config", "empty", "sparse", "reranker", "tokens", "multiple"])
def test_missing_weights(cli, missing, capsys):
    if missing == "config":
        cli.config.unlink()
    elif missing == "multiple":
        cli.config.write_text(str(cli.models) + "\n--SYNTH_PRIVATE", encoding="utf8")
    elif missing == "empty":
        (cli.models / "bge-m3/pytorch_model.bin").write_bytes(b"")
    else:
        paths = dict(sparse="bge-m3/sparse_linear.pt", reranker="bge-reranker-large/model.safetensors",
                     tokens="bge-reranker-large/tokenizer.json")
        (cli.models / paths[missing]).unlink()
    assert cli.run() == 1
    cli.start.assert_not_called()
    cli.open.assert_not_called()
    out = capsys.readouterr()
    assert "bge.txt" in out.out and str(cli.models) not in out.out and "SYNTH_PRIVATE" not in out.out + out.err


@pytest.mark.parametrize("delay,expected", [(50, 0), (160, 0), (355, 0), (365, 1)])
def test_bge_wait(cli, monkeypatch, delay, expected):
    """刚开始预热时仍未监听。等待不得二次派生，也不能无限轮询。"""
    clock = SimpleNamespace(now=0)
    monkeypatch.setattr(launcher.time, "monotonic", lambda: clock.now)
    monkeypatch.setattr(launcher.time, "sleep", lambda s: setattr(clock, "now", clock.now + s))
    cli.inspect.side_effect = lambda *_: "ready" if clock.now >= delay else "free"
    assert cli.run("--no-open") == expected
    assert min(delay, 360) <= clock.now <= min(delay, 360) + 1
    cli.start.assert_called_once()
    cli.open.assert_not_called()


def test_preheat_clock_is_local(cli, monkeypatch):
    """TEST-318 / SC-318 · 同进程的其他线程不能推进本次预热的模拟时钟。"""
    import time
    from threading import Thread

    real_clock = time.monotonic
    clock = SimpleNamespace(now=0.)
    monkeypatch.setattr(launcher.time, "monotonic", lambda: clock.now)
    monkeypatch.setattr(launcher.time, "sleep", lambda s: setattr(clock, "now", clock.now+s))
    other = Thread(target=time.sleep, args=(.01,))
    other.start()
    other.join()
    assert launcher.time.monotonic() == 0
    launcher.time.sleep(.25)
    assert launcher.time.monotonic() == .25
    assert time.monotonic is real_clock
