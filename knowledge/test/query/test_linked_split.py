"""SPEC-140 · 候选题分组传播只用于复核，报告不返回题面或标签。"""
from copy import deepcopy
from itertools import product
import json
from pathlib import Path

import pytest

from knowledge.evaluation import split_audit as audit
from knowledge.test.query.test_split_audit import sample


LIMITS = dict(frozen_groups_complete=False, release=False, holdout=None, semantic=None)


def grouped(development, candidates):
    return audit.audit_split_groups(development, candidates)


def test_linked_chain(isolated):
    """TEST-450 / SC-450 · 一次直接重合，沿四种不同分组桥接，最后一题独立。"""
    d, a, b, c, e, f, g = map(sample, "DABCEFG")
    a["families"].extend(d["families"])
    b["conversation"] = a["conversation"]
    c["template"] = b["template"].upper()
    e["manuals"].extend(c["manuals"])
    f["families"].extend(e["families"])
    rows = [a, b, c, e, f, g]
    snapshot = deepcopy(rows)
    before = audit.audit_split([d], rows)
    assert before["affected_positions"] == 1
    expected = dict(positions=6, groups=2, largest_group=5, direct_cross_positions=1,
                    cross_groups=1, cross_group_positions=5, linked_only_positions=4,
                    duplicate_positions=0, review_groups=1, review_positions=5, **LIMITS)
    assert grouped([d], rows) == expected
    assert grouped([d], rows[::-1]) == expected
    assert rows == snapshot and audit.audit_split([d], rows) == before


@pytest.mark.parametrize("external", [False, True])
def test_duplicate_risk_union(isolated, external):
    """TEST-450 / SC-450 · 同题异写与跨分区命中按整组取并集，合法共享不判错。"""
    d, a, b, c, e, f = map(sample, "DABCEF")
    b["text"] = a["text"].lower() + "！"
    c["manuals"] = b["manuals"]
    f["conversation"] = e["conversation"]
    if external:
        c["template"] = d["template"]
    report = grouped([d], [a, c, e, b, f])
    assert report == dict(positions=5, groups=2, largest_group=3,
                          direct_cross_positions=int(external), cross_groups=int(external),
                          cross_group_positions=3 if external else 0, linked_only_positions=2 if external else 0,
                          duplicate_positions=2, review_groups=1, review_positions=3, **LIMITS)


def test_no_implicit_connections(isolated):
    """TEST-450 / SC-450 · 同名异轴不合并，开发行不能成为桥，正常共享无风险。"""
    d, a, b, c, e = map(sample, "DABCE")
    a["families"] = d["families"]
    b["manuals"] = d["manuals"]
    c["template"] = a["conversation"]
    e["manuals"] = c["manuals"]
    assert grouped([d], [a, b, c, e]) == dict(
        positions=4, groups=3, largest_group=2, direct_cross_positions=2,
        cross_groups=2, cross_group_positions=2, linked_only_positions=0,
        duplicate_positions=0, review_groups=2, review_positions=2, **LIMITS)


def oracle(development, rows):
    """独立两两比对，仅用于小规模合成英文标签。不调用生产分组器。"""
    def tokens(row):
        import unicodedata

        text = unicodedata.normalize("NFKC", row["text"])
        return {("question", "".join(text.lower().split()).rstrip("?!。.")),
                ("template", row["template"].lower()), ("session", row["conversation"].lower()),
                *(("family", v.lower()) for v in row["families"]),
                *(("manual", v.lower()) for v in row["manuals"])}

    tags = [tokens(row) for row in rows]
    dev = set().union(*(tokens(row) for row in development))
    keys = {row["key"].lower() for row in development}
    direct = {i for i, row in enumerate(rows) if row["key"].lower() in keys or tags[i] & dev}
    repeated = {i for i in range(len(tags)) for j in range(len(tags)) if i != j
                and any(k == "question" for k, _ in tags[i] & tags[j])}

    groups = []
    remaining = set(range(len(rows)))
    while remaining:
        pending = [remaining.pop()]
        component = set(pending)
        while pending:
            item = pending.pop()
            linked = {i for i in remaining if tags[i] & tags[item]}
            pending.extend(linked)
            component.update(linked)
            remaining -= linked
        groups.append(component)
    crossed = [g for g in groups if g & direct]
    review = [g for g in groups if g & (direct | repeated)]
    return dict(positions=len(rows), groups=len(groups), largest_group=max(map(len, groups)),
                direct_cross_positions=len(direct), cross_groups=len(crossed),
                cross_group_positions=sum(map(len, crossed)),
                linked_only_positions=sum(map(len, crossed)) - len(direct),
                duplicate_positions=len(repeated), review_groups=len(review),
                review_positions=sum(map(len, review)), **LIMITS)


@pytest.mark.parametrize("bridge", ["conversation", "template", "families", "manuals"])
def test_combinations(isolated, bridge):
    """TEST-451 / SC-451 · 128 组交叉与断开，逐组对照独立算法及输入换序。"""
    for direct, middle, tail, link, duplicate in product((False, True), repeat=5):
        d, e, a, b, c, x, y = map(sample, "DEABCXY")
        if direct:
            a["key"] = d["key"].upper()
        if middle:
            b["families"].extend([*a["families"], *d["families"]])
        if tail:
            y["manuals"].extend(e["manuals"])
        if link:
            if bridge in ("families", "manuals"):
                c[bridge] += [b[bridge][0].upper(), x[bridge][0]]
            else:
                c[bridge] = x[bridge] = b[bridge].upper()
        if duplicate:
            c["text"] = y["text"].replace("Y", "ｙ") + " ！"
        rows = [a, b, c, x, y]
        expected = oracle([d, e], rows)
        assert grouped([d, e], rows) == expected
        assert grouped([e, d], rows[2:] + rows[:2]) == expected


def test_long_chain(isolated):
    """TEST-451 / SC-451 · 跨过递归深度，跨多值标签连接首尾。"""
    dev = sample("seed")
    rows = [sample(str(i)) for i in range(2500)]
    for i, row in enumerate(rows):
        row["families"].append(f"family-{i + 1}")
    rows[-1]["template"] = dev["template"]
    result = grouped([dev], rows)
    assert result["groups"] == result["cross_groups"] == result["direct_cross_positions"] == 1
    assert result["review_positions"] == result["largest_group"] == 2500
    assert result["linked_only_positions"] == 2499


def test_script_exposure(isolated):
    """TEST-452 / SC-452 · 按脚本边界计算，不虚构未标注的设备或手册关系。"""
    before = audit.development_inventory()
    scope = dict(direct_turns=17, cross_scripts=15, script_turns=43, linked_only_turns=26)
    assert audit.development_script_exposure() == dict(scripts=16, turns=45, exact=scope,
                                                      normalized=scope, **LIMITS)
    assert audit.development_inventory() == before


def test_script_exposure_varies(isolated, monkeypatch):
    scripts = [["x", "a", "X！"], [" y。", "b"], ["z"]]
    groups = {"mixed": ["x"], "decisions": ["Y"], "routes": [], "memory": sum(scripts, [])}
    monkeypatch.setattr(audit, "_inputs", lambda: (groups, scripts))
    assert audit.development_script_exposure() == dict(
        scripts=3, turns=6, exact=dict(direct_turns=1, cross_scripts=1, script_turns=3, linked_only_turns=2),
        normalized=dict(direct_turns=3, cross_scripts=2, script_turns=5, linked_only_turns=2), **LIMITS)


@pytest.mark.parametrize("field", ["key", "families", "template", "text", "manuals", "conversation"])
@pytest.mark.parametrize("side", [0, 1])
def test_invalid_never_partial(isolated, capsys, field, side):
    """TEST-452 / SC-452 · 坏输入或重复键整批拒绝，异常不泄漏。"""
    data = [[sample("a")], [sample("b")]]
    data[side].append(sample("SYNTHETIC_PRIVATE"))
    data[side][-1][field] = [] if field in ("families", "manuals") else ""
    with pytest.raises(ValueError, match="^invalid_split_input$"):
        grouped(*data)
    data[side][-1] = data[side][0].copy()
    with pytest.raises(ValueError, match="^invalid_split_input$"):
        grouped(*data)
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("name", ["testset_mixed", "agent_routes", "decision_cases", "memory_cases"])
def test_inventory_required(isolated, monkeypatch, name):
    read = Path.read_bytes

    def drift(path):
        if path.name == name + ".json":
            raise OSError("SYNTHETIC_PRIVATE")
        return read(path)

    monkeypatch.setattr(Path, "read_bytes", drift)
    for check in (audit.development_script_exposure, lambda: grouped([sample("d")], [sample("c")])):
        with pytest.raises(ValueError, match="^invalid_development_inventory$") as error:
            check()
        assert error.value.__context__ is None


def test_known_development_and_privacy(isolated, capsys):
    """TEST-452 / SC-452 · 冻结题面能触发组级复核，但不在任何报告中返回。"""
    groups, _ = audit._inputs()
    d, a, b = [sample("SYNTHETIC_PRIVATE_" + tag) for tag in "DAB"]
    a["text"] = " " + groups["decisions"][0] + " ！"
    b["conversation"] = a["conversation"]
    report = grouped([d], [a, b])
    assert report["direct_cross_positions"] == report["linked_only_positions"] == 1
    assert report["review_positions"] == 2
    assert capsys.readouterr() == ("", "")
    for data in (report, audit.development_script_exposure()):
        assert "SYNTHETIC" not in json.dumps(data).upper()
        assert all(data[k] is v for k, v in LIMITS.items())

        def safe(value):
            if isinstance(value, dict):
                return all(safe(v) for v in value.values())
            return value is None or type(value) in (int, bool)

        assert safe(data)
