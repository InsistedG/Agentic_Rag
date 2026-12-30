"""TEST-337 / SC-337 使用临时配置、替身进程与页面，覆盖启动与再次核验。"""
from contextlib import nullcontext
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from knowledge.test.query import preview_launcher as launcher
from knowledge.test.query.test_bge_launcher import cli
from knowledge.test.query.test_preview_owner import lab, listener


PORT = 18771
URL = "http://127.0.0.1:18771/front/chat.html"


def test_qwen_command_file():
    entry = launcher.ROOT / "start-qwen-preview.cmd"
    assert entry.is_file(), "缺少本机联合工作台入口"
    original = (launcher.ROOT / "start-bge-preview.cmd").read_text(encoding="ascii")
    assert entry.read_text(encoding="ascii") == original.replace("--live-bge", "--live-qwen")


def _config(root, bge):
    local = root / "knowledge/temp_data/preview"
    local.mkdir(exist_ok=True, parents=True)
    qwen, packages = root / "合成 模型", root / "合成 插件"
    for file in (qwen / "model.safetensors", qwen / "config.json", qwen / "tokenizer.json",
                 packages / "milvus_lite/adapter/grpc/server.py", packages / "faiss/__init__.py"):
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(b"fake")
    for name, location in (("bge", bge), ("qwen", qwen), ("lite", packages)):
        (local / f"{name}.txt").write_text(str(location) + "\n", encoding="utf-8-sig")
    return ["-I", "-B", "-X", "utf8", "knowledge/test/query/qwen_lite_preview.py", str(bge),
            "--qwen", str(qwen), "--packages", str(packages), "--lifetime", "28800"]


@pytest.fixture
def entry(cli, monkeypatch, isolated):
    cli.args = _config(launcher.ROOT, cli.models)

    def run(*flags):
        monkeypatch.setattr(sys, "argv", ["launcher", "--live-qwen", *flags])
        return launcher.main()

    cli.run = run
    return cli


@pytest.mark.parametrize("state", ["free", "starting", "ready", "blocked", "race", "exited"])
@pytest.mark.parametrize("mode", ["open", "--no-open", "--check"])
def test_qwen_launch(entry, mode, state, capsys):
    first = {"race": "ready", "exited": "free"}.get(state, state)
    entry.inspect.side_effect = [first, "blocked" if state == "race" else "ready", "ready"]
    if state == "exited":
        entry.start.return_value.poll.return_value = 1
    check = mode == "--check"
    success = (state not in ("blocked", "exited") and not (check and first != "ready")
               and not (mode == "open" and state == "race"))
    assert entry.run(*([] if mode == "open" else [mode])) == int(not success)
    assert all(c.args == (PORT, launcher.ROOT, Path(sys.executable)) for c in entry.inspect.call_args_list)
    assert entry.start.call_count == int(not check and first == "free")
    locks = [] if check else [launcher.LOCAL / "start-qwen.lock"]
    if entry.start.called:
        locks.append(launcher.LOCAL / "qwen-service.lock")
        args, options = entry.start.call_args
        assert args[0] == [sys.executable, *entry.args]
        assert options["cwd"] == launcher.ROOT and options["creationflags"] & 0x08000000
        assert not options.get("shell")
        env = options["env"]
        assert "PYTHONPATH" not in env and "SYNTH_PRIVATE" not in env.values()
        assert env["PYTHON_DOTENV_DISABLED"] == env["HF_HUB_OFFLINE"] == env["TRANSFORMERS_OFFLINE"] == "1"
    assert [call.args[0] for call in entry.lock.call_args_list] == locks
    if success and mode == "open":
        entry.open.assert_called_once_with(URL)
    else:
        entry.open.assert_not_called()
    output = capsys.readouterr()
    assert (URL in output.out) == success and "SYNTH_PRIVATE" not in output.out + output.err


@pytest.mark.parametrize("busy", ["start", "service"])
def test_qwen_busy_never_respawns(entry, busy):
    entry.lock.side_effect = [nullcontext(False)] if busy == "start" else [nullcontext(True), nullcontext(False)]
    assert entry.run() == 1
    assert entry.lock.call_args.args[0] == launcher.LOCAL / ("start-qwen.lock" if busy == "start" else "qwen-service.lock")
    entry.start.assert_not_called()
    entry.open.assert_not_called()


@pytest.mark.parametrize("name", ["bge.txt", "lite.txt", "qwen.txt"])
@pytest.mark.parametrize("fault", ["empty", "relative", "multi", "absent", "unknown", "network", "bad_file"])
def test_qwen_invalid_configuration(entry, name, fault, capsys):
    config = launcher.LOCAL / name
    current = config.read_text(encoding="utf-8-sig").strip()
    if fault == "absent":
        config.unlink()
    elif fault == "bad_file":
        file = {"bge.txt": "bge-m3/sparse_linear.pt", "qwen.txt": "model.safetensors",
                "lite.txt": "milvus_lite/adapter/grpc/server.py"}[name]
        (Path(current) / file).write_bytes(b"")
    else:
        value = {"empty": "", "relative": "test", "multi": current + "\n--SYNTH_PRIVATE",
                 "unknown": current + "_SYNTH_PRIVATE", "network": "//host.invalid/share/fake"}[fault]
        config.write_text(value, encoding="utf8")
    assert entry.run() == 1
    entry.start.assert_not_called()
    entry.open.assert_not_called()
    out = capsys.readouterr()
    assert name in out.out and current not in out.out and "SYNTH_PRIVATE" not in out.out + out.err


@pytest.mark.parametrize("flag", ["--workbench", "--live-bge", "--live-q", "--port", "--qwen", "--packages"])
def test_qwen_no_scope_override(entry, flag):
    with pytest.raises(SystemExit) as failure:
        entry.run(flag)
    assert failure.value.code == 2
    entry.lock.assert_not_called()
    entry.start.assert_not_called()


def _owner(lab, forwarded=True):
    from knowledge.test.query.qwen_page import expected_qwen_page

    bge = lab.root / "中文 权重"
    bge.mkdir(parents=True)
    args = _config(lab.root, bge)
    lab.network.return_value = [listener(PORT)]
    page = Path("knowledge/api/agent_workbench.html")
    (lab.root / page).parent.mkdir(parents=True)
    (lab.root / page).write_bytes((launcher.ROOT / page).read_bytes())
    lab.response.read.return_value = expected_qwen_page(lab.root)

    def process(pid, exe):
        obj = Mock(pid=pid)
        obj.exe.return_value = str(exe)
        obj.cwd.return_value = str(lab.root)
        obj.cmdline.return_value = [str(exe), *args]
        obj.create_time.return_value = float(pid)
        return obj

    child = process(21, sys._base_executable if forwarded else lab.exe)
    child.parent.return_value = process(20, lab.exe) if forwarded else None
    lab.proc.return_value = child
    return child


@pytest.mark.parametrize("forwarded", [True, False])
def test_qwen_owner_requires_page_and_process(lab, forwarded):
    child = _owner(lab, forwarded)
    assert lab.inspect(PORT) == "ready"
    lab.http.assert_called_once()
    conn, method, path = lab.http.call_args.args
    assert (conn.host, conn.port, method, path) == ("127.0.0.1", PORT, "GET", "/front/chat.html")
    lab.response.read.assert_called_once_with(len(lab.response.read.return_value) + 1)
    assert lab.network.call_count == 2
    child.environ.assert_not_called()


@pytest.mark.parametrize("fault", [
    "script", "bge", "qwen", "packages", "lifetime", "extra", "cwd", "parent", "wildcard", "multiple", "config",
])
def test_qwen_reject_before_read(lab, fault):
    child = _owner(lab)
    command = child.cmdline.return_value
    if fault == "extra":
        command.extend(["--port", str(PORT)])
    elif fault == "cwd":
        child.cwd.return_value = str(lab.root.parent)
    elif fault == "parent":
        child.parent.return_value.cmdline.return_value.pop()
    elif fault == "wildcard":
        lab.network.return_value = [listener(PORT, ip="0.0.0.0")]
    elif fault == "multiple":
        lab.network.return_value.append(listener(PORT, pid=22))
    elif fault == "config":
        (lab.root / "knowledge/temp_data/preview/lite.txt").write_text("relative", encoding="utf8")
    else:
        command[{"script": 5, "bge": 6, "qwen": 8, "packages": 10, "lifetime": 12}[fault]] = "other"
    assert lab.inspect(PORT) == "blocked"
    lab.network.assert_called_once()
    lab.http.assert_not_called()


@pytest.mark.parametrize("fault", ["legacy", "extra", "truncated", "redirect", "mime", "pid", "config_and_process"])
def test_qwen_recheck_before_reuse(lab, fault):
    from knowledge.test.query.workbench_catalog import expected_page

    child = _owner(lab)
    content = lab.response.read.return_value
    if fault == "legacy":
        lab.response.read.return_value = expected_page(lab.root, live=True)
    elif fault in ("extra", "truncated"):
        lab.response.read.return_value = content + b"!" if fault == "extra" else content[:-1]
    elif fault == "redirect":
        lab.response.status = 302
    elif fault == "mime":
        lab.response.getheader.return_value = "text/plain"
    elif fault == "pid":
        child.create_time.side_effect = [21., 22.]
    else:
        def replace(_):
            other = lab.root / "other"
            other.mkdir()
            (lab.root / "knowledge/temp_data/preview/qwen.txt").write_text(str(other), encoding="utf8")
            for process in (child, child.parent.return_value):
                process.cmdline.return_value[8] = str(other)
            return content
        lab.response.read.side_effect = replace
    assert lab.inspect(PORT) == "blocked"
    lab.http.assert_called_once()


@pytest.mark.parametrize("name", ["bge", "qwen", "lite"])
def test_qwen_directory_matches_host_before_launch(entry, name):
    # 宿主要求 resolve() 与传入值一致。即使 .. 最终仍指向原目录，也不能先发起预热。
    path = launcher.LOCAL / f"{name}.txt"
    model = Path(path.read_text(encoding="utf-8-sig").strip())
    indirect = model / ".." / model.name
    assert indirect.is_dir() and indirect.resolve() == model
    path.write_text(str(indirect), encoding="utf8")
    entry.inspect.side_effect = ["free", "ready", "ready"]
    assert entry.run() == 1
    entry.start.assert_not_called()
    entry.open.assert_not_called()


@pytest.mark.parametrize("delay,expected", [(340, 0), (365, 1)])
def test_wait_for_preheat_once(entry, monkeypatch, delay, expected):
    clock = SimpleNamespace(now=0.)
    monkeypatch.setattr(launcher.time, "monotonic", lambda: clock.now)
    monkeypatch.setattr(launcher.time, "sleep", lambda t: setattr(clock, "now", clock.now + t))
    entry.inspect.side_effect = lambda *_: "ready" if clock.now >= delay else "free"
    assert entry.run("--no-open") == expected
    assert clock.now == min(delay, 360)
    entry.start.assert_called_once()
    entry.open.assert_not_called()
