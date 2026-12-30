"""Phase 12 按槽冻结判据。商品、原片号、关键片语和能力方向必须同时命中。"""
from hashlib import sha256
import json
import re

from knowledge.services.live_manual_service import private_agent_text
from . import live_benchmark as base
from . import decision_benchmark as previous
from .split_audit import _inputs, _normalize

METHODS = ("agent", "candidate", "semantic")
DEVELOPMENT = ("H03", "H04", "H11", "N02", "N04", "N06", "N11", "N12", "N18", "N19")
SOURCE = base.SOURCE.with_name("live_manual_v3.json")
FINGERPRINT = "0993dfe7a49aaeaf9f3b97272ca3b25180fd8f43b691e9fd717ea36a6fcdb2f8"
CORPUS = "72f1ee0bdb4ab6d3925c97bae0a3148f7aa838d4fed1d39125425f9609a538e8"
OWNERS = "154d9b47f05ca193af35839bde17b028d8fe4fbcd0c967afa375c4a6accbc7c1"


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
    groups, _ = _inputs()
    seen = {_normalize(q) for rows in groups.values() for q in rows}
    old = base.load_cases() + previous.load_cases()
    prior, products = set(), set()
    for names, question in [*base.CASES, *((c["items"], c["question"]) for c in old)]:
        seen.add(_normalize(question))
        prior.update(names)
    dual = 0
    for i, c in enumerate(cases, 1):
        q, names = _normalize(c["question"]), c["items"]
        expected = ("restriction" if i in (1,2,3,7,8,9) else "facts" if i <= 14
                    else "unknown" if i <= 18 else "clarify")
        count = len(names) if i <= 14 else 0
        if (c["id"] != f"Q{i:02}" or not q or q in seen or c["expected"] != expected
                or not c["reference"].strip() or not 1 <= len(names) <= (1 if i > 18 else 2)
                or len(set(names)) != len(names) or prior.intersection(names)
                or any(private_agent_text(t) for t in [*names, c["question"], c["reference"]])
                or not len(c["gold"]) == len(c["phrases"]) == len(c["directions"]) == count
                or any(type(cid) is not str or not re.fullmatch("[0-9]+",cid) for cid in c["gold"])
                or any(not p.strip() or private_agent_text(p) for p in c["phrases"])
                or set(c["directions"]) - {"supports","refutes"}
                or ("refutes" in c["directions"]) != (expected == "restriction")):
            raise ValueError("invalid_case")
        seen.add(q)
        dual += count == 2
        products.update(names)
    if len(products) != 6 or dual < 4:
        raise ValueError("invalid_split")


def snapshot(rows, owned, cases):
    keys = sorted((r["item_name"], str(r["chunk_id"]), r["title"], r["content"]) for r in rows)
    if base.digest(keys) != CORPUS or base.digest(sorted(owned)) != OWNERS:
        raise ValueError("corpus_change")
    docs = {(n, k): text for n, k, _, text in keys if (n, k) in owned}
    for case in cases:
        for i, cid in enumerate(case["gold"]):
            item, phrase = case["items"][i], case["phrases"][i]
            hits = {k for (n, k), text in docs.items() if n == item and phrase in "".join(text.split())}
            if hits != {cid}:
                raise ValueError("missing_or_ambiguous_gold")
    return docs


def development():
    examples = base.load_cases() + previous.load_cases()
    return [dict(c, phrases=[c["phrase"]]*len(c["gold"]),
                 directions=["refutes" if c["expected"]=="restriction" else "supports"]*len(c["gold"]))
            for c in examples if c["id"] in DEVELOPMENT]


def score(case, docs, answer, method):
    # 旧协议保留来源、异常、澄清和缺证判据。有金标时按每款自己的要求计数。
    basic = dict(case, phrase=case["phrases"][0] if case["gold"] else "")
    report = base.grade(basic, docs, answer, method)
    if report["source_errors"]:
        return dict(report, gold_hits=0, proof=[])
    proof = base.projections(basic, docs, answer, method)
    hits = set()
    for pos, source in zip(proof, answer["sources"], strict=True):
        i = pos["slot"]
        sign = source["polarity"]
        if sign not in ("supports","refutes"):
            raise ValueError("invalid_polarity")
        target = (bool(case["gold"]) and case["gold"][i] == pos["cid"]
                  and case["phrases"][i] in "".join(source["text"].split()))
        pos.update(polarity=sign, target=target)
        if target and sign == case["directions"][i]:
            hits.add(i)
    if case["gold"]:
        report["ok"] = (not report["tool_error"] and not answer["missing"]
                        and len(hits) == len(case["items"]) and report["action"] == case["expected"])
    return dict(report, gold_hits=len(hits), proof=proof)


def schedule(cases, repeats):
    for repeat in range(1, repeats+1):
        for i, case in enumerate(cases):
            offset = i % 3
            modes = METHODS[offset:] + METHODS[:offset]
            for method in (modes if repeat == 1 else reversed(modes)):
                yield case, method, repeat
