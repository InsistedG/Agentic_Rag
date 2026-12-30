"""TEST-276 / SC-276 题目与金标和实际返回的顺序独立。"""
import pytest


def test_bge_cases_frozen():
    from knowledge.test.query.bge_cases import cases, corpus, gold

    questions, docs = cases(), corpus()
    assert list(questions) == ["D1", "D2", "D3", "D5", "compare"]
    assert [intent.items for intent in questions.values()] == [
        *(("H1", dock, "S1", "S2") for dock in ("D1", "D2", "D3", "D5")), ("A1", "B2")]
    assert len(docs) == len({d["chunk_id"] for d in docs}) == len({d["content"] for d in docs}) == 45
    assert all(type(d["chunk_id"]) is str and 2**53 < int(d["chunk_id"]) < 2**63 for d in docs)
    assert {d["item_name"] for d in docs} == set(gold()) == set("A1 B2 H1 D1 D2 D3 D5 S1 S2".split())
    for name, keys in gold().items():
        group = [d for d in docs if d["item_name"] == name]
        assert len(group) == 5
        indices = [] if name == "D3" else [1, 4] if name == "D5" else [1]
        assert keys == [group[i]["chunk_id"] for i in indices]
    assert set(gold()["D5"]) == {d["chunk_id"] for d in docs
                               if d["content"] in {"D5 在 1080p 75Hz 下支持 HDMI 与 VGA 同时输出。",
                                                   "D5 在 1080p 75Hz 下不支持 HDMI 与 VGA 同时输出。"}}


def _results():
    from knowledge.test.query.bge_cases import EXPECTED, cases, corpus, gold

    rows = {}
    for case, intent in cases().items():
        targets = {}
        for item in intent.items:
            ids = [doc["chunk_id"] for doc in corpus() if doc["item_name"] == item]
            order = [1, 0, 4] if item == "D5" else [1, 2, 3]
            targets[item] = dict(fused=ids, selected=[ids[i] for i in order], citations=gold()[item])
        rows[case] = dict(verdict=EXPECTED[case], targets=targets)
    return rows


def test_bge_cases_macro():
    """TEST-276 / SC-276 共用设备只算一次，D3 不参与排名，D5 一片只占半分。"""
    import json
    from knowledge.test.query import bge_cases

    rows = _results()
    before = json.dumps(rows)
    report = bge_cases.summarize(rows)
    assert json.loads(json.dumps(report, allow_nan=False)) == report
    assert json.dumps(rows) == before
    assert (report["cases"], report["observations"], report["unique_targets"],
            report["ranked_targets"]) == (5, 18, 9, 8)
    assert report["fused"] == {"recall@1": 0, "recall@3": 7.5 / 8, "mrr": .5}
    assert report["selected"] == {"recall@1": 7.5 / 8, "recall@3": 1, "mrr": 1}
    assert report["correct"] == 5 and not report["missing"] and not report["unexpected_citations"]
    assert report["false_yes"] == report["false_no"] == report["unsupported_binary"] == 0


def test_bge_cases_misses():
    """TEST-276 / SC-276 截断后无命中计零，保留融合第五位、双片缺失和每题分母。"""
    from knowledge.test.query.bge_cases import gold, summarize

    rows = _results()
    for case in ("D1", "D2", "D3", "D5"):
        host = rows[case]["targets"]["H1"]
        order = host["fused"]
        order.append(order.pop(1))
        host.update(selected=order[:4], citations=[])
    dock = rows["D5"]["targets"]["D5"]
    dock.update(selected=dock["fused"][:3], citations=[])
    rows["D2"]["verdict"] = rows["D5"]["verdict"] = "unknown"
    report = summarize(rows)
    assert report["fused"] == {"recall@1": 0, "recall@3": 6.5 / 8, "mrr": (3.5 + .2) / 8}
    assert report["selected"] == {"recall@1": 6 / 8, "recall@3": 6.5 / 8, "mrr": 6.5 / 8}
    assert report["missing"] == {"H1": gold()["H1"], "D5": gold()["D5"]}
    assert report["correct"] == 3
    assert report["outcomes"]["D2"] == dict(expected="yes", actual="unknown", targets=4)
    assert report["outcomes"]["compare"] == dict(expected="facts", actual="facts", targets=2)


def test_bge_cases_wrong_answers():
    """TEST-276 / SC-276 明确可否答反与无依据的武断判定分列，错误引文不算命中。"""
    from knowledge.test.query.bge_cases import summarize

    rows = _results()
    for case, actual in zip(rows, ("yes", "no", "yes", "no", "facts"), strict=True):
        rows[case]["verdict"] = actual
    item = rows["D3"]["targets"]["D3"]
    item["selected"] = item["fused"][:]
    item["citations"] = item["selected"][:1]
    report = summarize(rows)
    assert report["correct"] == 1
    assert report["false_yes"] == report["false_no"] == 1 and report["unsupported_binary"] == 2
    assert report["unexpected_citations"] == {"D3": item["citations"]}


@pytest.mark.parametrize("change", [
    lambda r: r.pop("compare"), lambda r: r.update(other=r["D2"]),
    lambda r: r["D3"].pop("verdict"), lambda r: r["D2"].update(verdict="failed"),
    lambda r: r["D2"].update(verdict="other"), lambda r: r["D2"].update(verdict=[]),
    lambda r: r["D1"]["targets"].pop("S1"), lambda r: r["D3"]["targets"].pop("D3"),
    lambda r: r["D5"]["targets"].update(D3=r["D3"]["targets"]["D3"]),
    lambda r: r["D5"].update(targets=None), lambda r: r.update(compare=None),
    lambda r: r["D1"]["targets"]["H1"]["fused"].reverse(),
    lambda r: r["D2"]["targets"]["S2"]["selected"].reverse(),
    lambda r: r["D5"]["targets"]["S1"]["citations"].clear(),
])
def test_bge_cases_reject_incomplete(change):
    """TEST-276 / SC-276 缺题、异常、错误目标及重复目标不一致不得出分。"""
    from knowledge.test.query.bge_cases import summarize

    rows = _results()
    change(rows)
    with pytest.raises(ValueError):
        summarize(rows)


@pytest.mark.parametrize("field", ["fused", "selected", "citations"])
@pytest.mark.parametrize("problem", ["missing", "foreign", "duplicate", "integer", "tuple", "invalid"])
def test_bge_cases_reject_bad_ids(field, problem):
    """TEST-276 / SC-276 不允许隐式转换原片号、错属、重复、错类型或缺字段。"""
    from knowledge.test.query.bge_cases import summarize

    rows = _results()
    dock = rows["D5"]["targets"]["D5"]
    keys = dock[field]
    if problem == "missing":
        del dock[field]
    elif problem == "tuple":
        dock[field] = tuple(keys)
    else:
        keys[0] = {"foreign": rows["D5"]["targets"]["H1"][field][0],
                   "duplicate": keys[-1], "integer": int(keys[0]), "invalid": []}[problem]
    with pytest.raises(ValueError):
        summarize(rows)


@pytest.mark.parametrize("problem", ["truncated", "too_few", "unselected"])
def test_bge_cases_reject_bad_ranking(problem):
    """TEST-276 / SC-276 五片必须完整参与融合，截断至少三片，引用必须来自入选项。"""
    from knowledge.test.query.bge_cases import summarize

    rows = _results()
    dock = rows["D5"]["targets"]["D5"]
    if problem == "truncated":
        dock["fused"].pop(3)
    elif problem == "too_few":
        dock["selected"].pop(1)
    else:
        dock["selected"] = dock["fused"][:3]
    with pytest.raises(ValueError):
        summarize(rows)
