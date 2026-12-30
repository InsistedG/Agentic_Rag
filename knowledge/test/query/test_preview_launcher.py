"""仅以受控模拟子进程测试启动，不接触已有页面或服务。"""
from pathlib import Path
from types import SimpleNamespace

import pytest

from knowledge.test.query import preview_launcher as launch

PYTHON = Path("工作区 空格/环境/Scripts/python.exe")


def test_preview_launcher_scope(monkeypatch):
    """TEST-136 / SC-136 屏蔽凭据、污染的导入路径及自动遥测，插件仅供恢复。"""
    for name in ("OPENAI_API_KEY", "PYTHONPATH", "PYTHONHOME", "BROWSER", "HTTP_PROXY",
                 "LANGSMITH_TRACING", "LANGCHAIN_TRACING_V2", "LANGCHAIN_TRACING", "QUERY_SIGNING_KEY"):
        monkeypatch.setenv(name, "PRIVATE")
    first = launch.environment(18765)
    second = launch.environment(18766)
    assert "PYTHONPATH" not in first
    assert second["PYTHONPATH"] == str(launch.LOCAL / "sqlite")
    for env in (first, second):
        assert "PRIVATE" not in env.values()
        for name in ("PYTHON_DOTENV_DISABLED", "HF_HUB_OFFLINE", "PYTHONDONTWRITEBYTECODE"):
            assert env[name] == "1"
        for name in ("LANGSMITH_TRACING", "LANGCHAIN_TRACING_V2", "LANGCHAIN_TRACING"):
            assert env[name] == "false"
        assert env["RAGAS_DO_NOT_TRACK"] == "true"


def attempt(states, port=18765, *, ok=True, check=False, exit_code=None):
    seen = SimpleNamespace(start=[], checks=[], probes=[], sleeps=[])
    statuses = iter(states)

    def inspect(number, root, python):
        assert number == port and root == launch.ROOT and python == PYTHON
        seen.checks.append(number)
        return next(statuses, states[-1])

    def start(args, **options):
        seen.start.append((args, options))
        return SimpleNamespace(poll=lambda: exit_code)

    def probe(python, env):
        seen.probes.append(env)
        return ok

    status = launch.launch(port, PYTHON, check=check, inspect=inspect, start=start, probe=probe,
                           sleep=seen.sleeps.append)
    return status, seen


@pytest.mark.parametrize("port,service", [(18765, "memory_preview"), (18766, "recovery_preview")])
def test_preview_launcher_cold(port, service):
    """TEST-136 / SC-136 首次冷启动、隐藏进程、空格与中文、限定生命周期、只启动一次。"""
    status, seen = attempt(["free", "free", "starting", "ready"], port)
    assert status == "ready" and len(seen.start) == 1 and len(seen.checks) == 4
    args, options = seen.start[0]
    assert args == [str(PYTHON), "-B", "-m", "knowledge.test.query." + service,
                    "--port", str(port), "--lifetime", "86400"]
    assert options["cwd"] == launch.ROOT and not options.get("shell")
    assert options["creationflags"] & 0x08000000
    assert options["env"] == launch.environment(port)
    assert len(seen.probes) == int(port == 18766)


@pytest.mark.parametrize("first", ["ready", "blocked", "starting"])
def test_preview_launcher_reuse(first):
    """TEST-136 / SC-136 同程序复用，启动中等候，陌生占用不启动和不访问。"""
    result, seen = attempt([first, "ready"])
    assert result == ("blocked" if first == "blocked" else "ready")
    assert not seen.start and not seen.probes


@pytest.mark.parametrize("reason", ["timeout", "exited", "blocked", "missing_plugin"])
def test_preview_launcher_failed(reason):
    """TEST-136 / SC-136 恢复插件不足、进程早退、端口竞争和超时都不发布链接。"""
    result, seen = attempt(["free", "blocked" if reason == "blocked" else "free"], 18766,
                           exit_code=3 if reason == "exited" else None,
                           ok=reason != "missing_plugin")
    assert result == reason
    assert len(seen.start) == int(reason != "missing_plugin")
    assert 0 <= sum(seen.sleeps) <= 60
    assert 0 < len(seen.checks) < 260


@pytest.mark.parametrize("port", [18764, 9999, "18766", 18765.0, True])
def test_preview_launcher_reject(port):
    """TEST-136 / SC-136 仅允许两个指定服务，不探查其他端口。"""
    result, seen = attempt(["ready"], port)
    assert result == "blocked" and not seen.checks and not seen.start


def test_preview_command_select(tmp_path):
    """TEST-137 / SC-137 仅选择固定本地解释器，缺少路径不回退全局环境。"""
    root = tmp_path / "模拟 工作树"
    cache = root / "knowledge/temp_data/preview"
    cache.mkdir(parents=True)
    with pytest.raises(ValueError):
        launch.choose_python(root)
    exe = root / "knowledge/.venv/Scripts/python.exe"
    exe.parent.mkdir(parents=True)
    exe.touch()
    assert launch.choose_python(root) == exe
    other = tmp_path / "原始 副本" / "Scripts/python.exe"
    other.parent.mkdir(parents=True)
    other.touch()
    (cache / "python.txt").write_text(str(other), encoding="utf8")
    assert launch.choose_python(root) == other
    for bad in ("missing", "../python.exe", str(tmp_path), str(other) + " -c print(1)"):
        (cache / "python.txt").write_text(bad, encoding="utf8")
        with pytest.raises(ValueError):
            launch.choose_python(root)


@pytest.mark.parametrize("failure", ["version", "timeout", "unavailable", "ok"])
def test_preview_launcher_plugin(monkeypatch, failure):
    """TEST-136 / SC-136 插件探针使用独立环境和固定版本，在恢复子进程启动前完成。"""
    import subprocess

    def execute(args, **kwargs):
        assert args[0] == str(PYTHON) and kwargs["timeout"] <= 20
        assert kwargs["env"] == launch.environment(18766)
        assert kwargs["creationflags"] & 0x08000000 and not kwargs.get("shell")
        assert all(key in args[-1] for key in ("SqliteSaver", "version", ":memory:"))
        if failure == "timeout":
            raise subprocess.TimeoutExpired("PRIVATE", 1)
        if failure == "unavailable":
            raise FileNotFoundError("PRIVATE")
        return SimpleNamespace(returncode=int(failure != "ok"))

    monkeypatch.setattr(subprocess, "run", execute)
    assert launch.sqlite_ok(PYTHON, launch.environment(18766)) is (failure == "ok")


@pytest.mark.parametrize("mode", ["open", "check", "no-open"])
@pytest.mark.parametrize("failure", ["none", "locked", "race", "blocked", "error", "browser"])
def test_preview_command_open(mode, failure, monkeypatch, capsys):
    """TEST-137 / SC-137 单实例、只读检查、局部失败、启动完成后归属改变。"""
    from contextlib import contextmanager

    seen, opened = [], []

    @contextmanager
    def lock():
        yield failure != "locked"

    def inspect(port, root, python):
        seen.append(port)
        if port == 18766:
            if failure == "blocked" or (failure == "race" and seen.count(port) > 1):
                return "blocked"
            if failure == "error":
                raise OSError("PRIVATE")
        return "ready"

    def opener(url):
        opened.append(url)
        if failure == "browser":
            raise OSError("PRIVATE")

    def forbidden(*args, **kwargs):
        pytest.fail("运行中不得启动新服务")

    monkeypatch.setattr(launch.subprocess, "Popen", forbidden)
    code = launch.deliver(mode, inspect=inspect, opener=opener, acquire=lock)
    failure_expected = (failure in ("blocked", "error") or (failure == "locked" and mode != "check")
                        or (failure in ("race", "browser") and mode == "open"))
    assert bool(code) == failure_expected
    if mode == "open" and failure != "locked":
        assert opened[0] == "http://127.0.0.1:18765/front/chat.html"
        assert len(opened) == (2 if failure in ("none", "browser") else 1)
    else:
        assert not opened
    output = capsys.readouterr()
    assert "PRIVATE" not in output.out + output.err
    if mode == "check":
        assert seen == [18765, 18766]


def test_preview_command_real_lock(tmp_path):
    """TEST-137 / SC-137 两个文件句柄竞争启动锁，退出后可以再次获得。"""
    lock = tmp_path / "预览.lock"
    with launch.single_start(lock) as first:
        assert first
        with launch.single_start(lock) as second:
            assert not second
    with launch.single_start(lock) as third:
        assert third


def test_preview_command_readonly(monkeypatch):
    """TEST-137 / SC-137 检查模式不启动空闲端口也不创建本地文件。"""
    from contextlib import nullcontext
    calls = []
    monkeypatch.setattr(launch.subprocess, "Popen", lambda *_a, **_k: pytest.fail("started"))
    result = launch.deliver("check", inspect=lambda *_: "free", opener=calls.append,
                            acquire=lambda: nullcontext(True))
    assert result and not calls


def test_preview_launcher_deadline(monkeypatch):
    """TEST-136 / SC-136 慢就绪检查计入等待上限，禁止每次轮询重置时间。"""
    elapsed = 0

    def slow(*_):
        nonlocal elapsed
        elapsed += 1
        return "starting"

    def sleep(seconds):
        nonlocal elapsed
        elapsed += seconds

    monkeypatch.setattr(launch.time, "monotonic", lambda: elapsed)
    status = launch.launch(18765, PYTHON, check=False, inspect=slow, start=None, probe=None, sleep=sleep)
    assert status == "timeout" and 40 <= elapsed <= 48


@pytest.mark.parametrize("mode", ["no-open", "open"])
def test_preview_command_degraded(mode, monkeypatch):
    """TEST-137 / SC-137 可选恢复插件不可用时保留已有的多轮服务。"""
    from contextlib import nullcontext
    urls = []
    monkeypatch.setattr(launch, "sqlite_ok", lambda *_: False)
    monkeypatch.setattr(launch.subprocess, "Popen", lambda *_a, **_k: pytest.fail("unexpected child"))
    code = launch.deliver(mode, inspect=lambda p, *_: "free" if p == 18766 else "ready",
                          opener=urls.append, acquire=lambda: nullcontext(True))
    assert code == 1
    assert urls == (["http://127.0.0.1:18765/front/chat.html"] if mode == "open" else [])


def test_preview_command_bootstrap_loop(monkeypatch):
    """TEST-137 / SC-137 解释器重定向异常不能反复创建引导进程。"""
    monkeypatch.setattr(launch, "choose_python", lambda root: PYTHON)
    monkeypatch.setattr(launch.sys, "argv", ["launcher", "--check"])
    monkeypatch.setenv("SHOPKEEPER_PREVIEW_CHILD", "1")
    monkeypatch.setattr(launch.subprocess, "run", lambda *_a, **_k: pytest.fail("recursive startup"))
    assert launch.main() == 1
