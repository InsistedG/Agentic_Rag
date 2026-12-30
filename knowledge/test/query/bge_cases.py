"""固定合成手册。金标按原片位置预先指定，不参与向量生成、排序或判定。"""
from .decision_samples import ATTR, chain, chapters, resolve_decision

_NAMES = ("A1", "B2", "H1", "D1", "D2", "D3", "D5", "S1", "S2")
EXPECTED = {"D1": "no", "D2": "yes", "D3": "unknown", "D5": "conflict", "compare": "facts"}


def cases():
    return {**{dock: chain(dock) for dock in ("D1", "D2", "D3", "D5")},
            "compare": resolve_decision("对比 A1 和 B2 的接口")}


def _key(name, index):
    return str(9100000000000001 + 10 * _NAMES.index(name) + index)


def gold():
    return {name: [] if name == "D3" else [_key(name, 1), _key(name, 4)] if name == "D5"
            else [_key(name, 1)] for name in _NAMES}


def corpus():
    rows = []
    for name in _NAMES:
        original = chapters(name, "embedding")
        if name in ATTR:
            other = f"{name} 在 1080p 60Hz 下支持 {ATTR[name]}。"
            note = f"{name} 可在设置中查看刷新率，连接前请检查线缆。"
        else:
            other = f"{name} 的接口清洁前请断开电源。"
            note = f"{name} 的 USB 接口可连接随附的数据线。"
        texts = [other, original[0], note, f"{name} 使用手册中的售后服务信息。",
                 original[1] if name == "D5" else f"{name} 的包装内有电源适配器。"]
        for i, text in enumerate(texts):
            rows.append(dict(item_name=name, title=name + " 手册", content=text, chunk_id=_key(name, i)))
    return rows


def summarize(results):
    """按型号汇总冻结实验。无金标的 D3 只参与结论和引用核对。"""
    def check_fields(row, fields):
        if type(row) is not dict or row.keys() != set(fields) or any(type(k) is not str for k in row):
            raise ValueError("invalid_bge_fields")

    questions = cases()
    check_fields(results, questions)
    refs = gold()
    owned = {item: set() for item in refs}
    for doc in corpus():
        owned[doc["item_name"]].add(doc["chunk_id"])
    ranked = [item for item, keys in refs.items() if keys]
    observed, outcomes = {}, {}
    for case, intent in questions.items():
        row = results[case]
        check_fields(row, ("targets", "verdict"))
        if type(row["verdict"]) is not str or row["verdict"] not in EXPECTED.values():
            raise ValueError("invalid_bge_verdict")
        check_fields(row["targets"], intent.items)
        for item in intent.items:
            target = row["targets"][item]
            check_fields(target, ("fused", "selected", "citations"))
            for keys in target.values():
                if (type(keys) is not list or any(type(k) is not str or k not in owned[item] for k in keys)
                        or len(set(keys)) != len(keys)):
                    raise ValueError("invalid_bge_chunk_ids")
            if (set(target["fused"]) != owned[item] or len(target["selected"]) < 3
                    or not set(target["citations"]).issubset(target["selected"])):
                raise ValueError("invalid_bge_ranking")
            if observed.setdefault(item, target) != target:
                raise ValueError("inconsistent_bge_target")
        outcomes[case] = dict(expected=EXPECTED[case], actual=row["verdict"], targets=len(intent.items))

    def metrics(stage):
        first = top3 = reciprocal = 0.0
        for item in ranked:
            ranks = [i for i, key in enumerate(observed[item][stage], 1) if key in refs[item]]
            first += (1 in ranks) / len(refs[item])
            top3 += sum(i <= 3 for i in ranks) / len(refs[item])
            if ranks:
                reciprocal += 1 / ranks[0]
        n = len(ranked)
        return {"recall@1": first / n, "recall@3": top3 / n, "mrr": reciprocal / n}

    missing, unexpected = {}, {}
    for item, keys in refs.items():
        cited = observed[item]["citations"]
        if gap := [key for key in keys if key not in cited]:
            missing[item] = gap
        if extra := [key for key in cited if key not in keys]:
            unexpected[item] = extra
    pairs = [(o["expected"], o["actual"]) for o in outcomes.values()]
    binary = {"yes", "no"}
    return dict(cases=len(outcomes), observations=sum(o["targets"] for o in outcomes.values()),
                unique_targets=len(observed), ranked_targets=len(ranked), outcomes=outcomes,
                fused=metrics("fused"), selected=metrics("selected"),
                missing=missing, unexpected_citations=unexpected,
                correct=sum(expected == actual for expected, actual in pairs),
                false_yes=pairs.count(("no", "yes")), false_no=pairs.count(("yes", "no")),
                unsupported_binary=sum(a not in binary and b in binary for a, b in pairs))
