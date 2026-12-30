"""开发题输入清点及切分风险预检。只返回计数，不产生独立保留集或发布判定。"""
from collections import Counter
from itertools import combinations
import re
import unicodedata

from .agent_benchmark import _DATA, _load


def _normalize(text):
    # 用于定位可疑重合，不能据此判定语义等价，更不能改写原问题。
    folded = unicodedata.normalize("NFKC", text).casefold()
    return "".join(folded.split()).rstrip(".。!?")


def _inputs():
    try:
        data = _load(_DATA)
    except (OSError, ValueError):
        pass
    else:
        scripts = [[turn["query"] for turn in row["turns"]] for row in data["memory_cases"]]
        return {
            "mixed": [row["query"] for row in data["testset_mixed"]],
            "routes": [row["question"] for row in data["agent_routes"]],
            "decisions": [row["question"] for row in data["decision_cases"]],
            "memory": [text for script in scripts for text in script],
        }, scripts
    raise ValueError("invalid_development_inventory")


def _metrics(groups, scripts, transform):
    samples = {k: [transform(v) for v in values] for k, values in groups.items()}
    sets = {k: set(values) for k, values in samples.items()}
    counts = Counter(v for values in samples.values() for v in values)
    other = {k: set().union(*(s for name, s in sets.items() if k != name)) for k in sets}
    return {
        "unique": len(counts),
        "duplicate_texts": sum(n > 1 for n in counts.values()),
        "repeated_positions": sum(n for n in counts.values() if n > 1),
        "shared": {f"{a}_{b}": len(sets[a] & sets[b]) for a, b in combinations(sets, 2)},
        "cross_positions": {k: sum(v in other[k] for v in values) for k, values in samples.items()},
        "memory_scripts": sum(any(transform(v) in other["memory"] for v in script) for script in scripts),
    }


def development_inventory():
    """独立清点四份已验指纹的输入。历史 mixed 只参与重复检查。"""
    groups, scripts = _inputs()
    return {
        **_limits(),
        "groups": {name: len(values) for name, values in groups.items()},
        "positions": sum(map(len, groups.values())),
        "empty_controls": sum(values.count("") for values in groups.values()),
        "exact": _metrics(groups, scripts, str),
        "normalized": _metrics(groups, scripts, _normalize),
    }


def development_script_exposure():
    """冻结的记忆脚本仅按会话分组，与其余三组开发题面交叉核对。"""
    groups, scripts = _inputs()

    def exposure(transform):
        known = {transform(text) for key, rows in groups.items() if key != "memory" for text in rows}
        direct = crossed = turns = 0
        for script in scripts:
            count = sum(transform(text) in known for text in script)
            if count:
                direct += count
                crossed += 1
                turns += len(script)
        return {"direct_turns": direct, "cross_scripts": crossed,
                "script_turns": turns, "linked_only_turns": turns - direct}

    return {**_limits(), "scripts": len(scripts), "turns": sum(map(len, scripts)),
            "exact": exposure(str), "normalized": exposure(_normalize)}


_SINGLE = ("key", "template", "conversation")
_MULTI = ("families", "manuals")


def _limits():
    # 内置四组未完整标注商品族、手册、模板和会话，零碰撞也不能证明独立性。
    return {"frozen_groups_complete": False, "release": False, "holdout": None, "semantic": None}


def _alias(value):
    if type(value) is not str or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]*", value):
        raise ValueError("invalid_split_input")
    return value.lower()


def _validate(rows):
    if type(rows) is not list or not rows:
        raise ValueError("invalid_split_input")
    fields = {*_SINGLE, *_MULTI, "text"}
    checked, keys = [], set()
    for row in rows:
        if (type(row) is not dict or any(type(k) is not str for k in row)
                or row.keys() != fields):
            raise ValueError("invalid_split_input")
        text = row["text"]
        if (type(text) is not str or not _normalize(text)
                or any(unicodedata.category(c).startswith("C") and c not in "\t\r\n" for c in text)):
            raise ValueError("invalid_split_input")
        item = {k: _alias(row[k]) for k in _SINGLE}
        if item["key"] in keys:
            raise ValueError("invalid_split_input")
        keys.add(item["key"])
        for k in _MULTI:
            values = row[k]
            if type(values) is not list or not values:
                raise ValueError("invalid_split_input")
            item[k] = set(map(_alias, values))
            if len(item[k]) != len(values):
                raise ValueError("invalid_split_input")
        checked.append(dict(item, text=text))
    return checked


def _split_inputs(development, candidates):
    development = _validate(development)
    candidates = _validate(candidates)
    groups, _ = _inputs()
    known = {field: {row[field] for row in development} for field in _SINGLE}
    for field in _MULTI:
        known[field] = {name for row in development for name in row[field]}
    texts = {v for values in groups.values() for v in values}
    texts.update(row["text"] for row in development)
    known.update(text=texts, normalized=set(map(_normalize, texts)))
    return candidates, known


def _matches(row, norm, known):
    matches = {key: row[key] in known[key] for key in _SINGLE}
    matches.update({k: not known[k].isdisjoint(row[k]) for k in _MULTI})
    matches.update(text=row["text"] in known["text"], normalized=norm in known["normalized"])
    return matches


def audit_split(development, candidates):
    """按候选位置统计与开发组的交叉、候选内部重复及其并集。"""
    candidates, known = _split_inputs(development, candidates)
    exact = Counter(row["text"] for row in candidates)
    normalized = Counter(_normalize(row["text"]) for row in candidates)
    cross = dict.fromkeys(known, 0)
    within = {"text": 0, "normalized": 0}
    affected = 0
    for row in candidates:
        text = row["text"]
        norm = _normalize(text)
        matches = _matches(row, norm, known)
        for key, found in matches.items():
            cross[key] += found
        within["text"] += exact[text] > 1
        within["normalized"] += normalized[norm] > 1
        affected += any(matches.values()) or normalized[norm] > 1
    return {**_limits(), "positions": len(candidates), "cross": cross,
            "within": within, "affected_positions": affected}


def _candidate_groups(rows, normalized):
    """同轴标签只需连接到首次出现的位置。开发组不能充当候选之间的桥。"""
    parent = list(range(len(rows)))
    sizes = [1] * len(rows)

    def find(i):
        while i != parent[i]:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    first = {}
    for i, row in enumerate(rows):
        labels = [("normalized", normalized[i]), ("conversation", row["conversation"]),
                  ("template", row["template"])]
        labels.extend((field, value) for field in _MULTI for value in row[field])
        for label in labels:
            a, b = find(i), find(first.setdefault(label, i))
            if a == b:
                continue
            if sizes[a] < sizes[b]:
                a, b = b, a
            parent[b] = a
            sizes[a] += sizes[b]
    return [find(i) for i in range(len(rows))]


def audit_split_groups(development, candidates):
    """按候选组复核。直接交叉和内部重复均标记整组，不自动删除或拆分样本。"""
    candidates, known = _split_inputs(development, candidates)
    normalized = [_normalize(row["text"]) for row in candidates]
    counts = Counter(normalized)
    roots = _candidate_groups(candidates, normalized)
    sizes = Counter(roots)
    crossed, repeated = set(), set()
    direct = duplicates = 0
    for row, norm, root in zip(candidates, normalized, roots, strict=True):
        if any(_matches(row, norm, known).values()):
            direct += 1
            crossed.add(root)
        if counts[norm] > 1:
            duplicates += 1
            repeated.add(root)
    linked = sum(sizes[root] for root in crossed)
    review = crossed | repeated
    return {
        **_limits(), "positions": len(candidates), "groups": len(sizes),
        "largest_group": max(sizes.values()), "direct_cross_positions": direct,
        "cross_groups": len(crossed), "cross_group_positions": linked,
        "linked_only_positions": linked - direct, "duplicate_positions": duplicates,
        "review_groups": len(review), "review_positions": sum(sizes[root] for root in review),
    }
