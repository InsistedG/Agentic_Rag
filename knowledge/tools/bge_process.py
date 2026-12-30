"""父进程持有的单代本地 BGE。只要响应可能串单就回收整代。"""
import math
import os
from pathlib import Path
import subprocess
import sys
from threading import Event, Lock, Thread
from time import monotonic

from . import bge_protocol as protocol
from .bge_worker import environment


class Unavailable(RuntimeError):
    """当前实例无法再提供推理，禁止复用管道。"""


def _budget(value, limit):
    if value is None:
        return limit
    if type(value) not in (float, int) or (type(value) is float and not math.isfinite(value)):
        raise ValueError("invalid_timeout")
    if value <= 0:
        raise TimeoutError("deadline")
    return min(limit, value)


def _spawn(env):
    options = {}
    # Windows venv 的 python.exe 会再启动解释器。直接使用对应解释器并保留
    # venv 入口，确保 Popen.kill() 回收的是持有显存和管道的进程。
    if os.name == "nt" and sys.prefix != sys.base_prefix:
        options["executable"] = sys._base_executable
        env = {**env, "__PYVENV_LAUNCHER__": sys.executable}
    return subprocess.Popen(
        [sys.executable, "-B", "-u", "-s", "-m", "knowledge.tools.bge_worker"],
        cwd=Path(__file__).resolve().parents[2], env=env, close_fds=True,
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, **options,
    )


class LocalProcess:
    def __init__(self, settings, *, startup=120):
        self._env = environment(settings)
        self._startup = _budget(startup, 120)
        self._state = Lock()
        self._io = Lock()
        self._proc = None
        self._closed = False
        self._ready = False
        self._seq = 0

    def start(self):
        end = monotonic() + self._startup
        with self._state:
            if self._closed or self._proc is not None:
                raise Unavailable("not_new")
            try:
                self._proc = _spawn(self._env)
            except Exception:
                self._closed = True
                raise Unavailable("spawn_failed") from None
        self._exchange(None, "ready", 0, end)
        with self._state:
            if self._closed:
                raise Unavailable("closed")
            self._ready = True

    def call(self, action, data, timeout=None):
        end = monotonic() + _budget(timeout, 30)
        if not self._io.acquire(timeout=max(0., end - monotonic())):
            raise TimeoutError("queue_expired")
        try:
            with self._state:
                if self._closed or not self._ready:
                    raise Unavailable("not_ready")
            frame = protocol.request(self._seq + 1, action, data)
            if monotonic() >= end:
                raise TimeoutError("queue_expired")
            self._seq += 1
            return self._exchange(frame, action, len(data), end)
        finally:
            self._io.release()

    def _exchange(self, frame, action, size, end):
        # Windows 匿名管道不支持 select。阻塞读写只接触本代句柄，
        # 主线程到期或被取消时杀掉子进程，让两端的阻塞都解除。
        child = self._proc
        done = Event()
        replies = []

        def transfer():
            try:
                if child.poll() is not None:
                    return
                if frame is not None:
                    if monotonic() >= end:
                        return
                    child.stdin.write(frame)
                    child.stdin.flush()
                line = child.stdout.readline(protocol.MAX_FRAME + 1)
                replies.append(protocol.response(line, self._seq, action, size))
            except Exception:
                pass  # 只把低基数的不可用状态交给业务。
            finally:
                done.set()

        task = Thread(target=transfer, daemon=True, name="bge-pipe")
        try:
            task.start()
            if not done.wait(max(0., end - monotonic())) or monotonic() >= end:
                raise Unavailable("inference_timeout")
            with self._state:
                if self._closed or not replies or child.poll() is not None:
                    raise Unavailable("worker_failed")
            return replies[0]
        except BaseException:
            self.close()
            raise

    def close(self):
        with self._state:
            self._closed = True
            child = self._proc
            if child is None:
                return
            if child.poll() is None:
                child.kill()
            child.wait(timeout=3)
            # 子进程已退出，Windows 刷新尚未写完的管道可能报 EINVAL。
            # 只有确认句柄实际关闭才可忽略，绝不因此漏掉另一端。
            for stream in (child.stdin, child.stdout):
                try:
                    stream.close()
                except OSError:
                    pass
            if not child.stdin.closed or not child.stdout.closed:
                raise Unavailable("pipe_cleanup_failed")
            self._proc = None
