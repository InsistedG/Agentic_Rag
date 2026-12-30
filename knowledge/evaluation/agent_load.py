"""仅用于受控服务回放的内部计时。对外只输出汇总。"""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from math import ceil
from threading import Lock
from time import perf_counter

from knowledge.processor.query_process.agent.service import Outcome


_CODES = {"direct", "clarify", "facts", "yes", "no", "unknown", "conflict", "failed"}


def _summary(samples):
    """最近秩分位。缺失样本单独计数，以毫秒报告。"""
    points = sorted(n for n in samples if n is not None)
    result = {"n": len(points)}
    for quantile in (50, 95):
        index = ceil(len(points) * quantile / 100) - 1
        result[f"p{quantile}"] = round(points[index] * 1000, 3) if points else None
    return result


def run_load(cases, execute, *, workers, clock=perf_counter):
    """每一名本地调用方收到终态后发起下一请求。无外部 HTTP 与网络排队时间。"""
    if type(workers) is not int or workers not in (1, 4):
        raise ValueError("invalid_load")
    lock = Lock()
    active = peak = 0

    def call(case):
        nonlocal active, peak
        first = attempts = failure = None
        with lock:
            active += 1
            peak = max(active, peak)
        start = clock()

        def progress(label):
            nonlocal first
            if first is None and isinstance(label, str) and label.strip():
                first = clock() - start

        try:
            out = execute(case, progress)
            if (not isinstance(out, Outcome) or out.code not in _CODES
                    or type(out.attempts) is not int or not 0 <= out.attempts <= 12
                    or not isinstance(out.text, str) or (out.code != "failed" and not out.text.strip())):
                failure = "invalid"
            else:
                attempts = out.attempts
                if out.code == "failed":
                    failure = "failed"
        except TimeoutError:
            failure = "timeout"
        except Exception:
            failure = "error"
        finally:
            elapsed = clock() - start
            with lock:
                active -= 1
        return failure, first, elapsed, attempts

    start = clock()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        records = list(pool.map(call, cases))
    elapsed = clock() - start
    errors = Counter(row[0] for row in records if row[0])
    return {
        "submitted": len(records), "workers": workers, "peak": peak,
        "success": len(records) - errors.total(), "failures": dict(errors),
        "progress": _summary(row[1] for row in records),
        "body": _summary(row[2] for row in records if not row[0]),
        "failed_terminal": _summary(row[2] for row in records if row[0]),
        "terminal": _summary(row[2] for row in records),
        "throughput": round(len(records) / elapsed, 3) if elapsed > 0 else None,
        "tools": sum(row[3] for row in records if row[3] is not None),
        "unknown_tools": sum(row[3] is None for row in records),
        "tokens": None, "cost": None,
    }
