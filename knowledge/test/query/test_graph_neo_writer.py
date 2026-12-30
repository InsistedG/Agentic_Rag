"""TEST-303 / SC-303 仅使用合成图数据与内存事务，禁止连接图数据库。"""
from types import SimpleNamespace

import pytest

from knowledge.processor.import_process.exceptions import Neo4jError
from knowledge.processor.import_process.nodes.writers.neo4j_graph_writer import Neo4jGraphWriter


pytestmark = pytest.mark.usefixtures("isolated")

_ITEM = " 示例 '号`A "
_PRIVATE = "合成内部信息"


def _parts():
    return [
        ("9100000000000001", [{"name": "设备甲", "label": "Device", "description": "合成说明"},
                              {"name": "接口乙", "label": "Part"}],
         [{"head": "设备甲", "tail": "接口乙", "type": "HAS_PART"}]),
        ("-2", [{"name": "接口乙", "label": "Part", "description": "补充说明"}], []),
    ]


class _Driver:
    """模拟语句延迟失败及托管事务重试，未提交的尝试均保留痕迹。"""

    def __init__(self, fail=None, retry=None):
        self.fail = fail
        self.retry = retry
        self.sessions = []
        self.closed = self.executions = 0
        self.reads = []
        self.attempts = []
        self.consumed = []
        self.committed = []

    def _trip(self, stage):
        if stage == self.fail:
            raise RuntimeError(_PRIVATE)

    def session(self, **options):
        self.sessions.append(options)
        self._trip("session")
        return self

    def __enter__(self):
        self._trip("enter")
        return self

    def __exit__(self, *exc):
        self.closed += 1
        self._trip("close")

    def run(self, query):
        self.reads.append(query)
        self._trip("probe")
        return SimpleNamespace(consume=lambda: self._consume("probe_result"))

    def _consume(self, index):
        self._trip(index)
        self.consumed.append(index)

    def execute_write(self, action, *args, **kwargs):
        self.executions += 1
        self._trip("begin")
        for index in range(2 if self.retry else 1):
            pending = []
            self.attempts.append(pending)

            def run(query, **params):
                step = len(pending)
                self._trip(("run", step))
                pending.append((query, params))
                return SimpleNamespace(consume=lambda: self._consume(("result", step)))

            result = action(SimpleNamespace(run=run), *args, **kwargs)
            if self.retry and index == 0:
                self.retry()
                continue
            self._trip("commit")
            self.committed.append(pending)
            return result


def test_legacy_insert_and_clear():
    writer, driver = Neo4jGraphWriter(), _Driver()
    _, entities, relations = _parts()[0]
    relations[0].pop("type")
    assert writer.insert(driver, entities, relations, "legacy-1", _ITEM) is None
    assert writer.clear(driver, _ITEM) is None
    first, second = driver.committed
    assert len(first) == 6 and first[0][1]["chunk_id"] == "legacy-1"
    assert "[:RELATED_TO]" in first[-1][0]
    assert second == [(writer.CYPHER_CLEAR_ITEM, {"item_name": _ITEM})]
    assert driver.sessions == [{}, {}] and driver.closed == driver.executions == 2
    with pytest.raises(ValueError):
        writer.insert(driver, [], [], "legacy-2", _ITEM)


@pytest.mark.parametrize("database", ["", "lab"])
def test_graph_probe_uses_target_database(database):
    writer, driver = Neo4jGraphWriter(database), _Driver()
    assert writer.ensure_ready(driver) is None
    assert driver.sessions == ([{"database": database}] if database else [{}])
    assert driver.reads == ["RETURN 1"] and driver.consumed == ["probe_result"]
    assert driver.closed == 1 and driver.executions == 0 and not driver.committed


def test_entire_item_replaced_in_order():
    writer, driver = Neo4jGraphWriter("lab"), _Driver()
    parts = _parts()
    assert writer.replace_item(driver, _ITEM, parts) is None
    assert parts == _parts()
    assert driver.sessions == [{"database": "lab"}] and not driver.reads
    assert driver.executions == driver.closed == 1
    operations, = driver.committed
    assert len(operations) == 10
    assert driver.consumed == [("result", i) for i in range(10)]
    assert operations[0] == (writer.CYPHER_CLEAR_ITEM, {"item_name": _ITEM})
    assert all(_ITEM not in q and p["item_name"] == _ITEM for q, p in operations)
    assert all("设备甲" not in q and "接口乙" not in q and "合成说明" not in q for q, _ in operations)
    assert [p.get("chunk_id") for _, p in operations[1:]] == ["9100000000000001"] * 5 + [None] + ["-2"] * 3
    assert operations[1][0] == operations[7][0] == writer.CYPHER_MERGE_CHUNK
    assert operations[2] == (writer.CYPHER_MERGE_ENTITY_TEMPLATE.format(label="Device"),
                             dict(item_name=_ITEM, chunk_id=parts[0][0], description="合成说明", name="设备甲"))
    assert operations[6] == (writer.CYPHER_MERGE_RELATION_TEMPLATE.format(rel_type="HAS_PART"),
                             dict(item_name=_ITEM, head="设备甲", tail="接口乙"))
    assert operations[8][1]["description"] == "补充说明"
    for index in (3, 5, 9):
        assert operations[index][0] == writer.CYPHER_LINK_ENTITY_TO_CHUNK


def test_retry_reuses_only_prepared_graph():
    parts = _parts()

    def change_source():
        parts[0][1][0]["name"] = "新名称"
        parts[0][2][0]["tail"] = "新端点"
        parts.pop()

    driver = _Driver(retry=change_source)
    Neo4jGraphWriter().replace_item(driver, _ITEM, parts)
    assert len(parts) == 1 and driver.executions == 1 and driver.closed == 1
    first, second = driver.attempts
    assert len(first) == 10 and first == second and driver.committed == [second]
    assert not driver.reads


def test_frozen_graph_tokens():
    from knowledge.processor.import_process.nodes.writers.neo4j_graph_writer import (
        ALLOWED_ENTITY_LABELS, ALLOWED_RELATION_TYPES,
    )

    assert ALLOWED_ENTITY_LABELS == {"Device", "Part", "Operation", "Step", "Warning", "Condition", "Tool"}
    assert ALLOWED_RELATION_TYPES == {
        "HAS_OPERATION", "HAS_PART", "HAS_STEP", "USES_TOOL", "HAS_WARNING",
        "NEXT_STEP", "AFFECTS", "REQUIRES", "MENTIONED_IN", "RELATED_TO",
    }
    assert isinstance(ALLOWED_ENTITY_LABELS, frozenset) and isinstance(ALLOWED_RELATION_TYPES, frozenset)
    writer, driver = Neo4jGraphWriter(), _Driver()
    names = [dict(name=name, label=name) for name in sorted(ALLOWED_ENTITY_LABELS)]
    edges = [dict(head="Step", type=kind, tail="Tool") for kind in sorted(ALLOWED_RELATION_TYPES)]
    writer.replace_item(driver, _ITEM, [("0", names, edges)])
    assert len(driver.committed[0]) == 26


@pytest.mark.parametrize("fault", ["label", "relation", "name", "head", "tail", "description"])
def test_invalid_legacy_arguments_fail_before_session(fault):
    driver = _Driver()
    _, entities, relations = _parts()[0]
    if fault == "relation":
        relations[0]["type"] = "OTHER"
    elif fault in ("head", "tail"):
        relations[0][fault] = " "
    else:
        entities[0][fault] = {"label": "NotAllowed", "name": "", "description": 7}[fault]
    with pytest.raises((Neo4jError, ValueError)):
        Neo4jGraphWriter().insert(driver, entities, relations, "legacy-1", _ITEM)
    assert not driver.sessions


@pytest.mark.parametrize("method", ["clear", "insert"])
def test_legacy_error_and_log_are_fixed(method, caplog):
    writer, driver = Neo4jGraphWriter(), _Driver()
    key, entities, relations = _parts()[0]
    args = (_ITEM,) if method == "clear" else (entities, relations, key, _ITEM)
    with caplog.at_level("INFO"):
        getattr(writer, method)(driver, *args)
        with pytest.raises(Neo4jError) as error:
            getattr(writer, method)(_Driver(fail="commit"), *args)
    assert _PRIVATE not in str(error.value)
    assert _ITEM not in caplog.text and _PRIVATE not in caplog.text
    assert error.value.__cause__ is None and error.value.__suppress_context__
    assert len(driver.consumed) == (1 if method == "clear" else 6)


@pytest.mark.parametrize("stage", ["session", "enter", "probe", "probe_result", "close"])
def test_graph_probe_fails_closed(stage):
    driver = _Driver(fail=stage)
    with pytest.raises(Neo4jError) as error:
        Neo4jGraphWriter("lab").ensure_ready(driver)
    assert _PRIVATE not in str(error.value) and error.value.__suppress_context__
    assert not driver.executions and not driver.committed


@pytest.mark.parametrize("stage", ["session", "enter", "begin", "commit", "close",
                                    *((op, i) for op in ("run", "result") for i in range(10))])
def test_graph_replacement_stops_at_first_failure(stage, caplog):
    driver = _Driver(fail=stage)
    with caplog.at_level("DEBUG"), pytest.raises(Neo4jError) as error:
        Neo4jGraphWriter().replace_item(driver, _ITEM, _parts())
    assert _PRIVATE not in str(error.value) and error.value.__suppress_context__
    assert _PRIVATE not in caplog.text and _ITEM not in caplog.text
    assert len(driver.committed) == int(stage == "close")
    if isinstance(stage, tuple):
        action, index = stage
        assert len(driver.attempts) == 1 and driver.closed == 1
        assert len(driver.attempts[0]) == index + int(action == "result")
        assert len(driver.consumed) == index


@pytest.mark.parametrize("method", ["clear", "insert", "ensure_ready", "replace_item"])
def test_graph_driver_unavailable(method):
    key, entities, relations = _parts()[0]
    args = {"clear": (_ITEM,), "insert": (entities, relations, key, _ITEM),
            "ensure_ready": (), "replace_item": (_ITEM, _parts())}
    with pytest.raises(Neo4jError):
        getattr(Neo4jGraphWriter(), method)(None, *args[method])


@pytest.mark.parametrize("item", ["", "  ", None, {}, 7, False, "\ud800"])
@pytest.mark.parametrize("method", ["clear", "insert", "replace_item"])
def test_graph_rejects_invalid_scope(item, method):
    driver = _Driver()
    key, entities, relations = _parts()[0]
    args = {"clear": (item,), "insert": (entities, relations, key, item), "replace_item": (item, _parts())}
    with pytest.raises(Neo4jError):
        getattr(Neo4jGraphWriter(), method)(driver, *args[method])
    assert not driver.sessions


@pytest.mark.parametrize("chunk_id", [
    "", " ", True, [], None, 1, 1., "+1", "01", "-0", " 1", "1\n", "１", "1_000",
    "9100000000000001", str(2**63), str(-2**63 - 1), pytest.param("9" * 10_000, id="oversized"),
])
def test_graph_rejects_bad_or_duplicate_last_id(chunk_id):
    driver = _Driver()
    parts = _parts()
    parts[1] = (chunk_id, *parts[1][1:])
    with pytest.raises(Neo4jError):
        Neo4jGraphWriter().replace_item(driver, _ITEM, parts)
    assert not driver.sessions


@pytest.mark.parametrize("value", ["0", str(2**63 - 1), str(-(2**63))])
def test_graph_keeps_int64_strings(value):
    driver = _Driver()
    Neo4jGraphWriter().replace_item(driver, _ITEM, [(value, *_parts()[0][1:])])
    assert driver.committed[0][1][1]["chunk_id"] == value


@pytest.mark.parametrize("fault", [
    "empty", "tuple", "short", "not_tuple", "empty_entities", "tuple_entities", "tuple_relations",
    "missing_label", "bad_label", "missing_type", "bad_type", "absent_head", "absent_tail",
    "bad_entity", "bad_relation", "bad_text", "bad_description", "bad_name", "bad_head",
])
def test_graph_rejects_invalid_last_chunk_before_clearing(fault):
    driver = _Driver()
    parts = _parts()[::-1]
    key, entities, relations = parts[-1]
    if fault == "empty":
        parts = []
    elif fault == "tuple":
        parts = tuple(parts)
    elif fault == "short":
        parts[-1] = (key, entities)
    elif fault == "not_tuple":
        parts[-1] = list(parts[-1])
    elif fault == "empty_entities":
        parts[-1] = (key, [], [])
    elif fault == "tuple_entities":
        parts[-1] = (key, tuple(entities), relations)
    elif fault == "tuple_relations":
        parts[-1] = (key, entities, tuple(relations))
    elif fault == "missing_label":
        entities[-1].pop("label")
    elif fault == "bad_label":
        entities[-1]["label"] = "Device`"
    elif fault == "missing_type":
        relations[0].pop("type")
    elif fault == "bad_type":
        relations[0]["type"] = "UNSUPPORTED"
    elif fault in ("absent_head", "absent_tail"):
        relations[0][fault[7:]] = "无归属"
    elif fault == "bad_entity":
        entities.append("未知")
    elif fault == "bad_relation":
        relations.append(None)
    elif fault == "bad_text":
        entities[-1]["description"] = "\ud800"
    elif fault == "bad_description":
        entities[-1]["description"] = {}
    elif fault == "bad_name":
        entities[-1]["name"] = 1
    elif fault == "bad_head":
        relations[-1]["head"] = False
    with pytest.raises(Neo4jError):
        Neo4jGraphWriter().replace_item(driver, _ITEM, parts)
    assert not driver.sessions
