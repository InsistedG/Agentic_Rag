"""TEST-230 / SC-230 工作台专用入口。替身拦截进程、回环连接和打开页面。"""
from contextlib import nullcontext
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import Mock

from fastapi.testclient import TestClient
import pytest

from knowledge.test.query import preview_launcher as launch, preview_owner, workbench_preview
from knowledge.test.query.test_preview_owner import lab, listener

PORT = 18767
ORIGIN = "http://127.0.0.1:18767"
ARGS = ["-B", "-m", "knowledge.test.query.workbench_preview", "--port", "18767", "--lifetime", "86400"]


def _prepare(lab, forwarded):
    lab.network.return_value = [listener(PORT)]
    page = Path("knowledge/api/agent_workbench.html")
    lab.page = lab.root / page
    lab.page.parent.mkdir(parents=True)
    lab.page.write_bytes(page.read_text(encoding="utf8").replace("\n", "\r\n").encode())

    def process(pid, exe):
        result = Mock(pid=pid)
        result.exe.return_value = str(exe)
        result.cwd.return_value = str(lab.root)
        result.cmdline.return_value = [str(exe), *ARGS]
        result.create_time.return_value = float(pid)
        return result

    child = process(21, sys._base_executable if forwarded else lab.exe)
    child.parent.return_value = process(20, lab.exe) if forwarded else None
    lab.proc.return_value = child
    return child


@pytest.mark.parametrize("forwarded", [True, False])
def test_workbench_launcher_owner(lab, monkeypatch, forwarded):
    """TEST-230 / SC-230 进程双重核对，真实工作台返回的完整字节须匹配。"""
    _prepare(lab, forwarded)
    with TestClient(workbench_preview.create_preview(monkeypatch, ORIGIN), base_url=ORIGIN) as client:
        page = client.get("/front/chat.html")
    assert page.status_code == 200
    lab.response.read.return_value = page.content
    assert lab.inspect(PORT) == "ready"
    assert lab.network.call_count == 2
    lab.http.assert_called_once()
    conn, method, path = lab.http.call_args.args
    assert (conn.host, conn.port, method, path) == ("127.0.0.1", PORT, "GET", "/front/chat.html")
    lab.response.read.assert_called_once_with(len(page.content) + 1)


@pytest.mark.parametrize("failure", [
    "parent", "module", "reused", "foreign", "redirect", "mime", "simulated", "interfaces", "layouts",
    "missing_marker", "duplicate_marker", "unrendered", "extra", "truncated",
])
def test_workbench_launcher_owner_reject(lab, monkeypatch, failure):
    """TEST-230 / SC-230 进程、动态目录、页面及其余内容有任何错位均不可用。"""
    child = _prepare(lab, True)
    with TestClient(workbench_preview.create_preview(monkeypatch, ORIGIN), base_url=ORIGIN) as client:
        expected = client.get("/front/chat.html").content
    body = expected
    if failure == "parent":
        child.parent.return_value.create_time.side_effect = [1, 2]
    elif failure == "module":
        child.cmdline.return_value[3] = "knowledge.test.query.recovery_preview"
    elif failure == "reused":
        child.create_time.side_effect = [1, 2]
    elif failure == "foreign":
        lab.network.return_value = [listener(PORT, ip="0.0.0.0")]
    elif failure == "redirect":
        lab.response.status = 302
    elif failure == "mime":
        lab.response.getheader.return_value = "text/plain"
    elif failure in ("missing_marker", "duplicate_marker"):
        marker = b"__WORKBENCH_DATA__"
        new = b"" if failure == "missing_marker" else marker * 2
        lab.page.write_bytes(lab.page.read_bytes().replace(marker, new))
    else:
        changes = {"simulated": (b'"simulated": true', b'"simulated": false'),
                   "interfaces": (b'"A1"', b'"A2"'), "layouts": (b'"S6"', b'"S9"')}
        if failure in changes:
            body = expected.replace(*changes[failure])
        elif failure == "unrendered":
            body = lab.page.read_text(encoding="utf8").encode()
        else:
            body = expected + b"+" if failure == "extra" else expected[:-1]
        assert body != expected
    lab.response.read.return_value = body
    assert lab.inspect(PORT) == "blocked"
    early = failure in ("module", "foreign", "missing_marker", "duplicate_marker")
    assert lab.http.call_count == (0 if early else 1)


def test_workbench_launcher_command_entry():
    """TEST-230 / SC-230 双击入口保留原脚本的解释器选项、退出码和参数转发。"""
    original = (launch.ROOT / "start-agent-preview.cmd").read_text(encoding="ascii")
    command = launch.ROOT / "start-workbench-preview.cmd"
    assert command.is_file(), "尚无工作台启动命令"
    assert "--workbench" not in original
    assert command.read_text(encoding="ascii") == original.replace('launcher.py" %*', 'launcher.py" --workbench %*')


@pytest.mark.parametrize("mode", ["--check", "--no-open", "open"])
@pytest.mark.parametrize("case", ["free", "ready", "starting", "locked", "blocked", "race", "lost"])
def test_workbench_launcher_command(monkeypatch, isolated, capsys, mode, case):
    """TEST-230 / SC-230 只有显式工作台入口接触 18767。不开 SQLite，不派生额外实例。"""
    opened, checked, started, locked = [], [], [], []
    monkeypatch.setattr(sys, "argv", ["launcher", "--workbench", *([] if mode == "open" else [mode])])
    monkeypatch.setattr(sys, "path", sys.path.copy())
    monkeypatch.setattr(launch, "choose_python", lambda root: Path(sys.executable))
    monkeypatch.setenv("QUERY_SIGNING_KEY", "PRIVATE")
    monkeypatch.setenv("PYTHONPATH", "PRIVATE")

    def inspect(port, root, python):
        checked.append((port, root, python))
        if case == "lost":
            raise OSError("PRIVATE")
        if case == "race" and len(checked) > 1 or case == "blocked":
            return "blocked"
        if case in ("free", "starting") and len(checked) == 1:
            return case
        return "ready"

    def start(args, **kwargs):
        started.append((args, kwargs))
        return SimpleNamespace(poll=lambda: None)

    def acquire(path):
        locked.append(path)
        return nullcontext(case != "locked")

    monkeypatch.setitem(sys.modules, "preview_owner", SimpleNamespace(inspect_preview=inspect))
    monkeypatch.setattr(launch, "single_start", acquire)
    monkeypatch.setattr(launch, "sqlite_ok", lambda *_: pytest.fail("不应探测数据库插件"))
    monkeypatch.setattr(launch.subprocess, "Popen", start)
    monkeypatch.setattr(launch.time, "sleep", lambda _: None)
    monkeypatch.setattr(launch.os, "startfile", opened.append, raising=False)
    result = launch.main()
    check = mode == "--check"
    busy = case == "locked" and not check
    fail = (busy or case in ("blocked", "lost") or check and case in ("free", "starting")
            or mode == "open" and case == "race")
    assert result == int(fail)
    assert locked == ([] if check else [launch.LOCAL / "start.lock"])
    count = int(not busy) + int(not check and case in ("free", "starting"))
    if mode == "open" and not busy and case not in ("blocked", "lost"):
        count += 1
    assert checked == [(PORT, launch.ROOT, Path(sys.executable))] * count
    assert opened == ([ORIGIN + "/front/chat.html"] if mode == "open" and not fail else [])
    assert len(started) == int(case == "free" and not check)
    if started:
        args, options = started[0]
        assert args == [sys.executable, *ARGS]
        assert options["cwd"] == launch.ROOT
        assert options["creationflags"] & 0x08000000 and not options.get("shell")
        env = options["env"]
        assert "PRIVATE" not in env.values() and "PYTHONPATH" not in env
        assert env["HF_HUB_OFFLINE"] == env["PYTHON_DOTENV_DISABLED"] == "1"
    output = capsys.readouterr()
    assert "PRIVATE" not in output.out + output.err
    assert ("设备核验" in output.out) == (not busy)
    assert (ORIGIN in output.out) == (not fail)


def test_workbench_launcher_command_cold():
    """TEST-230 / SC-230 冷启动轮询期间不能重复派生，检查模式不产生启动请求。"""
    from knowledge.test.query.test_preview_launcher import attempt

    status, seen = attempt(["free", "free", "starting", "ready"], PORT)
    assert status == "ready" and seen.checks == [PORT] * 4
    assert len(seen.start) == 1 and not seen.probes
    assert seen.start[0][0][1:] == ARGS
    status, seen = attempt(["free"], PORT, check=True)
    assert status == "free" and not seen.start and not seen.probes
