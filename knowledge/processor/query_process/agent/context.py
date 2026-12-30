"""单次运行持有预算和证据清单，客户端与原始历史不入清单。"""
from threading import Lock
from time import monotonic
import json

from ..retrieval.contracts import Contract
from .grading import Citation


class Budget:
    def __init__(self, *, window=16384, total=65536, limit=16):
        for value, cap in ((window, 16384), (total, 65536), (limit, 16)):
            if type(value) is not int or not 1 <= value <= cap:
                raise ValueError("invalid_budget")
        self.window, self.total, self.limit = window, total, limit
        self.used = self.calls = 0
        self.tool_used = self.tool_calls = 0
        self._reported = self._prompt_tokens = self._completion_tokens = 0
        self._lock = Lock()

    def _record_chat_usage(self, usage):
        """仅由一次性 HTTP 客户端在完整回包后调用。忽略缺项，不从文本推测。"""
        if type(usage) is not dict:
            return
        prompt, completion, total = (usage.get(k) for k in
                                     ("prompt_tokens", "completion_tokens", "total_tokens"))
        if any(type(n) is not int or not 0 < n < 2**63 for n in (prompt, completion, total)):
            return
        if prompt + completion != total:
            return
        with self._lock:
            self._reported += 1
            self._prompt_tokens += prompt
            self._completion_tokens += completion

    def chat_usage(self):
        """独立快照。仅显示有完整回报的模型用量，预留字节和检索次数另计。"""
        with self._lock:
            reserved = self.calls + self.tool_calls
            complete = self._reported == reserved > 0
            return {
                "reserved": reserved, "reported": self._reported,
                "prompt_tokens": self._prompt_tokens if complete else None,
                "completion_tokens": self._completion_tokens if complete else None,
                "total_tokens": self._prompt_tokens + self._completion_tokens if complete else None,
                "cost": None,
            }

    @property
    def total_calls(self):
        with self._lock:
            return self.calls + self.tool_calls

    @property
    def total_used(self):
        with self._lock:
            return self.used + self.tool_used

    def _remaining_locked(self):
        if self.calls + self.tool_calls >= self.limit:
            return 0
        return min(self.window, self.total - self.used - self.tool_used)

    def available(self, reply):
        if type(reply) is not int or reply <= 0:
            raise ValueError("invalid_budget")
        with self._lock:
            return max(0, self._remaining_locked() - reply - 128)

    def reserve(self, messages, reply):
        self._reserve((m.content for m in messages), reply, tool=False)

    def reserve_tool(self, prompt, reply=2048):
        """HyDE 使用字符串，图谱抽取使用消息列表。只有纯文本可按当前口径计量。"""
        from langchain_core.messages import HumanMessage, SystemMessage

        if isinstance(prompt, str):
            texts = (prompt,)
        elif isinstance(prompt, list) and prompt and all(
                isinstance(m, (SystemMessage, HumanMessage)) for m in prompt):
            texts = tuple(m.content for m in prompt)
        else:
            raise ValueError("invalid_prompt")
        if any(not isinstance(text, str) or not text.strip() for text in texts):
            raise ValueError("invalid_prompt")
        self._reserve(texts, reply, tool=True)

    @staticmethod
    def _debit(texts, reply):
        if type(reply) is not int or reply <= 0:
            raise ValueError("invalid_budget")
        return 128 + reply + sum(len(text.encode("utf-8")) for text in texts)

    def fits_with_spare_window(self, messages, reply):
        """只读检查本次结构化请求和另一个完整窗口，不替代实际调用的扣费。"""
        debit = self._debit((m.content for m in messages), reply)
        with self._lock:
            return (self.calls + self.tool_calls + 2 <= self.limit and debit <= self.window
                    and self.used + self.tool_used + debit + self.window <= self.total)

    def _reserve(self, texts, reply, *, tool):
        debit = self._debit(texts, reply)
        with self._lock:
            if debit > self._remaining_locked():
                raise ValueError("model_budget_exhausted")
            if tool:
                self.tool_calls += 1
                self.tool_used += debit
            else:
                self.calls += 1
                self.used += debit


class Manifest(Contract):
    clips: tuple[Citation, ...] = ()
    omitted: tuple[str, ...] = ()
    units: int = 0

    @property
    def payload(self):
        return [clip.public() for clip in self.clips]


def _port_conflict_ref(grade, measured):
    """按成本取首条和第一条不同清单，直接复用分级对端口、数量和顺序的判断。"""
    first = measured[0][-1]
    for _, _, ref, clip in measured[1:]:
        if grade.model_copy(update={"citations": (first, clip)}).status == "conflict":
            return ref
    return None


class ContextManager:
    def __init__(self, run_ref, *, deadline, clock=monotonic):
        self.run_ref, self.deadline, self.clock = run_ref, deadline, clock
        self._storage = {}

    def prepare(self, grades, *, allowance):
        if self.clock() >= self.deadline:
            self._storage.clear()
            raise TimeoutError("expired")
        if type(allowance) is not int or not 0 <= allowance <= 16384:
            raise ValueError("invalid_window")
        # 非空 JSON 数组首项有两侧方括号，后续各多一个逗号和空格。
        groups, total = [], 0
        for g in grades:
            measured = []
            for c in g.citations:
                if json.loads(c.key)[0] != self.run_ref or c.goal != g.goal.key:
                    raise ValueError("invalid_scope")
                public = c.public()
                size = len(json.dumps(public, ensure_ascii=False).encode("utf8")) + 2
                total += size
                measured.append((size, len(c.text), public["ref"], c))
            groups.append((g, measured))

        # 超窗时优先用较小的完整引用覆盖每项、每个方向。充足时保持原有顺序。
        order = []
        for grade, measured in groups:
            status = grade.status
            counts = {"supports": 0, "refutes": 0}
            measured.sort(key=lambda row: row[:3] if total > allowance else row[1:3])
            # 接口清单的两种说法都可能是肯定句。仅截断时，保护足以重现冲突的另一条。
            alternate = None
            if total > allowance and status == "conflict" and grade.goal.attribute == "接口":
                alternate = _port_conflict_ref(grade, measured)
            for size, _, ref, c in measured:
                priority = 0 if ref == alternate else counts[c.polarity]
                # 未发生冲突的独立反证能单独否决，优先于冲突中的半侧。
                order.append((priority, status != "refutes", c.polarity != "refutes",
                              status != "conflict", ref, size, c))
                counts[c.polarity] += 1
        clips, omitted, used = [], [], 0
        for *_, ref, extra, c in sorted(order, key=lambda row: row[:-2]):
            if used + extra <= allowance:
                clips.append(c)
                used += extra
            else:
                self._storage[ref] = c
                omitted.append(ref)
        return Manifest(clips=tuple(clips), omitted=tuple(omitted), units=used)

    def recall(self, ref, run_ref):
        if self.clock() >= self.deadline:
            self._storage.clear()
            return None
        return self._storage.get(ref) if run_ref == self.run_ref else None
