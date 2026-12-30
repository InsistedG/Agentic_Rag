"""SPEC-125 · 仅显式操作 18776，拒绝接管其它宿主。"""
from contextlib import nullcontext
from hashlib import sha256
from pathlib import Path
import sys

import pytest

from knowledge.test.query import preview_launcher as launcher
from knowledge.test.query.test_bge_launcher import cli
from knowledge.test.query.test_preview_owner import lab, listener, prepare


PORT = 18776
URL = "http://127.0.0.1:18776/front/chat.html"
ARGS = ["-B", "-X", "utf8", "-m", "knowledge.test.query.manual_memory_preview"]


@pytest.fixture
def session_lab(lab, isolated):
    from knowledge.test.query.manual_memory_preview import page

    child = prepare(lab, forwarded=True)
    for process in (child, child.parent.return_value):
        process.cmdline.return_value = [process.exe.return_value, *ARGS]
    lab.network.return_value = [listener(PORT)]
    template = launcher.ROOT / "knowledge/test/query/memory_lab.html"
    lab.page.write_bytes(template.read_bytes())
    lab.response.read.return_value = page().encode()
    return lab, child


def test_session_page_bytes(session_lab):
    """TEST-402 / SC-402 沿用已验页面，检查不请求会话历史。"""
    lab, child = session_lab
    body = lab.response.read.return_value
    assert len(body) == 44353
    assert sha256(body).hexdigest() == "26ee5f1dfb8436b4141bda9449c76ace8bffed8c67d6446fd4e1fe7cf2f77bd1"
    assert lab.inspect(PORT) == "ready"
    assert lab.network.call_count == 2
    conn, method, path = lab.http.call_args.args
    assert (conn.host, conn.port, method, path) == ("127.0.0.1", PORT, "GET", "/front/chat.html")
    lab.response.read.assert_called_once_with(len(body) + 1)
    child.environ.assert_not_called()


@pytest.mark.parametrize("fault", ["cmd", "parent", "other", "lifetime", "extra", "public", "encoding"])
def test_session_owner_rejected_before_http(session_lab, fault):
    """TEST-402 / SC-402 拒绝不属于当前工作树的进程。"""
    lab, child = session_lab
    if fault == "cmd":
        child.cmdline.return_value[-1] = "knowledge.test.query.memory_preview"
    elif fault == "parent":
        child.parent.return_value.cmdline.return_value.pop()
    elif fault == "other":
        child.cwd.return_value = str(lab.root.parent)
    elif fault == "encoding":
        child.cmdline.return_value[3] = "ascii"
    elif fault == "public":
        lab.network.return_value = [listener(PORT, ip="0.0.0.0")]
    elif fault == "lifetime":
        child.cmdline.return_value.extend(["--lifetime", "28800"])
    else:
        lab.network.return_value.append(listener(PORT, pid=22))
    assert lab.inspect(PORT) == "blocked"
    lab.http.assert_not_called()


@pytest.mark.parametrize("fault", ["changed", "extra", "short", "legacy", "redirect", "mime", "pid", "template"])
def test_session_response(session_lab, fault):
    """TEST-402 / SC-402 同长度替换、旧页面、模板漂移和读取中的进程切换。"""
    lab, child = session_lab
    res = lab.response
    body = res.read.return_value
    if fault == "changed":
        res.read.return_value = body.replace(b"75Hz", b"60Hz")
        assert body != res.read.return_value
    elif fault == "legacy":
        res.read.return_value = lab.page.read_bytes()
    elif fault == "template":
        lab.page.write_bytes(lab.page.read_bytes() + b" ")
    elif fault == "pid":
        child.create_time.side_effect = [1., 2.]
    elif fault == "redirect":
        res.status = 302
    elif fault == "mime":
        res.getheader.return_value = "text/plain"
    else:
        res.read.return_value = body + b" " if fault == "extra" else body[:-1]
    assert lab.inspect(PORT) == "blocked"
    lab.http.assert_called_once()


# SC-403 / TEST-403 保持旧入口默认值，双击仅指定会话预览。
@pytest.fixture
def session_cli(cli, monkeypatch, isolated):
    def run(*args):
        monkeypatch.setattr(sys, "argv", ["launcher", "--session-manual", *args])
        return launcher.main()

    cli.run = run
    return cli


def test_session_shortcut():
    base = (launcher.ROOT / "start-agent-preview.cmd").read_text("ascii")
    assert (launcher.ROOT / "start-session-preview.cmd").read_text("ascii") == base.replace(
        " %*", " --session-manual %*")


@pytest.mark.parametrize("mode", ["open", "--check", "--no-open"])
@pytest.mark.parametrize("initial", ["free", "ready", "blocked", "starting", "race", "exited"])
def test_session_launch(session_cli, mode, initial, capsys):
    cli = session_cli
    checking = mode == "--check"
    first = {"race": "ready", "exited": "free"}.get(initial, initial)
    cli.inspect.side_effect = [first, "blocked" if initial == "race" else "ready", "ready"]
    if initial == "exited":
        cli.start.return_value.poll.return_value = 1
    ok = initial not in ("blocked", "exited") and (not checking or first == "ready")
    ok = ok and not (mode == "open" and initial == "race")
    assert cli.run(*([] if mode == "open" else [mode])) == int(not ok)
    assert all(c.args == (PORT, launcher.ROOT, Path(sys.executable)) for c in cli.inspect.call_args_list)
    assert cli.start.call_count == int(not checking and first == "free")
    if cli.start.called:
        args, options = cli.start.call_args
        assert args == ([sys.executable, *ARGS],)
        assert options["cwd"] == launcher.ROOT and options["creationflags"] & 0x08000000
        assert not options.get("shell")
        env = options["env"]
        assert "PYTHONPATH" not in env and "SYNTH_PRIVATE" not in env.values()
        assert env["PYTHON_DOTENV_DISABLED"] == env["HF_HUB_OFFLINE"] == "1"
    if checking:
        cli.lock.assert_not_called()
    else:
        cli.lock.assert_called_once_with(launcher.LOCAL / "start-session.lock")
    if mode == "open" and ok:
        cli.open.assert_called_once_with(URL)
    else:
        cli.open.assert_not_called()
    output = capsys.readouterr()
    assert (URL in output.out) == ok and "SYNTH_PRIVATE" not in output.out + output.err


@pytest.mark.parametrize("flag", ["--live-qwen", "--live-bge", "--workbench", "--live-display",
                                  "--live-manual", "--port", "--session-m"])
def test_session_mode_exclusive(session_cli, flag):
    with pytest.raises(SystemExit) as error:
        session_cli.run(flag)
    assert error.value.code == 2
    session_cli.lock.assert_not_called()
    session_cli.start.assert_not_called()


@pytest.mark.parametrize("failure", ["locked", "timeout"])
def test_session_command_stop(session_cli, monkeypatch, failure):
    clock = [0.]
    monkeypatch.setattr(launcher.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(launcher.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s))
    if failure == "locked":
        session_cli.lock.return_value = nullcontext(False)
    assert session_cli.run() == 1
    assert session_cli.start.call_count == int(failure == "timeout")
    assert clock[0] == (45 if failure == "timeout" else 0)
    session_cli.open.assert_not_called()


@pytest.mark.parametrize("variant", ["absent", "explicit", "missing", "relative", "argument", "wrong", "empty"])
def test_session_python_only(tmp_path, variant):
    local = tmp_path / "knowledge/temp_data/preview"
    local.mkdir(parents=True)
    default = tmp_path / "python.exe"
    special = tmp_path / "独立 解释器" / "python.exe"
    special.parent.mkdir()
    default.touch()
    special.touch()
    (local / "python.txt").write_text(str(default), encoding="utf8")
    if variant != "absent":
        value = {"explicit": str(special), "missing": str(tmp_path / "absent/python.exe"),
                 "relative": "python.exe", "argument": str(special) + " -B",
                 "wrong": str(special.parent), "empty": ""}[variant]
        (local / "session-python.txt").write_text(value, encoding="utf-8-sig")
    if variant in {"absent", "explicit"}:
        assert launcher.session_python(tmp_path) == (default if variant == "absent" else special)
    else:
        with pytest.raises(ValueError):
            launcher.session_python(tmp_path)
    assert launcher.choose_python(tmp_path) == default


@pytest.mark.parametrize("same_tree", [True, False])
def test_running_session_is_not_replaced(session_lab, session_cli, monkeypatch, same_tree, capsys):
    """TEST-404 / SC-404 命令贯通真实检查函数。错目录无请求，正确进程复用不再派生。"""
    from knowledge.test.query.preview_owner import inspect_preview

    lab, child = session_lab
    for proc in (child, child.parent.return_value):
        proc.cwd.return_value = str(lab.root if same_tree else lab.root.parent)
    child.exe.return_value = sys.executable
    child.cmdline.return_value = [sys.executable, *ARGS]
    monkeypatch.setattr(launcher, "ROOT", lab.root)
    monkeypatch.setattr(sys.modules["preview_owner"], "inspect_preview", inspect_preview)
    for mode in ("--check", "--no-open", "--no-open"):
        assert session_cli.run(mode) == int(not same_tree)
    session_cli.start.assert_not_called()
    session_cli.open.assert_not_called()
    assert lab.http.call_count == (3 if same_tree else 0)
    assert capsys.readouterr().out.count(URL) == (3 if same_tree else 0)
