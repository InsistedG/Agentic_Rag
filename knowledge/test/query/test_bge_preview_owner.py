"""TEST-317 / SC-317 只认可当前工作树、指定本机权重及实时工作台。"""
import json
from pathlib import Path
import sys
from unittest.mock import Mock

import pytest

from knowledge.test.query import workbench_catalog
from knowledge.test.query.test_bge_live_preview import host
from knowledge.test.query.test_preview_owner import lab, listener


PORT = 18770
SCRIPT = "knowledge/test/query/bge_live_preview.py"


@pytest.fixture
def live(lab):
    lab.models = lab.root / "中文 权重" / "BAAI"
    lab.models.mkdir(parents=True)
    lab.config = lab.root / "knowledge/temp_data/preview/bge.txt"
    lab.config.parent.mkdir(parents=True)
    lab.config.write_bytes(("\ufeff" + str(lab.models) + "\r\n").encode())
    lab.args = ["-I", "-B", "-X", "utf8", SCRIPT, str(lab.models), "--lifetime", "28800"]
    return lab


@pytest.mark.parametrize("start,end", [("", ""), ("", "\n"), ("\ufeff", "\r\n")])
def test_live_arguments(live, start, end):
    """路径包含中文和空格，权重内容另由派生前检查。"""
    live.config.write_bytes((start + str(live.models) + end).encode())
    assert callable(getattr(workbench_catalog, "live_arguments", None)), "缺少固定的本机模型启动参数"
    assert workbench_catalog.live_arguments(live.root) == live.args


@pytest.mark.parametrize("invalid", [
    "", ".", "relative/BAAI", "\n{}", "{}\n\n", "{}\n{}", "{} --lifetime 1",
    "{}/missing", "{}\x00", "file", "missing", "encoding",
])
def test_live_arguments_invalid(live, invalid):
    if invalid == "missing":
        live.config.unlink()
    elif invalid == "encoding":
        live.config.write_bytes(b"\xff")
    else:
        text = str(live.config) if invalid == "file" else invalid.format(live.models, live.models)
        live.config.write_text(text, encoding="utf8")
    with pytest.raises((ValueError, OSError)):
        workbench_catalog.live_arguments(live.root)


@pytest.mark.parametrize("network", [r"\\host.invalid\share\BAAI", "//host.invalid/share/BAAI",
                                      r"\\?\UNC\host.invalid\share\BAAI"])
def test_live_arguments_refuse_network_before_stat(live, monkeypatch, network):
    live.config.write_text(network, encoding="utf8")
    monkeypatch.setattr(Path, "is_dir", lambda *_: pytest.fail("不得探测网络位置"))
    with pytest.raises(ValueError):
        workbench_catalog.live_arguments(live.root)


def test_live_arguments_refuse_mapped_drive(live, monkeypatch):
    """Windows 映射盘也带本地盘符，不能仅靠 UNC 前缀判断。"""
    if sys.platform != "win32":
        return
    import ctypes
    monkeypatch.setattr(ctypes.windll.kernel32, "GetDriveTypeW", Mock(return_value=4))
    monkeypatch.setattr(Path, "is_dir", lambda *_: pytest.fail("不得探测映射盘目录"))
    with pytest.raises(ValueError):
        workbench_catalog.live_arguments(live.root)


def _prepare(live, forwarded):
    live.network.return_value = [listener(PORT)]
    page = Path("knowledge/api/agent_workbench.html")
    live.page = live.root / page
    live.page.parent.mkdir(parents=True)
    live.page.write_bytes(page.read_text(encoding="utf8").replace("\n", "\r\n").encode())

    def process(pid, exe):
        result = Mock(pid=pid)
        result.exe.return_value = str(exe)
        result.cwd.return_value = str(live.root)
        result.cmdline.return_value = [str(exe), *live.args]
        result.create_time.return_value = float(pid)
        return result

    child = process(21, sys._base_executable if forwarded else live.exe)
    child.parent.return_value = process(20, live.exe) if forwarded else None
    live.proc.return_value = child
    return child


def test_live_catalog_bytes(live):
    """显式按已验收目录生成期望值，不能让检查器和宿主一起改错。"""
    _prepare(live, False)
    layouts = tuple(("H1", d, "S1", "S2") for d in ("D1", "D2", "D3", "D5"))
    metadata = json.dumps(dict(interfaces=("A1", "B2"), layouts=layouts, simulated=True, liveBge=True))
    expected = live.page.read_text(encoding="utf8").replace("__WORKBENCH_DATA__", metadata).encode()
    assert getattr(workbench_catalog, "LIVE_INTERFACES", None) == ("A1", "B2")
    assert workbench_catalog.LIVE_LAYOUTS == layouts
    assert workbench_catalog.expected_page(live.root, live=True) == expected
    assert workbench_catalog.expected_page(live.root) != expected


@pytest.mark.parametrize("forwarded", [False, True])
def test_live_owner_ready(live, host, forwarded):
    """用真实宿主的响应核对动态模板，检查器不得载入模型。"""
    child = _prepare(live, forwarded)
    client, model, _ = host
    response = client.get("/front/chat.html")
    assert response.status_code == 200
    live.response.read.return_value = response.content
    assert live.inspect(PORT) == "ready"
    assert workbench_catalog.expected_page(live.root, live=True) == response.content
    live.http.assert_called_once()
    conn, method, path = live.http.call_args.args
    assert (conn.host, conn.port, method, path) == ("127.0.0.1", PORT, "GET", "/front/chat.html")
    live.response.read.assert_called_once_with(len(response.content) + 1)
    assert live.network.call_count == 2
    child.environ.assert_not_called()
    if forwarded:
        child.parent.return_value.environ.assert_not_called()
    model.compute_score.assert_not_called()


def test_live_owner_free(live):
    live.network.return_value = [listener(18767)]
    assert live.inspect(PORT) == "free"
    live.proc.assert_not_called()
    live.http.assert_not_called()


@pytest.mark.parametrize("problem", [
    "exe", "argv0", "cwd", "parent", "parent_cwd", "parent_cmd", "missing_config", "invalid_config",
    "missing_weights", "isolation", "script", "root", "duration", "extra", "wildcard", "duplicate",
    "missing_marker", "duplicate_marker",
])
def test_live_owner_refuse_before_http(live, problem, capsys):
    child = _prepare(live, True)
    args = child.cmdline.return_value
    if problem == "exe":
        child.exe.return_value = "other.exe"
    elif problem == "cwd":
        child.cwd.return_value += "-copy"
    elif problem == "parent":
        child.parent.return_value = None
    elif problem == "parent_cwd":
        child.parent.return_value.cwd.return_value += "-copy"
    elif problem == "parent_cmd":
        child.parent.return_value.cmdline.return_value.pop()
    elif problem == "missing_config":
        live.config.unlink()
    elif problem == "invalid_config":
        live.config.write_text("relative", encoding="utf8")
    elif problem == "missing_weights":
        live.models.rmdir()
    elif problem == "extra":
        args.extend(["--port", "18770"])
    elif problem == "wildcard":
        live.network.return_value = [listener(PORT, ip="0.0.0.0")]
    elif problem == "duplicate":
        live.network.return_value.append(listener(PORT, pid=22))
    elif problem.endswith("_marker"):
        marker = b"__WORKBENCH_DATA__"
        live.page.write_bytes(live.page.read_bytes().replace(marker, b"" if problem == "missing_marker" else marker * 2))
    else:
        args[{"argv0": 0, "isolation": 1, "script": 5, "root": 6, "duration": 8}[problem]] = "other"
    assert live.inspect(PORT) == "blocked"
    live.http.assert_not_called()
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("problem", [
    "redirect", "mime", "missing", "extra", "legacy", "live", "simulated", "layout", "interface",
])
def test_live_owner_wrong_page(live, problem):
    _prepare(live, False)
    expected = workbench_catalog.expected_page(live.root, live=True)
    if problem == "redirect":
        live.response.status = 302
    elif problem == "mime":
        live.response.getheader.return_value = "text/plain"
    elif problem == "legacy":
        expected = workbench_catalog.expected_page(live.root)
    elif problem in ("missing", "extra"):
        expected = expected[:-1] if problem == "missing" else expected + b"x"
    else:
        edits = {"live": (b'"liveBge": true', b'"liveBge": false'),
                 "simulated": (b'"simulated": true', b'"simulated": false'),
                 "layout": (b'"D5"', b'"D4"'), "interface": (b'"B2"', b'"C1"')}
        changed = expected.replace(*edits[problem])
        assert changed != expected
        expected = changed
    live.response.read.return_value = expected
    assert live.inspect(PORT) == "blocked"
    live.http.assert_called_once()


@pytest.mark.parametrize("problem", ["pid", "parent", "gone", "config", "config_and_command"])
def test_live_owner_change_during_http(live, problem):
    """同一 PID 和时间不足以证明所指模型目录没有变化。"""
    child = _prepare(live, True)
    parent = child.parent.return_value
    body = workbench_catalog.expected_page(live.root, live=True)

    def read(size):
        assert size == len(body) + 1
        if problem == "pid":
            child.create_time.return_value += 1
        elif problem == "parent":
            parent.create_time.return_value += 1
        elif problem == "gone":
            live.network.return_value = []
        else:
            other = live.root / "other"
            other.mkdir()
            live.config.write_text(str(other), encoding="utf8")
            if problem == "config_and_command":
                for process in (child, parent):
                    process.cmdline.return_value[6] = str(other)
        return body

    live.response.read.side_effect = read
    assert live.inspect(PORT) == "blocked"
    live.http.assert_called_once()
