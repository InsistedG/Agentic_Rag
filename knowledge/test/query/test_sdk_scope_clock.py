"""受控操作需使用同一时钟，HTTP 发送前重新验证作用域。"""
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest

from knowledge.processor.query_process import base
from knowledge.processor.query_process.agent.context import Budget
from knowledge.test.query.test_sdk_scope import _ask, _model, _run
from knowledge.tools import milvus_utils


@pytest.mark.parametrize("fault", [False, True])
def test_sdk_scope_clock_worker(isolated, monkeypatch, fault):
    """TEST-180 / SC-180 在同一工作线程读取注入时钟的绝对截止，再确认异常与普通退出均清理。"""
    now = [50.]
    def work():
        assert milvus_utils.query_deadline.get() == 60.
        now[0] += 3.
        assert milvus_utils._timeout() == {"timeout": 7.}
        if fault:
            raise RuntimeError("offline")
        now[0] = 59.75
        return milvus_utils._timeout()

    def probe():
        assert milvus_utils.query_deadline.get() is None
        assert milvus_utils._timeout() == {}
        # 即使外层只提供真实绝对截止，上一轮模拟时钟也不得再起效。
        token = milvus_utils.query_deadline.set(base.time.monotonic() + 5.)
        try:
            assert 0 < milvus_utils._timeout()["timeout"] <= 5.
        finally:
            milvus_utils.query_deadline.reset(token)

    with ThreadPoolExecutor(max_workers=1) as pool:
        monkeypatch.setattr(base, "_workers", pool)
        if fault:
            with pytest.raises(RuntimeError, match="offline"):
                base.bounded_call(work, 60., lambda: now[0])
        else:
            assert base.bounded_call(work, 60., lambda: now[0]) == {"timeout": .25}
        pool.submit(probe).result(timeout=3)


@pytest.mark.parametrize("reason", ["cancelled", "invalid_scope", "expired"])
def test_sdk_scope_clock_send(isolated, monkeypatch, reason):
    """TEST-180 / SC-180 组装请求时撤权或过期，不可继续调用真实传输。"""
    now, sent, budget, assembled = [14.], [], Budget(), []
    current = _run(now)
    build = httpx.Client.build_request

    def interrupt(*args, **kwargs):
        request = build(*args, **kwargs)
        assembled.append(request.method)
        if reason == "expired":
            now[0] = current.request.deadline
        elif reason == "cancelled":
            current.cancelled.set()
        else:
            current.authority._invalid_scope.set()
        return request

    with _model(sent) as client:
        monkeypatch.setattr(httpx.Client, "build_request", interrupt)
        with pytest.raises(TimeoutError if reason == "expired" else ValueError) as error:
            _ask(current, client, budget)
    assert assembled == ["POST"] and sent == [] and budget.total_calls == 1
    if reason != "expired":
        assert str(error.value) == reason
