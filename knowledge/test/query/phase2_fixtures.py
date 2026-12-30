"""Phase 2 隔离运行环境。只替换客户端，保留四个真实节点及图。"""
import json
import re
import threading
from collections import Counter
from contextlib import nullcontext
from types import SimpleNamespace

from knowledge.test.query.phase1_preview import _SAMPLES, _SampleModel, _extract, _matches

IDS = {name: 9007199254740993 + i for i, name in enumerate(_SAMPLES)}
SOURCES = ("embedding", "hyde", "kg", "web")


class Lab:
    """通过独立计数与输入捕获检验实际行为，不使用图内账本作为自身判据。"""

    def __init__(self, *, mixed=False, delay=0):
        self.mixed = mixed
        self.model = _SampleModel(delay)
        self.calls = Counter()
        self.lock = threading.RLock()
        self.prompts = []
        self.pairs = []
        self.limits = []
        self.codes = {}

    def count(self, key):
        with self.lock:
            self.calls[key] += 1

    def install(self, patch):
        from knowledge.processor.query_process.config import get_config
        from knowledge.tools import embedding_utils, llm_utils, milvus_utils, neo4j_utils, reranker_utils
        settings = dict(
            long_term_memory_enabled=False, web_public_queries=(), use_search_limits=False,
            rrf_k=60, rrf_embedding_weight=1., rrf_hyde_weight=1., rrf_kg_weight=.7,
            rrf_web_weight=.7, rrf_max_results=10, rerank_min_top_k=3, rerank_max_top_k=10,
            rerank_gap_ratio=.25, rerank_gap_abs=.5, max_context_chars=12000,
            embedding_timeout_s=15., hyde_timeout_s=20., kg_timeout_s=15., web_timeout_s=8.,
            retrieval_timeout_s=25., item_name_collection="items", chunks_collection="chunks",
            entity_name_collection="entities", kg_entity_align_min_score=.6,
        )
        for key, value in settings.items():
            patch.setattr(get_config(), key, value)
        patch.setattr(embedding_utils, "generate_hybrid_embeddings", self.encode)
        patch.setattr(llm_utils, "get_llm_client", lambda *a, **kw: self)
        patch.setattr(milvus_utils, "get_milvus_client", lambda: self)
        patch.setattr(neo4j_utils, "get_neo4j_driver", lambda: self)
        patch.setattr(reranker_utils, "get_reranker_model", lambda: self)

    def invoke(self, prompt):
        if isinstance(prompt, list):
            body = prompt[-1].content
            if body.startswith("用户问题："):
                self.count("kg_model")
                content = {"entities": ["接口"]}
            else:
                self.count("resolve_model")
                question = body.partition("当前用户问题：")[2].partition("\n\n请根据历史会话")[0]
                content = ({"item_names": ["A1", "B2"], "rewritten_query": question}
                           if self.mixed else _extract(None, question, []))
            return SimpleNamespace(content=json.dumps(content, ensure_ascii=False))
        if prompt.startswith("请基于以下用户查询"):
            self.count("hyde_model")
            return SimpleNamespace(content="SYNTH-HYPOTHESIS")
        self.count("answer")
        self.prompts.append(prompt)
        return self.model.invoke(prompt)

    def stream(self, prompt):
        self.count("answer")
        self.prompts.append(prompt)
        yield from self.model.stream(prompt)

    def encode(self, texts):
        self.count("encode")
        with self.lock:
            # 只编码场景类别，避免把题目或对话存入字典。
            labels = [t if t in (*_SAMPLES, "B系列", "C1", "接口") else
                      ("hypothesis" if t.endswith("SYNTH-HYPOTHESIS") else "other") for t in texts]
            numbers = [self.codes.setdefault(x, len(self.codes) + 1) for x in labels]
        return {"dense": [[float(n)] for n in numbers], "sparse": [{0: 1.} for _ in numbers]}

    @staticmethod
    def local(name):
        return {"chunk_id": IDS[name], "item_name": name, "title": name + "手册",
                "content": _SAMPLES[name]}

    def hybrid_search(self, *, collection_name, reqs, limit, **kwargs):
        with self.lock:
            label = next(k for k, v in self.codes.items() if v == reqs[0].data[0][0])
        if collection_name == "items":
            self.count("item_match")
            matches = _matches(None, [label])[0]["matches"]
            return [[{"entity": {"item_name": r["item_name"]}, "distance": r["score"]} for r in matches]]
        if collection_name == "entities":
            self.count("entity_match")
            return [[{"entity": {"entity_name": "接口"}, "distance": .95}]]
        assert collection_name == "chunks"
        source = "hyde" if label == "hypothesis" else "embedding"
        self.count(source)
        self.limits.append((source, reqs[0].limit, reqs[1].limit, limit, reqs[0].expr))
        names = re.findall(r'"([^"]+)"', reqs[0].expr or "")
        if source == "hyde":
            names.reverse()
        return [[{"entity": self.local(n), "distance": .95} for n in names if n in IDS][:limit]]

    def session(self, **kwargs):
        return nullcontext(self)

    def execute_read(self, operation, *args):
        return operation(self, *args)

    def run(self, statement, **params):
        if "nodes" in params:
            self.count("kg_refs")
            rows = [{"chunk_id": IDS[v["item_name"]], "item_name": v["item_name"], "score": 1.}
                    for v in params["nodes"] if v["item_name"] in IDS]
        elif "seed" in params:
            self.count("kg_hop")
            rows = []
        else:
            self.count("kg_seed")
            rows = [{"name": "接口", "item_name": n} for n in params["item_names"] if n in IDS]
        return SimpleNamespace(data=lambda: rows)

    def query(self, **kwargs):
        self.count("kg_load")
        ids = set(re.findall(r"\d+", kwargs["filter"]))
        return [self.local(name) for name, cid in IDS.items() if str(cid) in ids]

    def compute_score(self, pairs):
        self.count("rerank")
        self.pairs.append(pairs)
        return [.9 - .1 * i for i in range(len(pairs))]


class McpProbe:
    """仅替代 MCP 客户端，连接、调用和清理分别计数。"""

    def __init__(self, patch, *, response=None, fail="", cleanup_error=False):
        import sys
        self.response = response
        self.fail = fail
        self.cleanup_error = cleanup_error
        self.events = []
        self.business = []
        self.limits = []

        def create(**options):
            self.events.append("create")
            self.limits.append(options["client_session_timeout_seconds"])
            return self

        patch.setitem(sys.modules, "agents.mcp", SimpleNamespace(MCPServerStreamableHttp=create))

    async def connect(self):
        self.events.append("connect")
        if self.fail == "connect":
            raise TimeoutError

    async def call_tool(self, **options):
        self.events.append("call")
        self.business.append(options)
        if self.fail == "call":
            raise RuntimeError("synthetic_error")
        if self.fail == "no_content":
            return SimpleNamespace(content=[])
        return SimpleNamespace(content=[SimpleNamespace(text=json.dumps(self.response))])

    async def cleanup(self):
        self.events.append("cleanup")
        if self.cleanup_error:
            raise RuntimeError("synthetic_cleanup_error")


class Host:
    """仅限隔离测试进程，按次创建图。不从请求内容选择评测或会话权限。"""

    def __init__(self, *, evaluation=False, config=None, on_run=None, **options):
        self.evaluation = evaluation
        self.config = config
        self.on_run = on_run
        self.options = options

    def build(self, state):
        from knowledge.processor.query_process.config import get_config
        from knowledge.processor.query_process.main_graph import create_query_graph
        from knowledge.processor.query_process.retrieval.executor import Executor
        from knowledge.processor.query_process.retrieval.registry import Registry
        from knowledge.utils.task_utils import query_session
        registry = Registry(self.config or get_config())
        if self.evaluation:
            registry = registry.for_evaluation(state.get("eval_overrides", {}))
            run = Executor(registry, isolated=True, **self.options)
        else:
            task_id = state.get("task_id")
            run = Executor(registry, session=query_session(task_id), task_id=task_id, **self.options)
        run.check_scope(state)
        graph = create_query_graph(retrieval=run)
        if self.on_run:
            self.on_run(run)
        return graph

    def invoke(self, state):
        return self.build(state).invoke(state)

    def stream(self, state):
        yield from self.build(state).stream(state)

    def bind(self, patch):
        from knowledge.api import query_router
        from knowledge.processor.query_process import main_graph
        patch.setattr(query_router, "query_app", self)
        patch.setattr(main_graph, "query_app", self)


def install_stores(patch, lab):
    """沿用生产会话锁和 Mongo 读写方法，集合仅在当前进程存活。"""
    from knowledge.api import query_access
    from knowledge.test.query.conftest import SessionStore
    from knowledge.test.query.phase1_preview import _Messages
    from knowledge.tools import chat_memory_utils, mongo_history_utils

    class Controls(SessionStore):
        def find_one(self, where):
            lab.count("auth_reads")
            return super().find_one(where)

    class Messages(_Messages):
        def insert_one(self, doc):
            lab.count("write_" + doc["role"])
            return super().insert_one(doc)

        def find(self, where):
            lab.count("history_reads")
            return super().find(where)

        def update_many(self, where, change):
            lab.count("backfill")
            return super().update_many(where, change)

    def deny(*args, **kwargs):
        lab.count("forbidden_storage")
        raise AssertionError("forbidden_storage")

    controls, messages = Controls(), Messages()
    patch.setattr(query_access, "_controls", lambda: controls)
    patch.setattr(mongo_history_utils, "_get_collection", lambda: messages)
    patch.setattr(mongo_history_utils, "_get_client", deny)
    patch.setattr(chat_memory_utils, "clear_summary", lambda scope: lab.count("clear_summary"))
    patch.setattr(chat_memory_utils, "clear_fragments", lambda scope: lab.count("clear_fragments"))
    patch.setattr(chat_memory_utils, "upsert_memory_summary", deny)
    patch.setattr(chat_memory_utils, "save_memory_snippet", deny)
    return controls, messages
