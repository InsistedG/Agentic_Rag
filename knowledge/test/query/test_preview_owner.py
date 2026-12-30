"""TEST-135 / SC-135 仅识别本工作树的两个预览，测试不读取实际进程、不联网。"""
from http.client import HTTPConnection
import sys
from types import SimpleNamespace
from unittest.mock import Mock, create_autospec

import psutil
import pytest

from knowledge.test.query.preview_owner import inspect_preview


def listener(port=18765, ip="127.0.0.1", pid=21, status="LISTEN"):
    return SimpleNamespace(status=status, pid=pid, laddr=SimpleNamespace(ip=ip, port=port))


@pytest.fixture
def lab(tmp_path, isolated, monkeypatch):
    root = tmp_path / "中文 副本"
    exe = root / "Scripts" / "python.exe"
    network = Mock(return_value=[listener()])
    proc = Mock()
    http = create_autospec(HTTPConnection.request)
    response = Mock(status=200)
    response.getheader.return_value = "text/html; charset=utf-8"
    response.read.return_value = "合成预览\n".encode()
    monkeypatch.setattr(HTTPConnection, "getresponse", lambda self: response)
    monkeypatch.setattr(psutil, "net_connections", network)
    monkeypatch.setattr(psutil, "Process", proc)
    monkeypatch.setattr(HTTPConnection, "request", http)
    return SimpleNamespace(root=root, exe=exe, network=network, proc=proc, http=http, response=response,
                           inspect=lambda port=18765: inspect_preview(port, root, exe))


def prepare(lab, port=18765, forwarded=False):
    name = "memory" if port == 18765 else "recovery"
    lab.network.return_value = [listener(port)]
    lab.page = lab.root / "knowledge" / "test" / "query" / f"{name}_lab.html"
    lab.page.parent.mkdir(parents=True)
    lab.page.write_bytes("合成预览\r\n".encode())
    args = ["-B", "-m", f"knowledge.test.query.{name}_preview", "--port", str(port), "--lifetime", "86400"]

    def process(pid, path):
        result = Mock(pid=pid)
        result.exe.return_value = str(path)
        result.cwd.return_value = str(lab.root)
        result.cmdline.return_value = [str(path), *args]
        result.create_time.return_value = float(pid)
        return result

    child = process(21, sys._base_executable if forwarded else lab.exe)
    child.parent.return_value = process(20, lab.exe) if forwarded else None
    lab.proc.return_value = child
    return child


@pytest.mark.parametrize("port,status", [(18765, "free"), (18766, "free"), (18764, "blocked"),
                                         (18765.0, "blocked"), ("18765", "blocked")])
def test_preview_owner_free(lab, port, status):
    """TEST-135 / SC-135 非预览端口不检查进程，空闲时不发 HTTP。"""
    lab.network.return_value = [listener(9999), listener(18765, status="TIME_WAIT")]
    assert lab.inspect(port) == status
    lab.proc.assert_not_called()
    lab.http.assert_not_called()


@pytest.mark.parametrize("port", [18765, 18766])
@pytest.mark.parametrize("forwarded", [True, False])
def test_preview_owner_ready(lab, port, forwarded, monkeypatch):
    """TEST-135 / SC-135 直连当前工作树，包括虚拟环境转发父进程。"""
    child = prepare(lab, port, forwarded)
    monkeypatch.setenv("HTTP_PROXY", "http://proxy.invalid")
    assert lab.inspect(port) == "ready"
    lab.http.assert_called_once()
    conn, method, url = lab.http.call_args.args
    assert (conn.host, conn.port, method, url) == ("127.0.0.1", port, "GET", "/front/chat.html")
    assert 0 < conn.timeout <= 2
    child.environ.assert_not_called()
    if forwarded:
        child.parent.return_value.environ.assert_not_called()


@pytest.mark.parametrize("error", [TimeoutError, ConnectionRefusedError])
def test_preview_owner_starting(lab, error):
    """TEST-135 / SC-135 正确归属的启动竞争允许短暂等候。"""
    prepare(lab)
    lab.http.side_effect = error
    assert lab.inspect() == "starting"


@pytest.mark.parametrize("error", [psutil.AccessDenied(), OSError("sensitive")])
def test_preview_owner_unreadable(lab, error, capsys):
    """TEST-135 / SC-135 读取失败时不显示进程信息。"""
    lab.network.side_effect = error
    assert lab.inspect() == "blocked"
    lab.http.assert_not_called()
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("listeners", [
    [listener(ip="0.0.0.0")], [listener(ip="::")], [listener(ip="127.0.0.2")],
    [listener(pid=None)], [listener(pid=0)], [listener(), listener(pid=22)],
])
def test_preview_owner_other_listener(lab, listeners):
    """TEST-135 / SC-135 多监听、非回环及无主端口必须拒绝。"""
    lab.network.return_value = listeners
    assert lab.inspect() == "blocked"
    lab.proc.assert_not_called()
    lab.http.assert_not_called()


@pytest.mark.parametrize("problem", [
    "exe", "argv0", "cwd", "module", "port", "extra", "lifetime", "denied", "gone",
    "missing_parent", "parent_exe", "parent_cwd", "parent_cmd",
])
def test_preview_owner_other_process(lab, problem, capsys):
    """TEST-135 / SC-135 命令、解释器或目录有任何差异都拒绝。"""
    child = prepare(lab, forwarded="parent" in problem)
    parent = child.parent.return_value
    args = child.cmdline.return_value
    if problem == "exe":
        child.exe.return_value = "foreign.exe"
    elif problem == "cwd":
        child.cwd.return_value += "-copy"
    elif problem == "extra":
        args.append("private-arg")
    elif problem == "denied":
        child.cmdline.side_effect = psutil.AccessDenied()
    elif problem == "gone":
        lab.proc.side_effect = psutil.NoSuchProcess(21)
    elif problem == "missing_parent":
        child.parent.return_value = None
    elif problem == "parent_exe":
        parent.exe.return_value = "other.exe"
    elif problem == "parent_cwd":
        parent.cwd.return_value += "-copy"
    elif problem == "parent_cmd":
        parent.cmdline.return_value.pop()
    else:
        args[{"argv0": 0, "module": 3, "port": 5, "lifetime": 7}[problem]] = "private-arg"
    assert lab.inspect() == "blocked"
    lab.http.assert_not_called()
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("change", ["pid", "exit", "pid_reuse", "cwd", "parent"])
def test_preview_owner_changed_during_request(lab, change):
    """TEST-135 / SC-135 响应期间复核 PID 和进程创建时间。"""
    child = prepare(lab, forwarded=True)
    if change == "pid":
        lab.network.side_effect = [[listener()], [listener(pid=22)]]
    elif change == "exit":
        lab.network.side_effect = [[listener()], []]
    elif change == "pid_reuse":
        child.create_time.side_effect = [1, 2]
    elif change == "parent":
        child.parent.return_value.create_time.side_effect = [1, 2]
    else:
        child.cwd.side_effect = [str(lab.root), "other"]
    assert lab.inspect() == "blocked"
    lab.http.assert_called_once()


@pytest.mark.parametrize("problem", ["redirect", "error", "mime", "content", "extra", "missing"])
def test_preview_owner_wrong_page(lab, problem):
    """TEST-135 / SC-135 响应码、内容类型、长度和 HTML 必须一致。"""
    prepare(lab)
    if problem in ("redirect", "error"):
        lab.response.status = 307 if problem == "redirect" else 500
    elif problem == "mime":
        lab.response.getheader.return_value = "text/plain"
    elif problem == "content":
        lab.response.read.return_value = b"other"
    elif problem == "extra":
        lab.response.read.return_value += b"+"
    else:
        lab.page.unlink()
    assert lab.inspect() == "blocked"
    assert lab.http.call_count == (0 if problem == "missing" else 1)
