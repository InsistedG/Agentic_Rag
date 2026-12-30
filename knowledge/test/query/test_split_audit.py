"""SPEC-133 · 只检查开发数据和合成切分，禁止将检查结果当作独立质量分数。"""
import json
from pathlib import Path

import pytest

from knowledge.evaluation.agent_benchmark import freeze


def test_frozen_inventory(isolated):
    """TEST-429 / SC-429 · 原口径独立。重复位置含首个样本，脚本只计一次。"""
    from knowledge.evaluation.split_audit import development_inventory

    original = freeze()
    assert (original["positions"], original["unique"], original["mixed"]) == (89, 54, 25)
    report = development_inventory()
    assert freeze() == original
    assert report["positions"] == 114 and report["empty_controls"] == 1
    assert report["groups"] == {"mixed": 25, "routes": 32, "decisions": 12, "memory": 45}
    for name, unique, repeated, routes in [("exact", 79, 48, 2), ("normalized", 78, 49, 3)]:
        assert report[name] == {
            "unique": unique, "duplicate_texts": 13, "repeated_positions": repeated,
            "shared": {"mixed_routes": 0, "mixed_decisions": 0, "mixed_memory": 0,
                       "routes_decisions": 2, "routes_memory": 2, "decisions_memory": 8},
            "cross_positions": {"mixed": 0, "routes": routes, "decisions": 8, "memory": 17},
            "memory_scripts": 15,
        }


@pytest.mark.parametrize("name", ["testset_mixed", "agent_routes", "decision_cases", "memory_cases"])
@pytest.mark.parametrize("fault", ["drift", "absent"])
def test_refuse_modified_input(isolated, monkeypatch, name, fault):
    from knowledge.evaluation.split_audit import development_inventory

    read = Path.read_bytes

    def broken(path):
        if path.name == name + ".json":
            if fault == "absent":
                raise OSError("SYNTHETIC_PATH")
            return read(path) + b" "
        return read(path)

    monkeypatch.setattr(Path, "read_bytes", broken)
    with pytest.raises(ValueError, match="^invalid_development_inventory$") as error:
        development_inventory()
    assert error.value.__context__ is None


@pytest.mark.parametrize("text,expected", [
    (" Ｄ１　双屏\t７５Ｈｚ？！。", "d1双屏75hz"),
    ("D1 不支持 HDMI + VGA？", "d1不支持hdmi+vga"),
    ("1080p 60Hz", "1080p60hz"), ("D-1", "d-1"),
    ("D1.2", "d1.2"), ("B，A", "b,a"), ("A?B?", "a?b"),
])
def test_format_rules(text, expected):
    from knowledge.evaluation.split_audit import _normalize

    assert _normalize(text) == expected


def sample(tag):
    return {"key": "key-"+tag, "text": "合成产品 "+tag+" 支持双路输出吗？",
            "families": ["family-"+tag], "manuals": ["manual-"+tag+"-v1"],
            "template": "template-"+tag, "conversation": "session-"+tag}


@pytest.mark.parametrize("field", ["key", "text", "families", "manuals", "template", "conversation"])
def test_single_axis_and_positions(isolated, field):
    """TEST-430 / SC-430 · 任一分组相交即记录，单条命中多轴也只计一个位置。"""
    from knowledge.evaluation.split_audit import audit_split

    a, b, c = (sample(t) for t in "ABC")
    b[field] = a[field]
    if field in ("families", "manuals"):
        b[field] = ["other", *a[field]]
    report = audit_split([a], [b, c])
    assert report["positions"] == 2 and report["affected_positions"] == 1
    assert report["cross"][field] == 1
    assert sum(report["cross"].values()) == (2 if field == "text" else 1)
    assert report["within"] == {"text": 0, "normalized": 0}


def test_multi_axis_and_safe_reuse(isolated):
    from knowledge.evaluation.split_audit import audit_split

    a, b, c, d, e = [sample(t) for t in "ABCDE"]
    a["manuals"].append("additional")
    c.update(families=a["families"] + b["families"], manuals=["additional"],
             text=b["text"][:-1].upper(), conversation=b["conversation"])
    e.update(template=d["template"], conversation=d["conversation"])
    result = audit_split([a,b], [c,d,e])
    assert result["cross"] == {"families": 1, "manuals": 1, "template": 0,
                               "conversation": 1, "key": 0, "text": 0, "normalized": 1}
    assert result["affected_positions"] == 1
    assert audit_split([b,a], [e,d,c]) == result


def test_duplicate_union(isolated):
    from knowledge.evaluation.split_audit import audit_split

    a, b, c, d, e = [sample(t) for t in "ABCDE"]
    b.update(text=a["text"])
    c.update(text=a["text"])
    d.update(text=a["text"].replace("A", "ａ") + " ！")
    result = audit_split([a], [b,c,d,e])
    assert result["within"] == {"text": 2, "normalized": 3}
    assert result["cross"]["text"] == 2 and result["cross"]["normalized"] == 3
    assert result["affected_positions"] == 3
    assert audit_split([e], [b,c,d])["affected_positions"] == 3


def test_check_frozen_questions_even_when_metadata_differs(isolated):
    from knowledge.evaluation.agent_benchmark import _DATA, _load
    from knowledge.evaluation.split_audit import audit_split

    corpus = _load(_DATA)
    b, c, d, e = [sample(t) for t in "BCDE"]
    b["text"] = corpus["testset_mixed"][0]["query"]
    c["text"] = corpus["agent_routes"][0]["question"]
    d["text"] = corpus["decision_cases"][0]["question"]
    e["text"] = "   "+corpus["memory_cases"][0]["turns"][1]["query"]+"  "
    result = audit_split([sample("A")], [b,c,d,e])
    assert result["cross"]["text"] == 3 and result["cross"]["normalized"] == 4
    assert result["affected_positions"] == 4


@pytest.mark.parametrize("field,value", [
    ("text", ""), ("text", "？ !\t。"), ("text", "a\u200bb"), ("text", "bad\udfff"),
    ("text", "abc\x00def"), ("text", 123), ("text", True), ("text", None),
    ("key", 12), ("key", ["id"]), ("key", "id 1"), ("key", ""), ("template", None),
    ("template", "模板"), ("template", " hello"), ("conversation", ""), ("conversation", True),
    ("families", []), ("families", [""]), ("families", ["one","ONE"]),
    ("families", [None]), ("families", "family"), ("manuals", ["v1","v1"]),
    ("manuals", ["v.1",False]), ("manuals", ("v1",)), ("manuals", ["../secret"]),
    ("manuals", ["v1\n"]), ("expected", "SYNTHETIC_LABEL"), ("split", "holdout"),
])
@pytest.mark.parametrize("side", [0, 1])
def test_invalid_row(isolated, side, field, value):
    """SC-431 / TEST-431 · 两个分区同样拒绝错误结构、隐藏字符和附带标签。"""
    from knowledge.evaluation.split_audit import audit_split

    groups = [[sample("A")], [sample("B")]]
    groups[side].append(sample("SYNTHETIC_PRIVATE") | {field: value})
    with pytest.raises(ValueError, match="^invalid_split_input$") as error:
        audit_split(*groups)
    assert error.value.__context__ is None


@pytest.mark.parametrize("side", [0, 1])
@pytest.mark.parametrize("bad", [None, [], (), False, "raw", {}, [1], [dict()],
                                  [sample("A"),sample("B") | {"key": "KEY-a"}]])
def test_invalid_batch(isolated, bad, side):
    from knowledge.evaluation.split_audit import audit_split

    groups = [[sample("A")], [sample("B")]]
    groups[side] = bad
    with pytest.raises(ValueError, match="^invalid_split_input$"):
        audit_split(*groups)


@pytest.mark.parametrize("key", list(sample("A")))
def test_missing_axis(isolated, key):
    from knowledge.evaluation.split_audit import audit_split

    lost = sample("B")
    del lost[key]
    with pytest.raises(ValueError, match="^invalid_split_input$"):
        audit_split([sample("A")], [lost])


def test_case_aliases_and_clean_limits(isolated, capsys):
    from knowledge.evaluation.split_audit import audit_split, development_inventory

    a = sample("SYNTHETIC_PRIVATE")
    b = sample("B")
    report = audit_split([a], [b])
    assert report["affected_positions"] == 0
    assert set(report) == {"positions", "cross", "within", "affected_positions",
                           "release", "holdout", "semantic", "frozen_groups_complete"}
    b.update(families=[a["families"][0].upper()], conversation=a["conversation"].lower())
    overlapping = audit_split([a], [b])
    assert overlapping["cross"]["families"] == overlapping["cross"]["conversation"] == 1
    assert overlapping["affected_positions"] == 1
    for data in (report, overlapping, development_inventory()):
        assert data["release"] is False and data["holdout"] is None and data["semantic"] is None
        assert data["frozen_groups_complete"] is False
        assert "SYNTHETIC" not in json.dumps(data).upper()
        # 报告叶子只能是数值、布尔和空值。
        def counts_only(node):
            if isinstance(node, dict):
                return all(counts_only(v) for v in node.values())
            return node is None or type(node) in (bool, int)
        assert counts_only(data)
    assert capsys.readouterr() == ("", "")


def test_check_reads_frozen_even_for_unseen_split(isolated, monkeypatch):
    from knowledge.evaluation.split_audit import audit_split

    monkeypatch.setattr(Path, "read_bytes", lambda _: b"invalid")
    with pytest.raises(ValueError, match="^invalid_development_inventory$"):
        audit_split([sample("A")], [sample("B")])


@pytest.mark.parametrize("suffix", [".", "．", "。.", "？！ .", ". \n!"])
def test_trailing_full_stops(isolated, suffix):
    """SC-430 / TEST-430 · 末尾句点不拆分同题，数字中间的小数点仍决定条件。"""
    from knowledge.evaluation.split_audit import audit_split

    a,b,c = [sample(t) for t in "ABC"]
    a["text"] = "SYN-A，2.5 Gbps。"
    b["text"] = "syn-A, 2.5 Gbps"+suffix
    c["text"] = "syn-A, 25 Gbps"+suffix
    result = audit_split([a], [b,c])
    assert result["cross"]["normalized"] == 1 and result["cross"]["text"] == 0
    assert result["affected_positions"] == 1
