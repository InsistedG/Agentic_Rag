"""本机工作台只对固定的 45 片和标准目标计算内积，禁止在线编码。"""
from copy import deepcopy
import math
from threading import local
from types import SimpleNamespace


def _goals(*, modes):
    from knowledge.processor.query_process.agent.planning import search_text
    from .bge_bindings import _QUERY, hyde_text
    from .bge_cases import cases

    if type(modes) is not bool:
        raise ValueError("invalid_modes_flag")
    goals = {search_text(g): g for intent in cases().values() for g in intent.goals}
    goals[hyde_text()] = goals[_QUERY]
    if modes:
        from .bge_modes import mode_cases
        # 同一型号在不同频率下是不同目标。原九个目标及一次 D3 补查保持原位。
        additions = [text.replace("75Hz", "60Hz") for text in goals if text.endswith(" 75Hz")]
        expected = (*goals, *additions)
        goals.update((search_text(g), g) for intent in mode_cases().values() for g in intent.goals)
        if len(goals) != 17 or tuple(goals) != expected:
            raise ValueError("invalid_mode_targets")
    return goals


def query_texts(*, modes=False):
    """编码进程和索引共用同一份有序目标清单。"""
    return tuple(_goals(modes=modes))


def _restore(data, goals, *, modes):
    from .bge_cases import corpus
    from .bge_probe import restore

    # restore 会原位还原稀疏下标，必须先隔离调用方仍持有的清单。
    payload = deepcopy(data)
    if type(payload) is not dict or payload.keys() != {"documents", "queries"}:
        raise ValueError
    docs, queries = payload["documents"], payload["queries"]
    if (type(docs) is not list or type(queries) is not dict or len(docs) != 45
            or len(queries) != (17 if modes else 10) or modes and tuple(queries) != tuple(goals)):
        raise ValueError
    for records, fields, sparse in (
        (docs, {"content", "title", "item_name", "chunk_id", "dense_vector", "sparse_vector"}, "sparse_vector"),
        (queries.values(), {"dense", "sparse"}, "sparse"),
    ):
        for row in records:
            if (type(row) is not dict or row.keys() != fields or type(row[sparse]) is not dict
                    or any(type(k) is not str or len(k) > 10 or int(k) >= 2**32 - 1 for k in row[sparse])):
                raise ValueError
    return restore(payload, corpus(), goals)


class LiveIndex:
    """只读向量共享，每次检索独占取证回执。"""

    def __init__(self, data, *, modes=False, scoped_delivery=False, markdown_delivery=False):
        from .bge_bindings import hyde_text
        from knowledge.tools.milvus_utils import query_deadline

        if (type(markdown_delivery) is not bool or markdown_delivery
                and (modes is not True or scoped_delivery is not False)):
            raise ValueError("invalid_markdown_delivery")
        self._markdown_delivery = markdown_delivery
        if markdown_delivery:
            from .bge_markdown import delivery_goals
            self._goals = delivery_goals()
        else:
            self._goals = _goals(modes=modes)
        self._modes = modes
        if type(scoped_delivery) is not bool or scoped_delivery and not modes:
            raise ValueError("invalid_scoped_delivery")
        self._scoped_delivery = scoped_delivery
        try:
            if markdown_delivery:
                from .bge_markdown import verify_manifest
                self._documents, self._queries = verify_manifest(data, delivery=True)
            elif scoped_delivery:
                from .bge_distractors import verify_manifest
                self._documents, self._queries = verify_manifest(data, delivery=True)
            else:
                self._documents, self._queries = _restore(data, self._goals, modes=modes)
        except (ValueError, TypeError, OverflowError, RecursionError):
            raise ValueError("invalid_live_index") from None
        self._combined = hyde_text()
        self._deadline = query_deadline
        self._local = local()

    def _take(self):
        # 工作线程可复用。先移除上一步状态，取消或异常均不把绑定留给下一次操作。
        current = self._deadline.get()
        deadline, pending = self._local.__dict__.pop("binding", (None, None))
        return pending if deadline == current else None

    def invoke(self, prompt):
        from knowledge.processor.query_process.prompt import HYDE_PROMPT_TEMPLATE
        from .bge_bindings import _HYPOTHESIS, _QUERY

        if (self._take() is not None or type(prompt) is not str
                or prompt != HYDE_PROMPT_TEMPLATE.format(query=_QUERY)):
            raise ValueError("invalid_live_prompt")
        self._local.binding = self._deadline.get(), self._combined
        return SimpleNamespace(content=_HYPOTHESIS)

    def embed(self, texts):
        from .bge_replay import _Memory

        pending = self._take()
        if (type(texts) is not list or len(texts) != 1 or type(texts[0]) is not str
                or texts[0] not in self._goals
                or pending != (self._combined if texts[0] == self._combined else None)):
            raise ValueError("invalid_live_target")
        text = texts[0]
        memory = _Memory(self._goals[text], self._documents, self._queries, text=text)
        vectors = memory.embed(texts)
        self._local.binding = self._deadline.get(), (memory, vectors["dense"][0], vectors["sparse"][0])
        return vectors

    def _take_search(self, options):
        bound = self._take()
        if type(bound) is not tuple:
            raise ValueError("missing_live_target")
        memory, dense, sparse = bound
        if self._modes:
            # SDK 请求保留 embed 输出的原对象。即使两个频率的数值相同，也不能重放先前的向量。
            try:
                d, s = options["reqs"]
                if d.data[0] is not dense or s.data[0] is not sparse:
                    raise ValueError("wrong_mode_binding")
            except (TypeError, AttributeError, KeyError, IndexError):
                raise ValueError("invalid_mode_request") from None
        return memory

    def hybrid_search(self, **kwargs):
        from .bge_probe import _validate

        memory = self._take_search(kwargs)
        try:
            # 再检查实际 SDK 输入，不能让布尔值通过与原始数值的相等比较。
            dense, sparse = kwargs["reqs"]
            (vector,), (weights,) = dense.data, sparse.data
            _validate(vector, weights)
            rows, = memory.hybrid_search(**kwargs)
            if type(rows) is not list or len(rows) != 5:
                raise ValueError
            # 只接受本次内积返回的完整五片，保持 SDK 原生整数键和顺序。
            sources = {int(row["chunk_id"]) for row in memory.rows}
            for hit, expected in zip(rows, memory.expected, strict=True):
                doc, score = hit["entity"], hit["distance"]
                key = doc["chunk_id"]
                if (hit.keys() != {"entity", "distance"}
                        or doc.keys() != {"chunk_id", "content", "item_name", "title"}
                        or type(key) is not int or doc["item_name"] != memory.item
                        or type(score) is not float or not math.isfinite(score)
                        or (str(key), doc["content"], doc["title"], score) != expected):
                    raise ValueError
                sources.remove(key)
            if sources:
                raise ValueError
            return [rows]
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
            raise ValueError("invalid_live_search") from None
