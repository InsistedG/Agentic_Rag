"""单题的内存客户端。节点在同一受限工作线程内连续编码和取片。"""
from threading import Lock, local
from types import SimpleNamespace

from knowledge.processor.query_process.agent.planning import search_text
from knowledge.processor.query_process.prompt import HYDE_PROMPT_TEMPLATE
from .bge_cases import cases, corpus
from .bge_replay import _Memory

_HYPOTHESIS = "D3 配有 HDMI 和 VGA 接口。"
_QUERY = "D3 HDMI 与 VGA 同时输出 1080p 75Hz"
_TABLE_ANSWERS = {
    "D1 HDMI 与 VGA 同时输出 1080p 75Hz": "D1 配有 HDMI 和 VGA 接口。",
    "D2 HDMI 与 VGA 同时输出 1080p 75Hz": "D2 配有 HDMI 和 VGA 接口。",
    _QUERY: _HYPOTHESIS,
    "A1 接口": "A1 提供接口说明。",
    "B2 接口": "B2 提供接口说明。",
}


def hyde_text():
    return f"{_QUERY} {_HYPOTHESIS}"


def table_hyde_texts():
    return [f"{query} {answer}" for query, answer in _TABLE_ANSWERS.items()]


class Bindings:
    """线程内消费一次编码，整题共享对重复和缺失调用的检查。"""

    def __init__(self, intent, documents, queries, *, tables=False):
        if type(tables) is not bool:
            raise ValueError("invalid_bge_inputs")
        if tables:
            from .bge_tables import table_corpus
            sources, answers = table_corpus(), _TABLE_ANSWERS
        else:
            sources, answers = corpus(), {_QUERY: _HYPOTHESIS}
        questions = cases().values()
        texts = {search_text(g) for q in questions for g in q.goals}
        texts.update(table_hyde_texts() if tables else [hyde_text()])
        if (intent not in questions or set(queries) != texts
                or any(type(row.get(k)) is not type(v) or row[k] != v
                       for row, frozen in zip(documents, sources, strict=True)
                       for k, v in frozen.items())):
            raise ValueError("invalid_bge_inputs")
        self.local = local()
        self.lock = Lock()
        self.failed = False
        self.started = set()
        self.targets = {}
        self.prompts = {}
        self.hyde = set()
        for goal in intent.goals:
            text = search_text(goal)
            self.targets[text] = _Memory(goal, documents, queries)
            if text in answers:
                combined = f"{text} {answers[text]}"
                self.prompts[HYDE_PROMPT_TEMPLATE.format(query=text)] = combined, answers[text]
                self.hyde.add(combined)
                self.targets[combined] = _Memory(goal, documents, queries, text=combined)

    def _reject(self):
        # 即使上游捕获异常后继续交付，也不能把本题计为通过。
        self.failed = True
        raise ValueError("unexpected_bge_call")

    def embed(self, texts):
        with self.lock:
            if (not isinstance(texts, list) or len(texts) != 1 or type(texts[0]) is not str
                    or texts[0] not in self.targets or texts[0] in self.started
                    or hasattr(self.local, "memory")
                    or (texts[0] in self.hyde and getattr(self.local, "pending", None) != texts[0])):
                self._reject()
            if texts[0] in self.hyde:
                del self.local.pending
            self.started.add(texts[0])
            self.local.memory = self.targets[texts[0]]
            return self.local.memory.embed(texts)

    def hybrid_search(self, **opts):
        with self.lock:
            if not hasattr(self.local, "memory"):
                self._reject()
            memory = self.local.memory
            del self.local.memory
        # 耗时的两路内积互不阻塞。请求失败不恢复绑定，check 会发现缺片。
        return memory.hybrid_search(**opts)

    def invoke(self, prompt):
        with self.lock:
            if (type(prompt) is not str or prompt not in self.prompts
                    or hasattr(self.local, "pending") or hasattr(self.local, "memory")
                    or any(not m.expected for t, m in self.targets.items() if t not in self.hyde)):
                self._reject()
            # 同一题内 A1、B2 可并发补查。即使向量相同，也只能在本线程消费对应型号。
            self.local.pending, answer = self.prompts.pop(prompt)
            return SimpleNamespace(content=answer)

    def check(self):
        if self.failed or any(len(m.expected) != 5 for m in self.targets.values()):
            raise ValueError("incomplete_bge_calls")
        return {(m.item, "hyde" if m.text in self.hyde else "embedding"): m.expected
                for m in self.targets.values()}
