"""图谱原片的授权、位次与数量。只替换图数据库及向量数据库等外部客户。"""
from types import SimpleNamespace

import pytest

from knowledge.processor.query_process.config import get_config
from knowledge.processor.query_process.retrieval.evidence import build_pool
from knowledge.test.query.phase2_fixtures import Lab
from knowledge.test.query.test_agent_tools import action, run


def _ref(key=41, **fields):
    return {"chunk_id": key, "item_name": "A1", "score": 2.0, **fields}


def _doc(key=41, **fields):
    return {"chunk_id": key, "content": "原片正文", **fields}


class ChunkLab(Lab):
    def __init__(self):
        super().__init__()
        self.refs, self.docs = [_ref()], [_doc()]
        self.graph_requests, self.loads = [], []

    def run(self, statement, **params):
        if "nodes" not in params:
            return super().run(statement, **params)
        self.graph_requests.append(params)
        return SimpleNamespace(data=lambda: self.refs)

    def query(self, **kwargs):
        self.loads.append(kwargs)
        return self.docs

    def perform(self):
        events = []
        self.runner = run(observer=events.append)
        result = self.runner.perform(*action(tool="kg"))
        assert len(events) == len(self.graph_requests) == 1
        assert self.graph_requests[0]["limit"] == get_config().kg_max_total_chunks
        assert {n["item_name"] for n in self.graph_requests[0]["nodes"]} == {"A1"}
        assert events[0]["status"] == result.attempt.status and self.runner.remaining == 11
        return result


@pytest.fixture
def chunks(isolated, monkeypatch):
    lab = ChunkLab()
    lab.install(monkeypatch)
    monkeypatch.setattr(get_config(), "kg_max_total_chunks", 50)
    return lab


def _rejected(result):
    assert (result.attempt.status, result.attempt.reason) == ("error", "invalid_response")
    assert not result.candidates and not result.extras


@pytest.mark.parametrize("row", [
    None, [], {}, {"chunk_id": 41, "score": 2.0}, {"chunk_id": 41, "item_name": "A1"},
    _ref(item_name="B2"), _ref(item_name=""), _ref(item_name=None), _ref(item_name=["A1"]),
    _ref(score=True), _ref(score="1.0"), _ref(score=None), _ref(score=float("nan")),
    _ref(score=float("inf")), _ref(score=float("-inf")), _ref(score=10 ** 350),
    _ref(True), _ref(41.0), _ref("４１"), _ref(2 ** 63), _ref(-(2 ** 63) - 1),
])
def test_kg_chunks_invalid_reference(chunks, row):
    """TEST-154 / SC-154 坏引用不得回填，不能靠向量库里恰好存在的同号 A1 正文过关。"""
    chunks.refs = [row]
    chunks.docs = [_doc(item_name="A1")]
    result = chunks.perform()
    assert not chunks.loads
    _rejected(result)
    assert result.attempt.warnings.get("invalid") == 1


def test_kg_chunks_reference_rank(chunks):
    """TEST-154 / SC-154 错属同号、无效引用及缺片均占原位次，按 INT64 回查且保持来源分数。"""
    low, high = -(2 ** 63), 2 ** 63 - 1
    chunks.refs = [_ref(41, item_name="B2"), _ref(low, score=9), _ref(7),
                   _ref("00041", score=7.5), _ref("8", score=True), _ref(str(high), score=6)]
    chunks.docs = [_doc(high), _doc("41", item_name="A1"), _doc(str(low))]
    result = chunks.perform()
    assert [x["filter"] for x in chunks.loads] == [f"chunk_id in [{low}, 7, 41, {high}]"]
    assert result.attempt.status == "ok"
    assert result.counts == {"valid": 3, "invalid": 2, "missing": 1}
    assert [(c.rank, c.chunk_id, c.score, c.item_name) for c in result.candidates] == [
        (2, str(low), 9., "A1"), (4, "41", 7.5, "A1"), (6, str(high), 6., "A1")]


def test_kg_chunks_empty(chunks):
    """TEST-154 / SC-154 合法空命中和损坏的引用有不同的结算状态。"""
    chunks.refs = []
    result = chunks.perform()
    assert not chunks.loads and not result.candidates
    assert result.attempt.status == "empty" and not result.attempt.warnings


@pytest.mark.parametrize("row", [
    None, "bad", [], _doc(41.0), _doc(True), _doc("４１"), _doc(2 ** 63), _doc(42),
    _doc(item_name="B2"), _doc(item_name=["A1"]), _doc(item_name=3), _doc(content=41),
    _doc(title=["title"]), _doc(snapshot=42), _doc(version=["v1"]),
])
def test_kg_chunks_invalid_backfill(chunks, row):
    """TEST-154 / SC-154 未请求 ID、错误设备与错型字段都不能替代实际获准的片段。"""
    chunks.docs = [row]
    result = chunks.perform()
    assert len(chunks.loads) == 1
    _rejected(result)
    assert result.attempt.warnings.get("invalid") == 1


@pytest.mark.parametrize("docs", [[], [{"chunk_id": 41}], [_doc(content="")], [_doc(content="  ")]])
def test_kg_chunks_missing_content(chunks, docs):
    """TEST-154 / SC-154 合法引用没有可读正文应记录缺片，不能伪装成无命中。"""
    chunks.docs = docs
    result = chunks.perform()
    _rejected(result)
    assert result.attempt.warnings.get("missing") == 1


@pytest.mark.parametrize("foreign", [_doc(99, item_name="A1", content="伪造片段"),
                                     _doc(41, item_name="B2", content="错属片段"), object()])
def test_kg_chunks_flat_projection(chunks, foreign):
    """TEST-154 / SC-154 只投影已核实的平面字段，额外 entity、位次、分数均无权覆盖。"""
    chunks.docs = [_doc(entity=foreign, _rank=88, distance=91, unknown=object())]
    result = chunks.perform()
    assert result.attempt.status == "ok"
    clip, = result.candidates
    assert (clip.chunk_id, clip.content, clip.item_name, clip.rank, clip.score) == (
        "41", "原片正文", "A1", 1, 2.0)
    assert "伪造片段" not in result.model_dump_json() and "错属片段" not in result.model_dump_json()


def test_kg_chunks_nested_wrong_owner(chunks):
    """TEST-154 / SC-154 错属行不能靠内嵌的合法商品绕过外层归属检查。"""
    chunks.docs = [_doc(item_name="B2", entity=_doc(item_name="A1", content="伪造片段"))]
    result = chunks.perform()
    _rejected(result)
    assert result.attempt.warnings.get("invalid") == 1


def test_kg_chunks_mixed_backfill(chunks):
    """TEST-154 / SC-154 检查每一条回填，保留正确同号正文，舍弃错属、未请求和坏行。"""
    chunks.refs = [_ref(41), _ref(42), _ref(43)]
    chunks.docs = [_doc(42, item_name="B2"), _doc(41), None, _doc(42, item_name="A1"),
                   _doc(44), _doc("bad"), _doc(43, content=[])]
    result = chunks.perform()
    assert result.attempt.status == "ok"
    assert [(c.rank, c.chunk_id, c.item_name) for c in result.candidates] == [
        (1, "41", "A1"), (2, "42", "A1")]
    assert result.counts["invalid"] >= 4 and result.counts["missing"] == 1
    assert result.counts["valid"] == 2


@pytest.mark.parametrize("separate", ["conflict", "version", "snapshot", "duplicate"])
def test_kg_chunks_versions(chunks, separate):
    """TEST-154 / SC-154 同号异文须进入冲突隔离，不同版本独立，原样重复不会构造冲突。"""
    first = _doc(item_name="A1", snapshot="s", version="v1")
    second = {**first, "content": "同号第二条"}
    if separate == "duplicate":
        second = dict(first)
    elif separate != "conflict":
        second[separate] = "other"
    chunks.docs = [first, second]
    result = chunks.perform()
    assert result.attempt.status == "ok"
    assert len(result.candidates) == (1 if separate == "duplicate" else 2)
    assert {c.rank for c in result.candidates} == {1}
    pool = build_pool(chunks.runner.request, [result])
    if separate == "conflict":
        assert len(pool.conflicts) == 1 and not pool.evidence
    else:
        assert not pool.conflicts and len(pool.evidence) == len(result.candidates)


@pytest.mark.parametrize("stage", ["refs", "docs", "expanded"])
@pytest.mark.parametrize("limit", [4, 50])
def test_kg_chunks_overflow(chunks, monkeypatch, stage, limit):
    """TEST-154 / SC-154 先查原始返回量，展开乘积也受同一上限约束，不能截取任一侧。"""
    monkeypatch.setattr(get_config(), "kg_max_total_chunks", limit)
    if stage == "refs":
        chunks.refs = [_ref()] * (limit + 1)
    elif stage == "docs":
        chunks.docs = [_doc()] * limit + [_doc(content="末片有反证")]
    else:
        chunks.refs = [_ref()] * limit
        chunks.docs = [_doc(content=f"变体{i}") for i in range(limit)]
    result = chunks.perform()
    assert len(chunks.loads) == int(stage != "refs")
    _rejected(result)


@pytest.mark.parametrize("stage", ["refs", "docs", "expanded"])
def test_kg_chunks_at_limit(chunks, monkeypatch, stage):
    """TEST-154 / SC-154 达到宿主设置的上限仍完整保留，各引用原位次不因去重查号丢失。"""
    monkeypatch.setattr(get_config(), "kg_max_total_chunks", 4)
    n_refs = {"refs": 4, "docs": 1, "expanded": 2}[stage]
    chunks.refs = [_ref(score=4 - i) for i in range(n_refs)]
    chunks.docs = [_doc(content=f"变体{i}") for i in range(4 // n_refs)]
    result = chunks.perform()
    assert result.attempt.status == "ok" and len(result.candidates) == 4
    assert [x["filter"] for x in chunks.loads] == ["chunk_id in [41]"]
    assert {(c.rank, c.score, c.content) for c in result.candidates} == {
        (i + 1, 4 - i, row["content"]) for i in range(n_refs) for row in chunks.docs}


@pytest.mark.parametrize("stage", ["refs", "docs"])
@pytest.mark.parametrize("rows", [{}, {"invalid": "not a list"}, "bad"])
def test_kg_chunks_container(chunks, stage, rows):
    """TEST-154 / SC-154 损坏的整批响应不能当作合法空命中或按字典键逐条处理。"""
    setattr(chunks, stage, rows)
    result = chunks.perform()
    _rejected(result)
    assert len(chunks.loads) == int(stage == "docs")


@pytest.mark.parametrize("limit, count", [(1, 2), (2, 2), (4, 5), (50, 2), (50, 51), (16383, 2)])
def test_kg_chunks_window_conflict(chunks, monkeypatch, limit, count):
    """TEST-155 / SC-155 服务端遵守返回数限制时也能看见第二个异文或溢出标记。"""
    monkeypatch.setattr(get_config(), "kg_max_total_chunks", limit)

    def limited(**kwargs):
        chunks.loads.append(kwargs)
        return [_doc(content=f"原片{i}") for i in range(count)][:kwargs["limit"]]

    monkeypatch.setattr(chunks, "query", limited)
    result = chunks.perform()
    assert [kw["limit"] for kw in chunks.loads] == [limit + 1]
    if count > limit:
        _rejected(result)
    else:
        assert result.attempt.status == "ok" and len(result.candidates) == count
        pool = build_pool(chunks.runner.request, [result])
        assert not pool.evidence and len(pool.conflicts) == 1


@pytest.mark.parametrize("bad", [None, False, 5])
def test_kg_chunks_window_malformed(chunks, bad):
    """TEST-155 / SC-155 无法统计行数的数据库返回也应明确结算为响应损坏。"""
    chunks.docs = bad
    _rejected(chunks.perform())


def test_kg_chunks_window_cap(chunks, monkeypatch):
    """TEST-155 / SC-155 未预留溢出行的候选窗口不得发起图谱检索。"""
    monkeypatch.setattr(get_config(), "kg_max_total_chunks", 16384)
    result = run().perform(*action(tool="kg"))
    _rejected(result)
    assert not chunks.loads and not chunks.graph_requests and not chunks.calls


def test_kg_chunks_window_legacy(chunks):
    """TEST-155 / SC-155 旧适配器按去重后的 ID 数请求，候选设置不污染旧图。"""
    from knowledge.test.query.test_retrieval_adapters import branch
    chunks.refs = [_ref(), _ref(), _ref(42)]
    chunks.docs = [_doc(), _doc(42)]
    assert branch("kg").attempt.status == "ok"
    assert [kw["limit"] for kw in chunks.loads] == [2]
