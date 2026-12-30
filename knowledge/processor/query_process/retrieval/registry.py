"""四路只读工具的受控目录。"""
import math
from dataclasses import replace

from ..config import QueryConfig
from .contracts import ToolCall, ToolSpec, Channel


TOOLS = tuple(
    ToolSpec(name=name, input_type="ToolCall", output_type="ToolResult", read_only=True,
             permission=permission, destination=destination, cost_kind=cost)
    for name, permission, destination, cost in (
        ("embedding", "catalog", "local-vector", "compute"),
        ("hyde", "catalog", "model-vector", "model"),
        ("kg", "catalog", "model-graph", "model"),
        ("web", "public", "mcp-search", "remote"),
    )
)


_WEIGHTS = ("rrf_embedding_weight", "rrf_hyde_weight", "rrf_kg_weight", "rrf_web_weight")
_GAPS = ("rerank_gap_ratio", "rerank_gap_abs")
_COUNTS = ("rrf_k", "rrf_max_results", "rerank_max_top_k", "rerank_min_top_k", "max_context_chars")
_TRIAL = frozenset((*_WEIGHTS, *_GAPS, *_COUNTS, "use_search_limits",
                    "embedding_search_limit", "hyde_search_limit"))


def _validate(config: QueryConfig):
    if (not isinstance(config.web_public_queries, (list, tuple))
            or any(not isinstance(q, str) for q in config.web_public_queries)):
        raise ValueError("invalid_policy")
    threshold = config.kg_entity_align_min_score
    if threshold is not None and (type(threshold) not in (int, float) or not math.isfinite(threshold)):
        raise ValueError("invalid_parameter")
    if type(config.use_search_limits) is not bool:
        raise ValueError("invalid_limit_mode")
    for name in ("embedding", "hyde"):
        config.search_limit(name)
    for name in (*_COUNTS, "kg_max_seed_candidates", "kg_max_total_seeds", "kg_max_triples_per_seed",
                 "kg_max_total_triples", "kg_max_total_chunks"):
        if type(getattr(config, name)) is not int or getattr(config, name) < 1:
            raise ValueError("invalid_count")
    for name in (*_WEIGHTS, *_GAPS, "retrieval_timeout_s", "embedding_timeout_s",
                 "hyde_timeout_s", "kg_timeout_s", "web_timeout_s"):
        value = getattr(config, name)
        if (type(value) not in (int, float) or not math.isfinite(value) or value < 0
                or (name.endswith("_timeout_s") and value == 0)):
            raise ValueError("invalid_parameter")


class Registry:
    def __init__(self, config: QueryConfig, tools=TOOLS):
        if tuple(tools) != TOOLS:
            raise ValueError("invalid_registry")
        _validate(config)
        self.config = replace(config, web_public_queries=tuple(config.web_public_queries))

    def for_evaluation(self, overrides: dict) -> "Registry":
        if not isinstance(overrides, dict) or overrides.keys() - _TRIAL:
            raise ValueError("invalid_override")
        return Registry(replace(self.config, **overrides))

    def call(self, channel: Channel, state: dict) -> ToolCall:
        if channel != "web" and not isinstance(state.get("item_names"), (list, tuple)):
            raise ValueError("invalid_items")
        return ToolCall(
            channel=channel, original_query=state["original_query"].strip(),
            rewritten_query=state["rewritten_query"].strip(),
            item_names=tuple(state["item_names"]) if channel != "web" else (),
            limit=self.config.search_limit(channel) if channel in ("embedding", "hyde") else None,
        )

    def allowed(self, call: ToolCall) -> bool:
        return call.channel != "web" or (
            bool(call.original_query) and call.original_query == call.rewritten_query
            and call.original_query in self.config.web_public_queries
        )
