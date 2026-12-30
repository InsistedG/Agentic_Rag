"""SPEC-139 · B1 实验室命令、端口与页面归属。"""
from pathlib import Path
import sys

import pytest

from knowledge.test.query import preview_launcher as launcher
from knowledge.test.query.b1_lab_page import render
from knowledge.test.query.test_bge_launcher import cli
from knowledge.test.query.test_preview_owner import lab, listener, prepare


PORT = 18780
ARGS = ["-B", "-X", "utf8", "-m", "knowledge.test.query.b1_lab_preview"]


@pytest.mark.parametrize("fault", ["", "parent", "args", "cwd", "ipv4", "pid", "template", "body", "old", "missing"])
def test_b1_lab_owner(lab, fault):
    """TEST-449 / SC-449 · 仅复用本工作树的进程及完全匹配的派生页面。"""
    child = prepare(lab, forwarded=True)
    for process in (child, child.parent.return_value):
        process.cmdline.return_value = [process.exe.return_value, *ARGS]
    lab.network.return_value = [listener(PORT)]
    path = Path(__file__).with_name("catalog_session_lab.html")
    source = path.read_text("utf8")
    template = lab.page.with_name(path.name)
    if fault != "missing":
        template.write_text(source if fault != "template" else source + source, encoding="utf8")
    lab.response.read.return_value = render(source).encode()
    if fault == "parent":
        child.parent.return_value.cmdline.return_value[-1] = "knowledge.test.query.catalog_session_preview"
    elif fault == "args":
        child.cmdline.return_value += ["--host", "localhost"]
    elif fault == "cwd":
        child.cwd.return_value = str(lab.root.parent)
    elif fault == "ipv4":
        lab.network.return_value = [listener(PORT, ip="0.0.0.0")]
    elif fault == "pid":
        child.create_time.side_effect = [1, 2]
    elif fault == "body":
        lab.response.read.return_value += b"!"
    elif fault == "old":
        lab.response.read.return_value = source.encode()
    assert lab.inspect(PORT) == ("blocked" if fault else "ready")
    if fault in ("parent", "args", "cwd", "ipv4", "template", "missing"):
        lab.http.assert_not_called()
    else:
        lab.http.assert_called_once()


@pytest.mark.parametrize("mode", ["open", "--check", "--no-open"])
@pytest.mark.parametrize("state", ["free", "ready", "blocked", "race"])
def test_b1_lab_cli(cli, monkeypatch, mode, state):
    """TEST-449 / SC-449 · 检查只读，启动至多一次，打开前再次核对身份。"""
    flags = [] if mode == "open" else [mode]
    monkeypatch.setattr(sys, "argv", ["launcher", "--b1-lab", *flags])
    monkeypatch.setattr(launcher, "session_python", lambda _: Path(sys.executable))
    monkeypatch.setattr(launcher, "choose_python", lambda _: pytest.fail("错误的解释器来源"))
    cli.inspect.side_effect = ["ready", "blocked"] if state == "race" else [state, "ready", "ready"]
    ok = state != "blocked" and (state, mode) not in [("free", "--check"), ("race", "open")]
    assert launcher.main() == int(not ok)
    assert cli.inspect.called and all(c.args == (PORT, launcher.ROOT, Path(sys.executable))
                                      for c in cli.inspect.call_args_list)
    assert cli.start.call_count == int(state == "free" and mode != "--check")
    if cli.start.called:
        args, options = cli.start.call_args
        assert args == ([sys.executable, *ARGS],)
        assert options["cwd"] == launcher.ROOT and options["creationflags"] & 0x08000000
        assert "PYTHONPATH" not in options["env"] and "SYNTH_PRIVATE" not in options["env"].values()
        assert options["env"]["PYTHON_DOTENV_DISABLED"] == "1"
    if mode == "--check":
        cli.lock.assert_not_called()
    else:
        cli.lock.assert_called_once_with(launcher.LOCAL / "start-b1-lab.lock")
    if ok and mode == "open":
        cli.open.assert_called_once_with("http://127.0.0.1:18780/front/chat.html")
    else:
        cli.open.assert_not_called()


@pytest.mark.parametrize("flag", ["--paired-display", "--catalog-session", "--session-manual", "--live-display",
                                  "--live-manual", "--live-bge", "--live-qwen", "--workbench"])
def test_exclusive(cli, monkeypatch, flag):
    monkeypatch.setattr(sys, "argv", ["launcher", "--b1-lab", flag])
    with pytest.raises(SystemExit) as error:
        launcher.main()
    assert error.value.code == 2
    cli.start.assert_not_called()
    cli.lock.assert_not_called()
