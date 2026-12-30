"""只记录有界故障类别和本地链路统计。没有原文、凭据、异常字符串或高基数标识。"""
from collections import Counter
from threading import Lock

from knowledge.processor.query_process.agent.telemetry import Telemetry


class Health:
    def __init__(self):
        self._faults, self._spans, self._lock = Counter(), Counter(), Lock()
        self.observer = Telemetry(self._record)

    def _record(self, event):
        with self._lock:
            self._spans[event["name"]] += 1

    def fault(self, name):
        if name in ("encoding", "embedding", "hyde", "kg", "plan", "retrieve", "grade", "verify",
                    "failed", "checkpoint", "cleanup", "memory", "storage", "query"):
            with self._lock:
                self._faults[name] += 1

    def summary(self):
        with self._lock:
            return dict(faults=dict(self._faults), spans=dict(self._spans), telemetry=self.observer.stats)


def fault(service, name):
    health = getattr(service, "health", None)
    if health is not None:
        health.fault(name)
