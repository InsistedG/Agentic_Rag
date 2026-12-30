"""SC-363 / TEST-363 本机启动入口的页面和命令不依赖模型环境。"""
from contextlib import nullcontext
from hashlib import sha256
from pathlib import Path
import subprocess
import sys

import pytest

from knowledge.test.query import preview_launcher as launcher
from knowledge.test.query.test_bge_launcher import cli
from knowledge.test.query.test_preview_owner import lab, listener, prepare


PORT = 18772
URL = "http://127.0.0.1:18772/front/chat.html"


def test_checked_page_byte_for_byte_without_site_packages():
    result = subprocess.run([sys.executable, "-I", "-B", "-S", "-c", """
import sys
from pathlib import Path
root = Path.cwd()
sys.path.insert(0, str(root / "knowledge/test/query"))
from scoped_page import expected_scoped_page
sys.stdout.buffer.write(expected_scoped_page(root))
"""], cwd=launcher.ROOT, capture_output=True, timeout=8)
    assert result.returncode == 0, result.stderr
    assert sha256(result.stdout).hexdigest() == "f6e2cee9c2658d80bf599832e8b5719868743027c081a6231d367af36d51e36a"


def _config(root, bge):
    local = root / "knowledge/temp_data/preview"
    local.mkdir(exist_ok=True, parents=True)
    packages = root / "合成 插件"
    for name in ("milvus_lite/adapter/grpc/server.py", "faiss/__init__.py"):
        file = packages / name
        file.parent.mkdir(exist_ok=True, parents=True)
        file.write_bytes(b"stub")
    for name, path in (("bge", bge), ("lite", packages)):
        (local / f"{name}.txt").write_text(str(path) + "\n", encoding="utf-8-sig")
    return ["-I", "-B", "-X", "utf8", str(root / "knowledge/test/query/scoped_preview.py"), str(bge),
            "--packages", str(packages), "--lifetime", "28800"]


@pytest.fixture
def entry(cli, monkeypatch, isolated):
    cli.args = _config(launcher.ROOT, cli.models)

    def run(*args):
        monkeypatch.setattr(sys, "argv", ["launcher", "--live-display", *args])
        return launcher.main()

    cli.run = run
    return cli


def test_arguments_do_not_require_qwen(entry):
    from knowledge.test.query.workbench_catalog import display_arguments
    from knowledge.test.query.bge_probe import check_models

    assert display_arguments(launcher.ROOT, validate=check_models) == entry.args


@pytest.mark.parametrize("name", ["bge", "lite"])
@pytest.mark.parametrize("fault", ["empty", "relative", "network", "extra", "missing", "indirect", "broken"])
def test_invalid_model_configuration(entry, name, fault):
    from knowledge.test.query.workbench_catalog import display_arguments
    from knowledge.test.query.bge_probe import check_models

    path = launcher.LOCAL / f"{name}.txt"
    current = Path(path.read_text(encoding="utf-8-sig").strip())
    if fault == "broken":
        child = "bge-m3/sparse_linear.pt" if name == "bge" else "milvus_lite/adapter/grpc/server.py"
        (current / child).write_bytes(b"")
    else:
        path.write_text({"empty": "", "relative": ".", "network": "//remote/missing",
                         "extra": str(current) + "\n--port", "missing": str(current / "missing"),
                         "indirect": str(current / ".." / current.name)}[fault], encoding="utf-8")
    with pytest.raises((OSError, ValueError)):
        display_arguments(launcher.ROOT, validate=check_models)


# SC-364 / TEST-364 进程归属与页面都通过才能复用。
def _owner(lab, forwarded=True):
    from knowledge.test.query.scoped_page import expected_scoped_page

    prepare(lab, forwarded=forwarded)
    bge = lab.root / "本机 权重"
    bge.mkdir()
    args = _config(lab.root, bge)
    page = Path("knowledge/api/agent_workbench.html")
    (lab.root / page).parent.mkdir(parents=True)
    (lab.root / page).write_bytes((launcher.ROOT / page).read_bytes())
    lab.network.return_value = [listener(PORT)]
    lab.response.read.return_value = expected_scoped_page(lab.root)
    child = lab.proc.return_value
    for process in (child, child.parent.return_value) if forwarded else (child,):
        process.cmdline.return_value = [process.exe.return_value, *args]
    return child


@pytest.mark.parametrize("forwarded", [False, True])
def test_display_owned_by_this_tree(lab, forwarded):
    child = _owner(lab, forwarded)
    assert lab.inspect(PORT) == "ready"
    assert lab.network.call_count == 2
    lab.http.assert_called_once()
    conn, method, path = lab.http.call_args.args
    assert (conn.host, conn.port, method, path) == ("127.0.0.1", PORT, "GET", "/front/chat.html")
    lab.response.read.assert_called_once_with(len(lab.response.read.return_value) + 1)
    child.environ.assert_not_called()


@pytest.mark.parametrize("fault", ["wrong_port_owner", "wildcard", "cwd", "parent", "extra", "config",
                                   "script", "weights", "packages", "duration"])
def test_owner_rejects_before_network(lab, fault):
    child = _owner(lab)
    if fault == "wrong_port_owner":
        lab.network.return_value = [listener(PORT), listener(PORT, pid=99)]
    elif fault == "wildcard":
        lab.network.return_value = [listener(PORT, ip="0.0.0.0")]
    elif fault == "cwd":
        child.cwd.return_value = str(lab.root.parent)
    elif fault == "parent":
        child.parent.return_value.cmdline.return_value.pop()
    elif fault == "extra":
        child.cmdline.return_value.append("--unknown")
    elif fault == "config":
        (lab.root / "knowledge/temp_data/preview/lite.txt").write_text("relative", encoding="utf8")
    else:
        child.cmdline.return_value[{"script": 5, "weights": 6, "packages": 8, "duration": 10}[fault]] = "other"
    assert lab.inspect(PORT) == "blocked"
    lab.network.assert_called_once()
    lab.http.assert_not_called()


@pytest.mark.parametrize("fault", ["wrong_page", "extra", "short", "changed_pid", "redirect", "mime"])
def test_byte_and_identity_recheck(lab, fault):
    from knowledge.test.query.qwen_page import expected_qwen_page

    child = _owner(lab)
    page = lab.response.read.return_value
    if fault == "wrong_page":
        lab.response.read.return_value = expected_qwen_page(lab.root)
    elif fault in ("extra", "short"):
        lab.response.read.return_value = page + b" " if fault == "extra" else page[:-1]
    elif fault == "changed_pid":
        child.create_time.side_effect = [21., 22.]
    elif fault == "redirect":
        lab.response.status = 302
    else:
        lab.response.getheader.return_value = "text/plain"
    assert lab.inspect(PORT) == "blocked"
    lab.http.assert_called_once()


# SC-365 / TEST-365 独立命令、检查与到期后恢复。
def test_display_cmd():
    original = (launcher.ROOT / "start-qwen-preview.cmd").read_text(encoding="ascii")
    assert (launcher.ROOT / "start-display-preview.cmd").read_text(encoding="ascii") == original.replace(
        "--live-qwen", "--live-display")


@pytest.mark.parametrize("mode", ["open", "--check", "--no-open"])
@pytest.mark.parametrize("status", ["ready", "free", "starting", "blocked", "exited", "race"])
def test_display_command(entry, mode, status, capsys):
    check = mode == "--check"
    first = {"exited": "free", "race": "ready"}.get(status, status)
    entry.inspect.side_effect = [first, "blocked" if status == "race" else "ready", "ready"]
    if status == "exited":
        entry.start.return_value.poll.return_value = 1
    success = (status not in ("blocked", "exited") and not (check and first != "ready")
               and not (mode == "open" and status == "race"))
    assert entry.run(*([] if mode == "open" else [mode])) == int(not success)
    assert all(c.args == (PORT, launcher.ROOT, Path(sys.executable)) for c in entry.inspect.call_args_list)
    assert entry.start.call_count == int(not check and first == "free")
    locks = [] if check else [launcher.LOCAL / "start-display.lock"]
    if entry.start.called:
        locks.append(launcher.LOCAL / "scoped-service.lock")
        args, opts = entry.start.call_args
        assert args[0] == [sys.executable, *entry.args]
        assert opts["cwd"] == launcher.ROOT and opts["creationflags"] & 0x08000000 and not opts.get("shell")
        env = opts["env"]
        assert "PYTHONPATH" not in env and "SYNTH_PRIVATE" not in env.values()
        assert env["PYTHON_DOTENV_DISABLED"] == env["HF_HUB_OFFLINE"] == env["TRANSFORMERS_OFFLINE"] == "1"
    assert [c.args[0] for c in entry.lock.call_args_list] == locks
    if mode == "open" and success:
        entry.open.assert_called_once_with(URL)
    else:
        entry.open.assert_not_called()
    output = capsys.readouterr()
    assert (URL in output.out) == success and "SYNTH_PRIVATE" not in output.out + output.err


@pytest.mark.parametrize("busy", ["start", "service", "plugin"])
def test_exclusive_and_no_fallback(entry, busy):
    if busy == "plugin":
        (launcher.LOCAL / "lite.txt").write_text("bad", encoding="utf8")
    else:
        entry.lock.side_effect = [nullcontext(False)] if busy == "start" else [nullcontext(True), nullcontext(False)]
    assert entry.run() == 1
    entry.start.assert_not_called()
    entry.open.assert_not_called()


@pytest.mark.parametrize("flag", ["--live-qwen", "--live-bge", "--workbench", "--port", "--packages", "--live-d"])
def test_mutually_exclusive(entry, flag):
    with pytest.raises(SystemExit) as error:
        entry.run(flag)
    assert error.value.code == 2
    entry.lock.assert_not_called()
    entry.start.assert_not_called()


def test_timeout_single_spawn(entry, monkeypatch):
    clock = [0.]
    monkeypatch.setattr(launcher.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(launcher.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s))
    assert entry.run() == 1 and clock[0] == 360
    entry.start.assert_called_once()
    entry.open.assert_not_called()
