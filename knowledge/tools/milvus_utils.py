"""Milvus 客户端工具"""

import logging
import time
from contextvars import ContextVar
from typing import Optional, List, Any, Dict
from pymilvus import MilvusClient, AnnSearchRequest, WeightedRanker
from knowledge.processor.import_process.config import get_config

logger = logging.getLogger("import.milvus")

_client: Optional[MilvusClient] = None


query_clock = ContextVar("query_clock", default=time.monotonic)
query_deadline = ContextVar("query_deadline", default=None)


def _timeout():
    deadline = query_deadline.get()
    if deadline is None:
        return {}
    remaining = deadline - query_clock.get()()
    if remaining <= 0:
        raise TimeoutError
    return {"timeout": remaining}


def get_milvus_client(url: Optional[str] = None) -> Optional[MilvusClient]:
    """
    获取 Milvus 客户端单例。

    Args:
        url: Milvus 服务地址，默认使用 config.milvus_url

    Returns:
        MilvusClient 实例，连接失败返回 None。
    """
    global _client
    if _client is not None:
        return _client

    config = get_config()
    url = url or config.milvus_url

    try:
        logger.info("连接 Milvus")
        _client = MilvusClient(uri=url, **_timeout())
        return _client
    except Exception:
        logger.error("连接 Milvus 失败")
        return None


def build_hybrid_search_requests(
    dense_vector: List[float],
    sparse_vector: Any,
    *,
    dense_search_params: Optional[Dict] = None,
    sparse_search_params: Optional[Dict] = None,
    filter_expr: Optional[str] = None,
    top_k: int = 5,
) -> List[AnnSearchRequest]:
    """构建混合检索请求（稠密 + 稀疏）。

    Args:
        dense_vector: 稠密嵌入向量（list[float]）。
        sparse_vector: 稀疏嵌入向量（{token_id: weight} 字典格式）。
        dense_search_params: 稠密路检索参数，默认 {"metric_type": "IP"}。
        sparse_search_params: 稀疏路检索参数，默认 {"metric_type": "IP"}。
        filter_expr: Milvus 标量过滤表达式，如 'item_name in ["xxx"]'。None 则不过滤。
        top_k: 每路召回数量。

    Returns:
        [dense_req, sparse_req] 混合检索请求列表。
    """
    if dense_search_params is None:
        dense_search_params = {"metric_type": "IP"}
    if sparse_search_params is None:
        sparse_search_params = {"metric_type": "IP"}

    dense_req = AnnSearchRequest(
        data=[dense_vector],
        anns_field="dense_vector",
        param=dense_search_params,
        expr=filter_expr,
        limit=top_k,
    )
    sparse_req = AnnSearchRequest(
        data=[sparse_vector],
        anns_field="sparse_vector",
        param=sparse_search_params,
        expr=filter_expr,
        limit=top_k,
    )
    return [dense_req, sparse_req]


def _available_fields(client, collection_name, requested, manual_fields=None):
    """沿用一次字段探测。只给 Agent 取回已声明的手册范围，供本次适配器逐行核对。"""
    if "title" not in requested or not hasattr(client, "describe_collection"):
        return requested
    schema = client.describe_collection(collection_name=collection_name, **_timeout())
    columns = schema.get("fields", [])
    if manual_fields is not None:
        # 描述失败时无法证明集合没有版本列，禁止退回旧投影。
        if "fields" not in schema or not isinstance(columns, (list, tuple)):
            raise ValueError("invalid_manual_schema")
        if any(not isinstance(col, dict) or type(col.get("name")) is not str
               or not col["name"] or col["name"].strip() != col["name"] for col in columns):
            raise ValueError("invalid_manual_schema")
    names = {field["name"] for field in columns}
    if manual_fields is not None and len(names) != len(columns):
        raise ValueError("invalid_manual_schema")
    fields = [x for x in requested if x != "title" or x in names]
    if manual_fields is not None:
        for name in ("snapshot", "version"):
            if name in names:
                manual_fields.add(name)
                if name not in fields:
                    fields.append(name)
    return fields


def execute_hybrid_search(
    client: MilvusClient,
    collection_name: str,
    search_requests: List[AnnSearchRequest],
    ranker_weights: tuple = (0.5, 0.5),
    top_k: int = 5,
    normalize_score: bool = True,
    output_fields: List[str] = None,
    *, before_request=None, manual_fields: set[str] | None = None,
) -> List[Any]:
    """执行混合检索。

    Args:
        client: Milvus 客户端。
        collection_name: 集合名称。
        search_requests: AnnSearchRequest 列表。
        ranker_weights: 权重元组，如 (0.5, 0.5)。
        top_k: 最终返回数量。
        normalize_score: 是否归一化分数。
        output_fields: 要返回的标量字段。

    Returns:
        搜索结果列表，每个元素是一组 hits。
    """
    ranker = WeightedRanker(*ranker_weights)
    # 可选字段探测也是一次远端请求。探测后重新取剩余时限，再派发正式查询。
    fields = _available_fields(client, collection_name, output_fields or [], manual_fields)
    if before_request is not None:
        before_request()
    results = client.hybrid_search(
        collection_name=collection_name,
        reqs=search_requests,
        ranker=ranker,
        limit=top_k,
        **_timeout(),
        output_fields=fields,
    )
    # 受控向量和 HyDE 每次只发一个查询。先检查整批，避免首组或行级过滤掩盖越界。
    if manual_fields is not None:
        if not isinstance(results, list) or len(results) > 1:
            raise ValueError("invalid_response")
        if results and (not isinstance(results[0], list) or len(results[0]) > top_k):
            raise ValueError("invalid_response")
    return results


def fetch_chunks_by_ids(
    client: MilvusClient,
    collection_name: str,
    chunk_ids: List[int],
    output_fields: List[str] = None,
    *, before_request=None, row_limit=None, manual_fields: set[str] | None = None,
) -> List[Dict]:
    """根据切片 ID 批量查询切片内容。

    Args:
        client: Milvus 客户端。
        collection_name: 集合名称。
        chunk_ids: 切片 ID 整数列表。
        row_limit: 候选取片窗口，含一行溢出探测。旧调用按 ID 数量回填。
        output_fields: 要返回的字段列表。

    Returns:
        切片数据列表，每条包含请求的字段。
    """
    if not chunk_ids:
        return []
    if output_fields is None:
        output_fields = ["chunk_id", "content", "item_name"]

    filter_expr = f"chunk_id in {chunk_ids}"
    fields = _available_fields(client, collection_name, output_fields, manual_fields)
    if before_request is not None:
        before_request()
    results = client.query(
        collection_name=collection_name,
        filter=filter_expr,
        output_fields=fields,
        limit=len(chunk_ids) if row_limit is None else row_limit,
        **_timeout(),
    )
    if row_limit is not None and not isinstance(results, list):
        raise ValueError("invalid_response")
    logger.info("按 ID 查询命中=%d", len(results))
    return results
