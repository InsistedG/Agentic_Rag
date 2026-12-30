"""将预编码目标交给本次实验独占的 Milvus Lite，保留 SDK 原始顺序和分值。"""
import math
from threading import Lock

from .bge_live_index import LiveIndex
from .bge_probe import _validate
from .bge_replay import _COLLECTION, _FIELDS
from knowledge.tools.milvus_utils import query_clock


def _check_hits(groups, target, *, expected_count=5):
    if not isinstance(groups, list) or len(groups) != 1:
        raise ValueError("invalid_lite_groups")
    hits = groups[0]
    if (type(expected_count) is not int or expected_count not in (5, 10)
            or not isinstance(hits, list) or len(hits) != expected_count):
        raise ValueError("incomplete_lite_hits")
    pending = {int(row["chunk_id"]): dict(row, chunk_id=int(row["chunk_id"])) for row in target.rows}
    previous = math.inf
    for hit in hits:
        # Hit.get() 会回查 entity，主键必须在外层实际存在。
        if not isinstance(hit, dict) or "chunk_id" not in hit:
            raise ValueError("missing_lite_pk")
        key, entity, score = hit["chunk_id"], hit.get("entity"), hit.get("distance")
        if (type(key) is not int or key not in pending or not isinstance(entity, dict)
                or type(entity.get("chunk_id")) is not int or entity.keys() != set(_FIELDS)
                or any(entity[k] != pending[key][k] for k in _FIELDS)
                or type(score) is not float or not math.isfinite(score) or score > previous):
            raise ValueError("invalid_lite_hit")
        del pending[key]
        previous = score


class LiteIndex(LiveIndex):
    """复用同线程的一次性查询绑定，不参与任何内积计算。"""

    def __init__(self, data, client, *, modes=False, scoped_delivery=False, markdown_delivery=False):
        super().__init__(data, modes=modes, scoped_delivery=scoped_delivery, markdown_delivery=markdown_delivery)
        self.client = client
        self.search_log = []
        self._lock = Lock()

    def _timeout(self, collection_name, timeout):
        deadline = self._deadline.get()
        if (collection_name != _COLLECTION or deadline is None or type(timeout) not in (int, float)
                or not math.isfinite(timeout) or timeout <= 0):
            raise ValueError("invalid_lite_scope")
        remaining = deadline - query_clock.get()()
        if not math.isfinite(remaining) or remaining <= 0:
            raise TimeoutError
        return min(timeout, remaining)

    def describe_collection(self, *, collection_name, timeout=None):
        timeout = self._timeout(collection_name, timeout)
        return self.client.describe_collection(collection_name=collection_name, timeout=timeout)

    def hybrid_search(self, **kwargs):
        target = self._take_search(kwargs)
        try:
            target.check_request(**kwargs)
            dense, sparse = kwargs["reqs"]
            _validate(dense.data[0], sparse.data[0])
            kwargs["timeout"] = self._timeout(kwargs["collection_name"], kwargs.get("timeout"))
        except (TypeError, AttributeError, KeyError, IndexError, OverflowError):
            raise ValueError("invalid_lite_request") from None
        groups = self.client.hybrid_search(**kwargs)
        _check_hits(groups, target, expected_count=10 if self._scoped_delivery else 5)
        with self._lock:
            self.search_log.append(target.text)
        return groups
