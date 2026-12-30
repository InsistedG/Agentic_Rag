"""已选商品的真实 Agent 查询。凭证、客户端、进度和授权留在图外。"""
import re
import unicodedata
from typing import Literal
from uuid import uuid4

from pydantic import Field

from knowledge.processor.query_process.agent.context import Budget
from knowledge.processor.query_process.agent.controller import Controller
from knowledge.processor.query_process.agent.graph import AgentGraph, _load
from knowledge.processor.query_process.agent.model import StructuredModel
from knowledge.processor.query_process.agent.planning import Plan, Step, validate_plan
from knowledge.processor.query_process.agent.routing import Entity, Goal, Intent, route
from knowledge.processor.query_process.agent.tools import ToolRun
from knowledge.processor.query_process.retrieval.contracts import Contract

from .live_health import fault
from .live_evidence import LiveEvidence
from .live_manual_service import _context, _hint, check_selection, private_agent_text


def _clarification(catalog, items, question):
    question = unicodedata.normalize("NFKC", question)
    if len(items) == 1 and re.search(r"对比(?!度)|比较两|两款|这两台|另一款|分别有哪些", question):
        return "请在“对比商品”中选中第二款商品。"
    # 完整型号边界，避免 L540 被误认作 L540x。目录中同名短码只与选品核对。
    def models(name):
        return {word.casefold() for word in re.findall(r"[A-Za-z][\w-]*", name, re.ASCII)
                if len(word) >= 4 and re.search(r"\d", word)}

    known = set().union(*(models(name) for name in catalog))
    selected = set().union(*(models(name) for name in items))
    # 只为目录已有的“系列-数字”格式识别新尾码，不把 HDMI 版本等规格当成型号。
    families = {word.split("-")[0] for word in known if re.fullmatch(r"[a-z]+\d*-\d+[a-z]*", word)}
    mentioned = models(question) - selected
    if known & mentioned or any(word.partition("-")[0] in families and re.fullmatch(
            r"[a-z]+\d*-\d+[a-z]*", word) for word in mentioned):
        return "问题中的型号与所选商品不同，请先调整商品选择。"
    return ""


class Task(Contract):
    slot: int = Field(ge=1, le=2)
    terms: str = Field(min_length=1, max_length=80)
    tool: Literal["embedding", "hyde", "kg"]
    after: tuple[int, ...] = Field(max_length=1)


class Tasks(Contract):
    tasks: tuple[Task, ...] = Field(min_length=1, max_length=2)


class LiveRun(ToolRun):
    def __init__(self, service, cancelled):
        super().__init__(service.registry, isolated=True, snapshot=uuid4().hex, budget=6)
        self.service = service
        if cancelled is not None:
            self.cancelled = self.authority.cancelled = cancelled

    def perform(self, step, goal, round_no=1):
        result = super().perform(step, goal, round_no)
        if result.attempt.status in ("error", "timeout"):
            fault(self.service, step.tool)
        return result

    def _node(self, channel, config):
        from knowledge.tools.embedding_utils import generate_hybrid_embeddings

        node = super()._node(channel, config)

        def encode(texts):
            with self.service.encoding_lock:
                self.check()
                try:
                    return generate_hybrid_embeddings(texts)
                except Exception:
                    fault(self.service, "encoding")
                    raise

        node.encode = encode
        if channel == "kg":
            node.tool_llm = lambda **_: self.service.kg_client
            node._neo4j_session = self.service.read_session
        elif channel == "hyde":
            node.tool_llm = lambda: self.service.hyde_client
        return node


class LiveGraph(AgentGraph):
    def __init__(self, run, model, question, preferences, progress):
        self.question, self.preferences, self.progress = question, preferences, progress
        super().__init__(run, model, width=2)

    def _plan(self, state):
        path = state["decision"]["path"]
        if path == "fast":
            self.progress("快速查证")
            return super()._plan(state)
        if path != "agentic":
            raise ValueError("invalid_route")
        try:
            return self._dynamic(state)
        except ValueError:
            return {"stop": "plan_rejected"}

    def _dynamic(self, state):
        self.progress("规划商品与依赖")
        intent = _load(Intent, state["intent"])
        tasks = self.model.ask(
            "为每款商品安排一次只读检索。按 products 中从 1 起的 slot 编号，每款恰好一次。"
            "terms 用中文提炼本商品手册检索词，保留关键英文参数和限制，不含型号。"
            "通常用 embedding 混合检索，故障描述可选 hyde，部件关联可选 kg。"
            "after 填必须先成功的其他 slot 整数数组，独立比较填空数组。"
            + _hint(self.preferences), _context(intent.items, self.question, self.preferences), Tasks).tasks
        by_slot = {t.slot: t for t in tasks}
        if (len(tasks) != len(intent.items) or set(by_slot) != set(range(1, len(intent.items)+1))
                or any(not t.terms.strip() or not t.terms.isprintable()
                       or private_agent_text(t.terms) for t in tasks)):
            raise ValueError("invalid_plan")
        goals = tuple(Goal(key=f"g{i}", item=name, attribute="手册 " + by_slot[i].terms.strip())
                      for i, name in enumerate(intent.items, 1))
        intent = intent.model_copy(update={"goals": goals})
        plan = Plan(version=1, steps=tuple(
            Step(key=f"g{t.slot}", goal=f"g{t.slot}", tool=t.tool, after=tuple(f"g{n}" for n in t.after))
            for t in tasks))
        validate_plan(plan, intent, self.run.remaining)
        self._check_actions(plan, intent, 1)
        return {"intent": intent.model_dump(mode="json"), "plan": plan.model_dump(mode="json")}

    def _collect(self, state):
        self.progress("证据融合与重排")
        return super()._collect(state)


def prepare(service, items, question, progress):
    check_selection(service.catalog, items, question, agent=True)
    items = tuple(items)
    progress("识别问题")
    direct = route(Intent(question=question)).path == "direct"
    prompt = "你好，请选择商品并告诉我想核对的规格或接法。" if direct else _clarification(
        service.catalog, items, question)
    if prompt:
        return dict(path="direct" if direct else "clarify", answer=prompt, eligible=False,
                    sources=[], missing=[], retrieved=0, checked=0, rounds=0, steps=[], usage=Budget().chat_usage())
    # 页面已经确认主体。仅向路由器补齐省略的主语，不修改用户传给规划和核验的问题。
    text = question if len(items) > 1 or question.startswith(items[0]) else items[0] + " " + question
    intent = Intent(question=text, entities=tuple(Entity(mention=x, name=x) for x in items),
                    goals=tuple(Goal(key=f"g{i}", item=x, attribute="手册 " + question[:110])
                                for i, x in enumerate(items, 1)))
    return intent


def execute(service, items, question, *, preferences=None, progress=lambda _: None, cancelled=None,
            compact=False, optimized=False, observer=None, semantic=False, scoped=False):
    if (type(optimized) is not bool or type(semantic) is not bool or type(scoped) is not bool
            or (optimized and compact) or (semantic and scoped)
            or ((semantic or scoped) and (optimized or compact is not False or preferences is not None))):
        raise ValueError("invalid_strategy")
    intent = prepare(service, items, question, progress)
    if isinstance(intent, dict):
        return intent
    budget = Budget(limit=12)
    run = LiveRun(service, cancelled)
    run.bind_model_budget(budget)
    model = StructuredModel(service.client, budget=budget, reply=1024, check=run.check, compact=compact)
    graph = LiveGraph(run, model, question, preferences, progress)
    if scoped:
        from .live_scope import ScopedEvidence
        evidence = ScopedEvidence(graph, service.confirm)
    elif semantic:
        from .live_constraints import SemanticEvidence
        evidence = SemanticEvidence(graph, service.confirm)
    elif optimized:
        from .live_decisions import FocusedEvidence
        evidence = FocusedEvidence(graph, service.confirm)
    else:
        evidence = LiveEvidence(graph, service.confirm)
    evidence.observer = observer
    out = Controller(graph, progress=progress, grader=evidence,
                     reuse_single_step=optimized or semantic or scoped).invoke(intent)
    if out.state.get("stop"):
        raise ValueError("plan_rejected")
    return publish(out, evidence, run, budget)


def publish(out, evidence, run, budget):
    result = evidence.publish(out)
    run.check()
    retrieved = sum(len(row["candidates"]) for part in (out.state, *out.state["increments"])
                    for row in part["rows"].values())
    goals = {g["key"]: g["item"] for g in out.state["intent"]["goals"]}
    targets = {s["key"]: goals[s["goal"]] for s in out.state["plan"]["steps"]}
    steps = [dict(item=targets[a.task], tool=a.channel, status=a.status, round=a.round) for a in out.attempts]
    return dict(result, path=out.state["decision"]["path"], steps=steps, retrieved=retrieved,
                rounds=out.rounds, usage=budget.chat_usage())
