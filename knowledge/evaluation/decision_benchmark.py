"""独立手册题集和 Agent 对照口径。仅加载本地数据。"""
import json
import re
from hashlib import sha256

from . import live_benchmark as base
from .split_audit import _inputs, _normalize

SOURCE = base.SOURCE.with_name("live_manual_v2.json")
FINGERPRINT = "dcd2793f99b41c33cc035a247567fa4043a517828896bd11b1186b58816b3143"
CORPUS = "84abec3aa1dd02f3af69fcf4dc16179d53507af61f1dad17ec4e2dee6673383d"
OWNERS = "a170272a3cfdfa4849b4afcbba2cf028e294026f7d982e04ed940e4f7cda1bdf"
METHODS = ("agent", "candidate")
DEVELOPMENT = ("H04", "H05", "H07", "H08", "H11")


def load_cases(raw=None):
    raw = SOURCE.read_bytes() if raw is None else raw
    if sha256(raw).hexdigest() != FINGERPRINT:
        raise ValueError("case_change")
    cases = json.loads(raw)
    validate(cases)
    return cases


def validate(cases):
    if not isinstance(cases, list) or len(cases) != 20:
        raise ValueError("case_count")
    history, _ = _inputs()
    seen = {_normalize(q) for group in history.values() for q in group}
    products = set()
    for names, question in [*base.CASES, *((c["items"], c["question"]) for c in base.load_cases())]:
        seen.add(_normalize(question))
        products.update(names)
    for i, c in enumerate(cases, 1):
        names, gold, question = c["items"], c["gold"], _normalize(c["question"])
        actions = ("facts", "restriction") if i <= 14 else ("unknown",) if i <= 18 else ("clarify",)
        if (c["id"] != f"N{i:02}" or c["expected"] not in actions or not question
                or question in seen or not c["reference"].strip() or not 1 <= len(names) <= 2
                or len(set(names)) != len(names) or products.intersection(names)
                or (i <= 8 and len(names) != 2) or ((9 <= i <= 14 or i > 18) and len(names) != 1)
                or len(gold) != (len(names) if i <= 14 else 0)
                or bool(c["phrase"].strip()) != bool(gold)
                or any(type(k) is not str or not re.fullmatch("[0-9]+", k) for k in gold)):
            raise ValueError("invalid_case")
        seen.add(question)


def snapshot(rows, owned, cases):
    keys = sorted((r["item_name"], str(r["chunk_id"]), r["title"], r["content"]) for r in rows)
    if base.digest(keys) != CORPUS or base.digest(sorted(owned)) != OWNERS:
        raise ValueError("corpus_change")
    docs = {(name, cid): text for name, cid, _, text in keys if (name, cid) in owned}
    for c in cases:
        for item, cid in zip(c["items"], c["gold"]):
            if c["phrase"] not in "".join(docs.get((item, cid), "").split()):
                raise ValueError("missing_gold")
    return docs
