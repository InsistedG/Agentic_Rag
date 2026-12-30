"""只为显式启用的本地进程提供有限重建。生命周期内共用两次重建额度。"""
from contextlib import contextmanager
from threading import Condition, Lock, Thread

from .bge_process import Unavailable

_binding = Lock()
_runtime = None


def current():
    with _binding:
        return _runtime


@contextmanager
def use(runtime):
    """独立启动器在进程边界注册，检索工作线程也能获取同一实例。"""
    global _runtime
    with _binding:
        if _runtime is not None:
            raise Unavailable("already_bound")
        _runtime = runtime
    try:
        runtime.start()
        yield runtime
    finally:
        try:
            runtime.close()
        finally:
            with _binding:
                _runtime = None


class Runtime:
    def __init__(self, factory):
        self._factory = factory
        self._cv = Condition()
        self._state = "new"
        self._generation = self._failures = 0
        self._worker = self._recovery = None

    def snapshot(self):
        with self._cv:
            return dict(state=self._state, generation=self._generation,
                        rebuilds=max(0, self._generation - 1), failures=self._failures)

    def wait_ready(self, timeout):
        with self._cv:
            self._cv.wait_for(lambda: self._state not in ("starting", "recovering"), timeout)
            return self._state == "ready"

    def embed(self, texts):
        from .milvus_utils import _timeout
        return self.call("embed", texts, **_timeout())

    def compute_score(self, pairs):
        from .milvus_utils import _timeout
        return self.call("rank", pairs, **_timeout())

    def _state_to(self, state):
        self._state = state
        self._cv.notify_all()

    def _retire(self):
        if self._worker is not None:
            try:
                self._worker.close()
            except Exception:
                return False  # 无法确认旧进程退出时禁止再占用一份显存。
            self._worker = None
        return True

    def start(self):
        with self._cv:
            if self._state != "new":
                raise Unavailable("not_new")
            self._state_to("starting")
        self._warm()
        if not self.wait_ready(0):
            raise Unavailable("startup_failed")

    def _warm(self):
        while True:
            with self._cv:
                if self._state not in ("starting", "recovering"):
                    return
                self._generation += 1
                try:
                    self._worker = self._factory()
                except Exception:
                    self._worker = None
                worker = self._worker
            try:
                if worker is None:
                    raise Unavailable("startup_failed")
                worker.start()
            except Exception:
                with self._cv:
                    if self._state == "closed":
                        return
                    self._failures += 1
                    if not self._retire() or self._state == "starting" or self._generation >= 3:
                        self._state_to("stopped")
                        return
            else:
                with self._cv:
                    if self._state != "closed":
                        self._state_to("ready")
                return

    def _failed(self, worker):
        with self._cv:
            if self._state != "ready" or worker is not self._worker:
                return
            self._failures += 1
            if not self._retire() or self._generation >= 3:
                self._state_to("stopped")
                return
            self._state_to("recovering")
            self._recovery = Thread(target=self._warm, name="bge-recovery", daemon=True)
            try:
                self._recovery.start()
            except RuntimeError:
                self._recovery = None
                self._state_to("stopped")

    def call(self, action, data, timeout=None):
        with self._cv:
            if self._state != "ready":
                raise Unavailable("not_ready")
            worker = self._worker
        try:
            result = worker.call(action, data, timeout)
        except (TimeoutError, ValueError):
            raise  # 未派发的输入与排队错误不会破坏当前代。
        except Exception:
            self._failed(worker)
            raise Unavailable("worker_failed") from None
        with self._cv:
            if self._state != "ready" or self._worker is not worker:
                raise Unavailable("expired_worker")
        return result

    def close(self):
        with self._cv:
            self._state_to("closed")
            if not self._retire():
                raise Unavailable("cleanup_failed")
            recovery = self._recovery
        if recovery:
            recovery.join(4)
            if recovery.is_alive():
                raise Unavailable("cleanup_failed")
