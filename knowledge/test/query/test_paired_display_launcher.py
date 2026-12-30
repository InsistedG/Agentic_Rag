"""SC-425 / TEST-425 · 独立比较页的端口、进程、页面和命令隔离。"""
from pathlib import Path
import sys

import pytest

from knowledge.test.query import preview_launcher as launcher
from knowledge.test.query.test_bge_launcher import cli
from knowledge.test.query.test_preview_owner import lab, listener, prepare


PORT = 18778
ARGS = ["-B", "-X", "utf8", "-m", "knowledge.test.query.paired_display_preview"]


@pytest.mark.parametrize("fault", ["", "port", "parent", "root", "page", "host", "pid"])
def test_paired_owner(lab, fault):
    child = prepare(lab, forwarded=True)
    for p in (child, child.parent.return_value):
        p.cmdline.return_value = [p.exe.return_value, *ARGS]
    lab.network.return_value = [listener(PORT)]
    page = Path(__file__).with_name("paired_display_lab.html")
    lab.page.with_name(page.name).write_bytes(page.read_bytes())
    lab.response.read.return_value = page.read_text("utf8").encode()
    if fault == "port":
        child.cmdline.return_value += ["--port", "18777"]
    elif fault == "parent":
        child.parent.return_value.cmdline.return_value[-1] = "knowledge.test.query.catalog_session_preview"
    elif fault == "root":
        child.cwd.return_value = str(lab.root.parent)
    elif fault == "host":
        lab.network.return_value = [listener(PORT, ip="0.0.0.0")]
    elif fault == "pid":
        child.create_time.side_effect = [1, 2]
    elif fault == "page":
        lab.response.read.return_value = lab.response.read.return_value.replace(b"D1", b"D3")
    assert lab.inspect(PORT) == ("blocked" if fault else "ready")
    if fault in ("port", "parent", "root", "host"):
        lab.http.assert_not_called()
    else:
        lab.http.assert_called_once()


@pytest.mark.parametrize("mode", ["open", "--check", "--no-open"])
@pytest.mark.parametrize("state", ["free", "ready", "blocked", "race"])
def test_paired_cli(cli, monkeypatch, mode, state):
    flags = [] if mode == "open" else [mode]
    monkeypatch.setattr(sys, "argv", ["launcher", "--paired-display", *flags])
    monkeypatch.setattr(launcher, "session_python", lambda root: Path(sys.executable))
    monkeypatch.setattr(launcher, "choose_python", lambda root: pytest.fail("不应绕过会话解释器"))
    cli.inspect.side_effect = ["ready" if state == "race" else state,
                               "blocked" if state == "race" else "ready", "ready"]
    ok = state != "blocked" and (state, mode) not in [("free", "--check"), ("race", "open")]
    assert launcher.main() == int(not ok)
    assert all(c.args == (PORT, launcher.ROOT, Path(sys.executable)) for c in cli.inspect.call_args_list)
    assert cli.start.call_count == int(state == "free" and mode != "--check")
    if cli.start.called:
        args, options = cli.start.call_args
        assert args == ([sys.executable, *ARGS],)
        assert options["cwd"] == launcher.ROOT and options["creationflags"] & 0x08000000
        assert "PYTHONPATH" not in options["env"] and "SYNTH_PRIVATE" not in options["env"].values()
    if mode == "--check":
        cli.lock.assert_not_called()
    else:
        cli.lock.assert_called_once_with(launcher.LOCAL / "start-paired-display.lock")
    if ok and mode == "open":
        cli.open.assert_called_once_with("http://127.0.0.1:18778/front/chat.html")
    else:
        cli.open.assert_not_called()


@pytest.mark.parametrize("flag", ["--catalog-session", "--session-manual", "--live-manual", "--live-bge", "--workbench"])
def test_exclusive(cli, monkeypatch, flag):
    monkeypatch.setattr(sys, "argv", ["launcher", "--paired-display", flag])
    with pytest.raises(SystemExit) as error:
        launcher.main()
    assert error.value.code == 2
    cli.lock.assert_not_called()
    cli.start.assert_not_called()
