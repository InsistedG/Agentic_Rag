"""仅把声明的参数交给原节点，客户端由受信任的隔离入口提供。"""
from copy import copy

from ..base import _BRANCHES
from .contracts import Candidate, ToolResult, decimal_id

_OUTPUT = dict(_BRANCHES.values())


def _document(row, rank, manual_fields=None):
    doc = row.get("entity", row)
    chunk_id = decimal_id(doc["chunk_id"])
    # PyMilvus 的 Hit.get 在外层缺键时会回查 entity。只核对显式同名的主键。
    if doc is not row and "chunk_id" in row and decimal_id(row["chunk_id"]) != chunk_id:
        raise ValueError("chunk_id_mismatch")
    if manual_fields is not None:
        # 已声明的列必须实际返回，不能把缺列、空快照或错误类型降为默认范围。
        if (not manual_fields.issubset(doc)
                or any(type(doc.get(key, "")) is not str for key in ("snapshot", "version"))
                or ("snapshot" in manual_fields and not doc["snapshot"].strip())):
            raise ValueError("invalid_manual_scope")
    return Candidate(
        rank=rank, score=row.get("distance"), chunk_id=chunk_id,
        integer_id=type(doc["chunk_id"]) is int,
        content=doc["content"], item_name=doc.get("item_name") or "",
        title=doc.get("title") or "", snapshot=doc.get("snapshot") or "",
        version=doc.get("version") or "",
    )


def adapt(executor, node, request, state, *, guarded=False):
    channel, output = _BRANCHES[node.name]
    instance = copy(node)
    instance.config = executor.registry.config
    instance.diagnostics = {}
    instance.guarded_tool = guarded  # 影子图也使用受控工具，即使未绑定共享模型预算。
    instance.manual_fields = set() if guarded else None  # 每次执行独占，实体对齐不参与取片。

    def work(call, check_client=None):
        if check_client is not None:
            instance.check_client = check_client
        raw = instance.process(call.node_state())
        if channel == "kg" and raw.get("kg_triples"):
            instance.diagnostics["unbound_relations"] = len(raw["kg_triples"])
        docs = raw.get(output, []) if channel == "kg" else raw[output]
        if not isinstance(docs, list):
            raise ValueError("invalid_response")
        if channel == "web":
            rows = [Candidate(rank=row["_rank"], url=row["url"], title=row["title"],
                              content=row["snippet"]).model_dump() for row in docs]
        else:
            rows = []
            for rank, row in enumerate(docs, 1):
                try:
                    if not isinstance(row, dict):
                        raise ValueError
                    position = row["_rank"] if channel == "kg" else rank
                    candidate = _document(row, position, instance.manual_fields)
                    if (not candidate.content.strip() or
                            (candidate.item_name and candidate.item_name not in call.item_names)):
                        raise ValueError
                except (TypeError, KeyError, ValueError, AttributeError):
                    instance.diagnostics["invalid"] = instance.diagnostics.get("invalid", 0) + 1
                    continue
                rows.append(candidate.model_dump())
            instance.diagnostics["valid"] = len(rows)
        if not rows and any(instance.diagnostics.get(k) for k in ("invalid", "missing")):
            raise ValueError("invalid_response")
        return {"candidates": rows, "extras": {k: v for k, v in raw.items() if k != output}}

    attempt, data = executor.execute(channel, request, state, work, diagnostics=instance.diagnostics,
                                     guarded=guarded)
    return ToolResult(attempt=attempt, candidates=tuple(Candidate(**row) for row in data.get("candidates", [])),
                      counts=instance.diagnostics.copy(), extras=data.get("extras", {}))


def project(result, *, candidates=None):
    channel = result.attempt.channel
    rows = []
    for item in result.candidates if candidates is None else candidates:
        doc = item.model_dump(exclude={"rank", "score", "url", "integer_id"}, exclude_defaults=True)
        if channel == "web":
            rows.append({"snippet": item.content, "title": item.title, "url": item.url})
        elif channel == "kg":
            rows.append(doc)
        else:
            if item.integer_id:
                doc["chunk_id"] = int(item.chunk_id)
            rows.append({"entity": doc, "distance": item.score})
    return {**result.extras, _OUTPUT[channel]: rows}
