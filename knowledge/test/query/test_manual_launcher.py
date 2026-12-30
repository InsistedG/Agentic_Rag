"""SC-375 / TEST-375 手册工作台轻量检查与归属。"""
from contextlib import nullcontext
from hashlib import sha256
from pathlib import Path
import sys

import pytest

from knowledge.test.query import preview_launcher as launcher
from knowledge.test.query.test_bge_launcher import cli
from knowledge.test.query.test_display_launcher import _config
from knowledge.test.query.test_preview_owner import lab, listener, prepare


PORT = 18773
URL = "http://127.0.0.1:18773/front/chat.html"


def arguments(root, models):
    args = _config(root, models)
    args.insert(-2, "--manual")
    return args


@pytest.fixture
def reader(lab, isolated):
    from knowledge.test.query.markdown_page import expected_manual_page

    prepare(lab, forwarded=True)
    weights = lab.root / "本机 权重"
    weights.mkdir()
    args = arguments(lab.root, weights)
    child = lab.proc.return_value
    for process in (child, child.parent.return_value):
        process.cmdline.return_value = [process.exe.return_value, *args]
    lab.network.return_value = [listener(PORT)]
    lab.response.read.return_value = expected_manual_page(launcher.ROOT)
    return lab, child


def test_current_page_is_approved(reader):
    lab, child = reader
    data = lab.response.read.return_value
    assert len(data) == 25953
    assert sha256(data).hexdigest() == "19f49dc651315274099042312fbb2d2e6bc70dd52d8418b00a5409690587fc5b"
    assert lab.inspect(PORT) == "ready"
    assert lab.network.call_count == 2
    conn, method, path = lab.http.call_args.args
    assert (conn.host, conn.port, method, path) == ("127.0.0.1", PORT, "GET", "/front/chat.html")
    lab.response.read.assert_called_once_with(len(data) + 1)
    child.environ.assert_not_called()


@pytest.mark.parametrize("fault", ["script", "parent", "omit", "extra", "cwd", "port", "config", "plugin"])
def test_invalid_owner(reader, fault):
    lab, child = reader
    if fault == "script":
        child.cmdline.return_value[5] = "other"
    elif fault == "parent":
        child.parent.return_value.cmdline.return_value.remove("--manual")
    elif fault == "omit":
        child.cmdline.return_value.remove("--manual")
    elif fault == "extra":
        child.cmdline.return_value.append("--manual")
    elif fault == "cwd":
        child.cwd.return_value = str(lab.root.parent)
    elif fault == "port":
        lab.network.return_value = [listener(PORT, ip="0.0.0.0")]
    else:
        name = "bge" if fault == "config" else "lite"
        (lab.root / f"knowledge/temp_data/preview/{name}.txt").write_text("relative", encoding="utf8")
    assert lab.inspect(PORT) == "blocked"
    lab.http.assert_not_called()
    lab.network.assert_called_once()


@pytest.mark.parametrize("fault", ["same_size", "wrong_page", "extra", "short", "process", "mime", "redirect"])
def test_full_page_and_second_check(reader, fault):
    lab, child = reader
    body = lab.response.read.return_value
    if fault == "same_size":
        changed = body.replace(b"9300000000000042", b"9300000000000043")
        assert len(changed) == len(body) and changed != body
        lab.response.read.return_value = changed
    elif fault == "wrong_page":
        from knowledge.test.query.scoped_page import expected_scoped_page
        lab.response.read.return_value = expected_scoped_page(launcher.ROOT)
    elif fault in ("extra", "short"):
        lab.response.read.return_value = body + b" " if fault == "extra" else body[:-1]
    elif fault == "process":
        child.create_time.side_effect = [10., 12.]
    elif fault == "mime":
        lab.response.getheader.return_value = "text/plain"
    else:
        lab.response.status = 302
    assert lab.inspect(PORT) == "blocked"
    lab.http.assert_called_once()


# SC-376 / TEST-376 独立命令、复用和超时。
@pytest.fixture
def manual(cli, monkeypatch, isolated):
    cli.args = arguments(launcher.ROOT, cli.models)

    def run(*args):
        monkeypatch.setattr(sys, "argv", ["launcher", "--live-manual", *args])
        return launcher.main()

    cli.run = run
    return cli


def test_manual_cmd():
    base = (launcher.ROOT / "start-display-preview.cmd").read_text(encoding="ascii")
    assert (launcher.ROOT / "start-manual-preview.cmd").read_text(encoding="ascii") == base.replace(
        "--live-display", "--live-manual")


@pytest.mark.parametrize("mode", ["open", "--check", "--no-open"])
@pytest.mark.parametrize("initial", ["ready", "free", "starting", "blocked", "exited", "race"])
def test_launch(manual, mode, initial, capsys):
    checking = mode == "--check"
    first = {"exited": "free", "race": "ready"}.get(initial, initial)
    manual.inspect.side_effect = [first, "blocked" if initial == "race" else "ready", "ready"]
    if initial == "exited":
        manual.start.return_value.poll.return_value = 1
    ok = initial not in ("blocked", "exited") and (not checking or first == "ready")
    ok = ok and not (mode == "open" and initial == "race")
    assert manual.run(*([] if mode == "open" else [mode])) == int(not ok)
    assert all(c.args == (PORT, launcher.ROOT, Path(sys.executable)) for c in manual.inspect.call_args_list)
    assert manual.start.call_count == int(not checking and first == "free")
    locks = [] if checking else [launcher.LOCAL / "start-manual.lock"]
    if manual.start.called:
        locks.append(launcher.LOCAL / "manual-service.lock")
        args, options = manual.start.call_args
        assert args[0] == [sys.executable, *manual.args]
        assert options["cwd"] == launcher.ROOT and options["creationflags"] & 0x08000000 and not options.get("shell")
        env = options["env"]
        assert "PYTHONPATH" not in env and "SYNTH_PRIVATE" not in env.values()
        assert env["PYTHON_DOTENV_DISABLED"] == env["HF_HUB_OFFLINE"] == env["TRANSFORMERS_OFFLINE"] == "1"
    assert [c.args[0] for c in manual.lock.call_args_list] == locks
    if mode == "open" and ok:
        manual.open.assert_called_once_with(URL)
    else:
        manual.open.assert_not_called()
    output = capsys.readouterr()
    assert (URL in output.out) == ok and "SYNTH_PRIVATE" not in output.out + output.err


@pytest.mark.parametrize("fault", ["start", "service", "lite", "bge"])
def test_busy_or_missing(manual, fault):
    if fault in ("lite", "bge"):
        (launcher.LOCAL / f"{fault}.txt").write_text("broken", encoding="utf8")
    else:
        manual.lock.side_effect = [nullcontext(False)] if fault == "start" else [nullcontext(True), nullcontext(False)]
    assert manual.run() == 1
    manual.start.assert_not_called()
    manual.open.assert_not_called()


@pytest.mark.parametrize("flag", ["--live-qwen", "--live-display", "--live-bge", "--workbench", "--port", "--live-m"])
def test_exclusive_mode(manual, flag):
    with pytest.raises(SystemExit) as error:
        manual.run(flag)
    assert error.value.code == 2
    manual.lock.assert_not_called()
    manual.start.assert_not_called()


def test_timeout(manual, monkeypatch):
    clock = [0.]
    monkeypatch.setattr(launcher.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(launcher.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s))
    assert manual.run() == 1 and clock[0] == 360
    manual.start.assert_called_once()
    manual.open.assert_not_called()
