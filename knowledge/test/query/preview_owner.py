"""本机合成预览的只读归属检查。"""
import sys
from contextlib import closing
from hashlib import sha256
from http.client import HTTPConnection, HTTPException
from pathlib import Path

import psutil

if __package__:
    from .qwen_page import expected_qwen_page
    from .scoped_page import expected_scoped_page
    from .session_manual_page import ARGUMENTS as SESSION_ARGS, render as session_page
    from .workbench_catalog import display_arguments, expected_page, live_arguments, manual_arguments, qwen_arguments
else:  # -I 启动器仅将同目录加入搜索路径。
    from qwen_page import expected_qwen_page
    from scoped_page import expected_scoped_page
    from session_manual_page import ARGUMENTS as SESSION_ARGS, render as session_page
    from workbench_catalog import display_arguments, expected_page, live_arguments, manual_arguments, qwen_arguments


_PREVIEWS = {18765: "memory", 18766: "recovery", 18767: "workbench",
             18770: "bge_live", 18771: "qwen_lite", 18772: "scoped", 18773: "manual", 18776: "manual_memory",
             18777: "catalog_session", 18778: "paired_display", 18780: "b1_lab"}
# SC-375 用真实分块器生成的 7.75 页面。检查进程不导入分块器、图或模型。
_MANUAL_SIZE = 25953
_MANUAL_SHA256 = "19f49dc651315274099042312fbb2d2e6bc70dd52d8418b00a5409690587fc5b"
_HOST = "127.0.0.1"


def _owner(port, root, python):
    sockets = [s for s in psutil.net_connections(kind="tcp")
               if s.status == psutil.CONN_LISTEN and s.laddr.port == port]
    if not sockets:
        return None
    if len(sockets) != 1 or sockets[0].laddr.ip != _HOST or not sockets[0].pid:
        raise ValueError
    if port in (18777, 18778, 18780):
        args = ["-B", "-X", "utf8", "-m", f"knowledge.test.query.{_PREVIEWS[port]}_preview"]
    elif port == 18776:
        args = list(SESSION_ARGS)
    elif port == 18773:
        args = manual_arguments(root)
    elif port == 18772:
        args = display_arguments(root)
    elif port == 18771:
        args = qwen_arguments(root)
    elif port == 18770:
        args = live_arguments(root)
    else:
        args = ["-B", "-m", f"knowledge.test.query.{_PREVIEWS[port]}_preview",
                "--port", str(port), "--lifetime", "86400"]

    def identity(process, exe):
        if process is None or Path(process.exe()) != exe or Path(process.cwd()) != root:
            raise ValueError
        command = process.cmdline()
        if not command or Path(command[0]) != exe or command[1:] != args:
            raise ValueError
        # 前后两次独立读取本机配置，即便命令与配置同时改变也拒绝复用。
        return process.pid, process.create_time(), tuple(args)

    child = psutil.Process(sockets[0].pid)
    if child.pid != sockets[0].pid:
        raise ValueError
    if Path(child.exe()) == python:
        return identity(child, python)
    # Windows venv 会从虚拟环境转发到基础解释器，两级必须同命令同目录。
    return identity(child, Path(sys._base_executable)), identity(child.parent(), python)


def _check_page(port, root):
    if port == 18780:
        if __package__:
            from .b1_lab_page import render
        else:
            from b1_lab_page import render
        template = root / "knowledge" / "test" / "query" / "catalog_session_lab.html"
        expected = render(template.read_text(encoding="utf-8")).encode()
    elif port == 18776:
        template = root / "knowledge" / "test" / "query" / "memory_lab.html"
        expected = session_page(template.read_text(encoding="utf-8")).encode()
    elif port == 18773:
        expected = None
    elif port == 18772:
        expected = expected_scoped_page(root)
    elif port == 18771:
        expected = expected_qwen_page(root)
    elif port in (18767, 18770):
        expected = expected_page(root, live=port == 18770)
    else:
        page = root / "knowledge" / "test" / "query" / f"{_PREVIEWS[port]}_lab.html"
        expected = page.read_text(encoding="utf-8").encode()
    # 直连回环，无代理、不跟随重定向，不读超出模板所需的任意长度响应。
    try:
        with closing(HTTPConnection(_HOST, port, timeout=1)) as conn:
            conn.request("GET", "/front/chat.html")
            with closing(conn.getresponse()) as response:
                if response.status != 200 or response.getheader("Content-Type") != "text/html; charset=utf-8":
                    return "blocked"
                if port == 18773:
                    body = response.read(_MANUAL_SIZE + 1)
                    valid = len(body) == _MANUAL_SIZE and sha256(body).hexdigest() == _MANUAL_SHA256
                else:
                    valid = response.read(len(expected) + 1) == expected
                return "ready" if valid else "blocked"
    except (TimeoutError, ConnectionRefusedError):
        return "starting"


def inspect_preview(port: int, root: Path, python: Path) -> str:
    """检查固定端口，返回 free、ready、starting 或 blocked。"""
    if type(port) is not int or port not in _PREVIEWS:
        return "blocked"
    try:
        owner = _owner(port, root, python)
        if owner is None:
            return "free"
        result = _check_page(port, root)
        return result if _owner(port, root, python) == owner else "blocked"
    except (psutil.Error, OSError, ValueError, HTTPException):
        return "blocked"
