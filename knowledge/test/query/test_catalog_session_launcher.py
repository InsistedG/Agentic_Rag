"""SC-419 / TEST-419 · 专属目录开关，不接管其它端口和工作树。"""
from pathlib import Path
import sys

import pytest

from knowledge.test.query import preview_launcher as launcher
from knowledge.test.query.test_bge_launcher import cli
from knowledge.test.query.test_preview_owner import lab, listener, prepare


PORT = 18777
URL = "http://127.0.0.1:18777/front/chat.html"
ARGS = ["-B", "-X", "utf8", "-m", "knowledge.test.query.catalog_session_preview"]


@pytest.mark.parametrize("fault", ["", "argv", "parent", "root", "body", "ip", "owner", "redirect", "text"])
def test_catalog_owner(lab, fault):
    child = prepare(lab, forwarded=True)
    for p in (child, child.parent.return_value):
        p.cmdline.return_value = [p.exe.return_value, *ARGS]
    lab.network.return_value = [listener(PORT)]
    sample = Path(__file__).with_name("catalog_session_lab.html").read_text("utf8")
    lab.page.with_name("catalog_session_lab.html").write_text(sample, encoding="utf8")
    lab.response.read.return_value = sample.encode()
    if fault == "argv":
        child.cmdline.return_value.append("--port")
    elif fault == "parent":
        child.parent.return_value.cmdline.return_value[-1] = "knowledge.test.query.manual_memory_preview"
    elif fault == "root":
        child.cwd.return_value = str(lab.root.parent)
    elif fault == "body":
        lab.response.read.return_value = sample.replace("D1", "D9").encode()
    elif fault == "ip":
        lab.network.return_value = [listener(PORT, ip="0.0.0.0")]
    elif fault == "owner":
        child.create_time.side_effect = [1, 2]
    elif fault == "redirect":
        lab.response.status = 302
    elif fault == "text":
        lab.response.getheader.return_value = "text/plain"
    assert lab.inspect(PORT) == ("blocked" if fault else "ready")
    if fault in ("ip", "root", "parent", "argv"):
        lab.http.assert_not_called()
    elif not fault:
        lab.response.read.assert_called_once_with(len(sample.encode())+1)
        assert lab.network.call_count == 2


@pytest.mark.parametrize("mode", ["open", "--no-open", "--check"])
@pytest.mark.parametrize("state", ["ready", "free", "blocked", "race", "exited"])
def test_catalog_launcher(cli, monkeypatch, mode, state):
    flags = [] if mode == "open" else [mode]
    monkeypatch.setattr(sys, "argv", ["launcher", "--catalog-session", *flags])
    runtime = []
    monkeypatch.setattr(launcher, "session_python", lambda root: runtime.append(root) or Path(sys.executable))
    cli.inspect.side_effect = [{"race": "ready", "exited": "free"}.get(state, state),
                               "blocked" if state == "race" else "ready", "ready"]
    if state == "exited":
        cli.start.return_value.poll.return_value = 1
    ok = state not in ("blocked", "exited") and not (state == "race" and mode == "open")
    ok = ok and not (mode == "--check" and state == "free")
    assert launcher.main() == int(not ok) and runtime == [launcher.ROOT]
    assert all(c.args == (PORT, launcher.ROOT, Path(sys.executable)) for c in cli.inspect.call_args_list)
    assert cli.start.call_count == int(state in ("free", "exited") and mode != "--check")
    if cli.start.called:
        args, options = cli.start.call_args
        assert args == ([sys.executable, *ARGS],)
        assert options["creationflags"] & 0x08000000 and options["cwd"] == launcher.ROOT
        assert options["env"]["HF_HUB_OFFLINE"] == options["env"]["PYTHON_DOTENV_DISABLED"] == "1"
        assert "PYTHONPATH" not in options["env"] and "SYNTH_PRIVATE" not in options["env"].values()
    if mode == "--check":
        cli.lock.assert_not_called()
    else:
        cli.lock.assert_called_once_with(launcher.LOCAL / "start-catalog-session.lock")
    if ok and mode == "open":
        cli.open.assert_called_once_with(URL)
    else:
        cli.open.assert_not_called()


@pytest.mark.parametrize("flag", ["--session-manual", "--live-bge", "--live-manual", "--workbench", "--port"])
def test_mutually_exclusive(cli, monkeypatch, flag):
    monkeypatch.setattr(sys, "argv", ["launcher", "--catalog-session", flag])
    with pytest.raises(SystemExit) as error:
        launcher.main()
    assert error.value.code == 2
    cli.lock.assert_not_called()
    cli.start.assert_not_called()
