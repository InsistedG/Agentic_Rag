"""一次性 Lite 探针的合成手册库。"""
from collections.abc import Sequence
from contextlib import closing, contextmanager
from tempfile import TemporaryDirectory

_TIMEOUT = 10


@contextmanager
def open_lite():
    """只在显式实验中加载可选的 Lite。先关闭客户端和回环监听，再释放目录锁。"""
    # 3.2.2 的 start_server_in_thread 在返回前失败时不会释放目录锁，需分步接管。
    from milvus_lite.adapter.grpc.server import MilvusLite, _build_server
    from pymilvus import MilvusClient

    with TemporaryDirectory(prefix="bge-lite-") as temp:
        with closing(MilvusLite(temp)) as db:
            server = _build_server(db, max_workers=10)
            try:
                port = server.add_insecure_port("127.0.0.1:0")
                if type(port) is not int or not 1 <= port <= 65535:
                    raise ValueError("invalid_lite_port")
                server.start()
                with closing(MilvusClient(uri=f"http://127.0.0.1:{port}", timeout=_TIMEOUT)) as client:
                    yield client
            finally:
                if not server.stop(grace=2).wait(timeout=_TIMEOUT):
                    raise TimeoutError("lite_shutdown_timeout")


def load_corpus(client, documents, *, distractors=False, markdown=False):
    """调用方已核对预编码清单。写入顺序固定，读回按原片号核对，不依赖数据库顺序。"""
    from pymilvus import DataType
    from .bge_cases import corpus

    if type(distractors) is not bool or type(markdown) is not bool or distractors and markdown:
        raise ValueError("invalid_corpus_flag")
    if distractors or markdown:
        if markdown:
            from .bge_markdown import corpus as experiment
        else:
            from .bge_distractors import expanded as experiment
        frozen = experiment()
        if (len(documents) != len(frozen) or any(
                any(row.get(k) != v for k, v in source.items())
                for row, source in zip(documents, frozen, strict=True))):
            raise ValueError("invalid_markdown_corpus" if markdown else "invalid_distractor_corpus")
    else:
        frozen = corpus()
    schema = client.create_schema(auto_id=False, enable_dynamic_field=False)
    schema.add_field("chunk_id", DataType.INT64, is_primary=True)
    for field in ("item_name", "title", "content"):
        schema.add_field(field, DataType.VARCHAR, max_length=65535)
    schema.add_field("dense_vector", DataType.FLOAT_VECTOR, dim=1024)
    schema.add_field("sparse_vector", DataType.SPARSE_FLOAT_VECTOR)
    indexes = client.prepare_index_params()
    indexes.add_index("dense_vector", index_type="FLAT", metric_type="IP")
    indexes.add_index("sparse_vector", index_type="SPARSE_INVERTED_INDEX", metric_type="IP")
    options = dict(collection_name="bge_replay", timeout=_TIMEOUT)
    client.create_collection(schema=schema, index_params=indexes, **options)

    expected = {int(doc["chunk_id"]): dict(doc, chunk_id=int(doc["chunk_id"])) for doc in frozen}
    rows = [dict(doc, chunk_id=int(doc["chunk_id"])) for doc in documents]
    result = client.insert(data=rows, **options)
    ids = result.get("ids") if isinstance(result, dict) else None
    if (not isinstance(ids, Sequence) or type(result.get("insert_count")) is not int
            or result["insert_count"] != len(expected) or any(type(k) is not int for k in ids)
            or list(ids) != list(expected)):
        raise ValueError("invalid_lite_receipt")

    # 多读一行以发现溢出。每个主键只消费一次，拒绝任何跨型号串片和重复行。
    found = client.query(output_fields=list(frozen[0]), limit=len(expected) + 1, **options)
    if not isinstance(found, list) or len(found) != len(expected):
        raise ValueError("invalid_lite_count")
    for row in found:
        if (not isinstance(row, dict) or type(row.get("chunk_id")) is not int
                or row != expected.pop(row["chunk_id"], None)):
            raise ValueError("invalid_lite_source")
