"""查询流程配置管理模块

集中管理所有配置项，支持环境变量覆盖。所有属性均采用懒加载模式。
"""

from dataclasses import dataclass, field
from typing import Optional
import os

from dotenv import load_dotenv
from pathlib import Path
load_dotenv(Path(__file__).parent.parent.parent / ".env", override=True)


@dataclass
class QueryConfig:
    """查询流程配置。"""

    # ==================== 文本处理配置 ====================
    max_context_chars: int = field(
        default_factory=lambda: int(os.getenv("MAX_CONTEXT_CHARS", "12000"))
    )

    # ==================== Rerank 配置 ====================
    rerank_max_top_k: int = field(
        default_factory=lambda: int(os.getenv("RERANK_MAX_TOP_K", "10"))
    )
    rerank_min_top_k: int = field(
        default_factory=lambda: int(os.getenv("RERANK_MIN_TOP_K", "3"))
    )
    rerank_gap_ratio: float = field(
        default_factory=lambda: float(os.getenv("RERANK_GAP_RATIO", "0.25"))
    )
    rerank_gap_abs: float = field(
        default_factory=lambda: float(os.getenv("RERANK_GAP_ABS", "0.5"))
    )

    # ==================== RRF 配置 ====================
    rrf_k: int = field(
        default_factory=lambda: int(os.getenv("RRF_K", "60"))
    )
    rrf_kg_weight: float = field(
        default_factory=lambda: float(os.getenv("RRF_KG_WEIGHT", "0.7"))
    )
    rrf_web_weight: Optional[float] = None
    rrf_embedding_weight: float = field(default_factory=lambda: float(os.getenv("RRF_EMBEDDING_WEIGHT", "1")))
    rrf_hyde_weight: float = field(default_factory=lambda: float(os.getenv("RRF_HYDE_WEIGHT", "1")))

    def __post_init__(self):
        if self.rrf_web_weight is None:
            self.rrf_web_weight = float(os.getenv("RRF_WEB_WEIGHT", str(self.rrf_kg_weight)))

    rrf_max_results: int = field(
        default_factory=lambda: int(os.getenv("RRF_MAX_RESULTS", "10"))
    )

    # ==================== 检索配置 ====================
    embedding_search_limit: int = field(
        default_factory=lambda: int(os.getenv("EMBEDDING_SEARCH_LIMIT", "10"))
    )
    hyde_search_limit: int = field(
        default_factory=lambda: int(os.getenv("HYDE_SEARCH_LIMIT", "5"))
    )

    # ==================== 长期记忆配置 ====================
    long_term_memory_enabled: bool = field(
        default_factory=lambda: os.getenv("LONG_TERM_MEMORY_ENABLED", "true").lower() == "true"
    )
    memory_summary_every_n_messages: int = field(
        default_factory=lambda: int(os.getenv("MEMORY_SUMMARY_EVERY_N_MESSAGES", "6"))
    )
    memory_recent_limit: int = field(
        default_factory=lambda: int(os.getenv("MEMORY_RECENT_LIMIT", "10"))
    )
    memory_recall_top_k: int = field(
        default_factory=lambda: int(os.getenv("MEMORY_RECALL_TOP_K", "3"))
    )
    memory_summary_max_chars: int = field(
        default_factory=lambda: int(os.getenv("MEMORY_SUMMARY_MAX_CHARS", "1500"))
    )
    memory_snippet_max_chars: int = field(
        default_factory=lambda: int(os.getenv("MEMORY_SNIPPET_MAX_CHARS", "1200"))
    )
    memory_collection: str = field(
        default_factory=lambda: os.getenv("CHAT_MEMORY_COLLECTION", "chat_memory_collection")
    )

    # ==================== 商品确认节点配置 ====================
    item_name_high_confidence: float = field(
        default_factory=lambda: float(os.getenv("ITEM_NAME_HIGH_CONFIDENCE", "0.7")) # 直接给的（压测给到）--->RAG评估（了解）
    )
    item_name_mid_confidence: float = field(
        default_factory=lambda: float(os.getenv("ITEM_NAME_MID_CONFIDENCE", "0.6"))  # 直接给的（压测给到）--->RAG评估（了解）
    )
    item_name_max_options: int = field(
        default_factory=lambda: int(os.getenv("ITEM_NAME_MAX_OPTIONS", "5"))
    )
    item_name_dense_weight: float = field(
        default_factory=lambda: float(os.getenv("ITEM_NAME_DENSE_WEIGHT", "0.5"))
    )
    item_name_sparse_weight: float = field(
        default_factory=lambda: float(os.getenv("ITEM_NAME_SPARSE_WEIGHT", "0.5"))
    )

    # ==================== 知识图谱配置 ====================
    kg_entity_align_min_score: Optional[float] = field(
        default_factory=lambda: (
            float(os.getenv("KG_ENTITY_ALIGN_MIN_SCORE"))
            if os.getenv("KG_ENTITY_ALIGN_MIN_SCORE")
            else None
        )
    )
    kg_max_seed_candidates: int = field(
        default_factory=lambda: int(os.getenv("KG_MAX_SEED_CANDIDATES", "3"))
    )
    kg_max_total_seeds: int = field(
        default_factory=lambda: int(os.getenv("KG_MAX_TOTAL_SEEDS", "30"))
    )
    kg_max_triples_per_seed: int = field(
        default_factory=lambda: int(os.getenv("KG_MAX_TRIPLES_PER_SEED", "50"))
    )
    kg_max_total_triples: int = field(
        default_factory=lambda: int(os.getenv("KG_MAX_TOTAL_TRIPLES", "50"))
    )
    kg_max_total_chunks: int = field(
        default_factory=lambda: int(os.getenv("KG_MAX_TOTAL_CHUNKS", "50"))
    )

    # ==================== LLM 配置 ====================
    openai_api_base: str = field(
        default_factory=lambda: os.getenv("OPENAI_API_BASE", "")
    )
    openai_api_key: str = field(
        default_factory=lambda: os.getenv("OPENAI_API_KEY", "")
    )
    default_model: str = field(
        default_factory=lambda: os.getenv("MODEL", "")
    )
    item_model: str = field(
        default_factory=lambda: os.getenv("ITEM_MODEL", "")
    )

    # ==================== Milvus 配置 ====================
    milvus_url: str = field(
        default_factory=lambda: os.getenv("MILVUS_URL", "")
    )
    chunks_collection: str = field(
        default_factory=lambda: os.getenv("CHUNKS_COLLECTION", "")
    )
    item_name_collection: str = field(
        default_factory=lambda: os.getenv("ITEM_NAME_COLLECTION", "")
    )
    entity_name_collection: str = field(
        default_factory=lambda: os.getenv("ENTITY_NAME_COLLECTION", "")
    )

    # ==================== Neo4j 配置 ====================
    neo4j_uri: str = field(
        default_factory=lambda: os.getenv("NEO4J_URI", "")
    )
    neo4j_username: str = field(
        default_factory=lambda: os.getenv("NEO4J_USERNAME", "")
    )
    neo4j_password: str = field(
        default_factory=lambda: os.getenv("NEO4J_PASSWORD", "")
    )
    neo4j_database: str = field(
        default_factory=lambda: os.getenv("NEO4J_DATABASE", "neo4j")
    )

    # ==================== MongoDB 配置 ====================
    mongo_url: str = field(
        default_factory=lambda: os.getenv("MONGO_URL", "")
    )
    mongo_db_name: str = field(
        default_factory=lambda: os.getenv("MONGO_DB_NAME", "kb001")
    )

    # ==================== MCP 配置 ====================
    mcp_dashscope_base_url: str = field(
        default_factory=lambda: os.getenv("MCP_DASHSCOPE_BASE_URL", "")
    )

    # 只有上线前审核过的精确公开文本可发往 Web。空列表关闭外发。
    web_public_queries: tuple = field(default_factory=lambda: tuple(
        s.strip() for s in os.getenv("WEB_PUBLIC_QUERIES", "").splitlines() if s.strip()))
    web_timeout_s: float = field(default_factory=lambda: float(os.getenv("WEB_TIMEOUT_S", "8")))
    kg_timeout_s: float = field(default_factory=lambda: float(os.getenv("KG_TIMEOUT_S", "15")))
    embedding_timeout_s: float = field(default_factory=lambda: float(os.getenv("EMBEDDING_TIMEOUT_S", "15")))
    hyde_timeout_s: float = field(default_factory=lambda: float(os.getenv("HYDE_TIMEOUT_S", "20")))
    retrieval_timeout_s: float = field(default_factory=lambda: float(os.getenv("RETRIEVAL_TIMEOUT_S", "25")))

    # 旧环境即使配过更大的 K，也须显式开启后才影响召回。
    use_search_limits: bool = field(default_factory=lambda: os.getenv("USE_SEARCH_LIMITS") == "1")

    def search_limit(self, source: str) -> int:
        limit = getattr(self, source + "_search_limit") if self.use_search_limits else 10
        if type(limit) is not int or not 1 <= limit <= 16384:
            raise ValueError("检索上限超出范围")
        return limit

    @classmethod
    def from_env(cls) -> "QueryConfig":
        """从环境变量加载配置。

        Returns:
            配置实例。
        """
        return cls()


_config: Optional[QueryConfig] = None


def get_config() -> QueryConfig:
    """获取配置单例。

    Returns:
        全局配置实例。
    """
    global _config
    if _config is None:
        _config = QueryConfig.from_env()
    return _config
