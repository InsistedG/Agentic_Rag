"""同目录新事实诊断。严格区分历史引用暴露与从未使用的商品。"""
from difflib import SequenceMatcher
from hashlib import sha256
import json
import re

from knowledge.services.live_manual_service import private_agent_text
from . import constraint_benchmark as legacy
from .split_audit import _inputs, _normalize

SOURCE = legacy.SOURCE.with_name("live_manual_v4.json")
FINGERPRINT = "37207b6afc5c8f25ce0c1a1ade5fe1ca54e899a4b4dbb3213d4fd7e0f154d339"
CORPUS = "171988d1d810791c1b32f295aa3637dbace793e23e7f8e3576d4bac0713081f6"
OWNERS = "85323e8b07b5fee5566be451dc628b0a36ee09214f988a063da81613ef644d65"
EXPOSURE = "32505ce117d767183a2cf42eb3fa433fd3a883579c97bff52039279d71090301"
METHODS = ("agent","semantic","scoped")
DEV = ("Q01","Q02","Q03","Q07","Q08","Q09")


def development():
    group = [c for c in legacy.load_cases() if c["id"] in DEV]
    original = next(c for c in group if c["id"]=="Q07")
    return [*group,dict(original,id="D07",question="只关闭浏览器能真正退出设备的 Web 设置页面吗？")]


def _prior():
    cases = legacy.base.load_cases() + legacy.previous.load_cases() + legacy.load_cases()
    names = {item for case in cases for item in case["items"]}
    names.update(it for ns,_ in legacy.base.CASES for it in ns)
    return cases, names


def catalog():
    return sorted(_prior()[1])


def exposed():
    old,_ = _prior()
    keys = {key for case in old for key in case["gold"]}
    for path in (SOURCE.parents[1]/"reports").glob("phase1[012]/**/rows.jsonl"):
        for line in path.read_bytes().splitlines():
            keys.update(json.loads(line)["sources"])
    if legacy.base.digest(sorted(keys)) != EXPOSURE:
        raise ValueError("history_changed")
    return keys


def validate(cases):
    if not isinstance(cases,list) or len(cases) != 20:
        raise ValueError("case_count")
    old,names = _prior()
    forbidden = {item for c in development() for item in c["items"]}
    prior = [q for group in _inputs()[0].values() for q in group]
    prior.extend(q for _,q in legacy.base.CASES)
    seen = {_normalize(q) for q in prior + [c["question"] for c in old+development()]}
    used = exposed()
    products, anchors = set(),set()
    dual = mixed = 0
    for i,c in enumerate(cases,1):
        if not isinstance(c,dict) or set(c) != {"id","items","question","reference","expected",
                                                 "gold","phrases","directions"}:
            raise ValueError("case_fields")
        items,gold,phrases,signs = [c[k] for k in ("items","gold","phrases","directions")]
        if (not all(type(v) is list for v in (items,gold,phrases,signs))
                or any(type(v) is not str or not v.strip() or private_agent_text(v)
                       for v in [*items,c["question"],c["reference"],*phrases])
                or any(type(k) is not str or not re.fullmatch("[0-9]+",k) for k in gold)
                or any(k not in ("supports","refutes") for k in signs)):
            raise ValueError("case_format")
        q = _normalize(c["question"])
        target = "restriction" if i<=6 else "facts" if i<=14 else "unknown" if i<=18 else "clarify"
        if (c["id"] != f"R{i:02}" or c["expected"] != target or not q
                or not 1 <= len(items) == len(set(items)) <= (1 if i>18 else 2)
                or not set(items) <= names-forbidden
                or not len(gold) == len(phrases) == len(signs) == (len(items) if i<=14 else 0)
                or ("refutes" in signs) != (target=="restriction")
                or used.intersection(gold) or len(set(gold)) != len(gold)
                or any(p != "".join(p.split()) or len(p)<6 or _normalize(p) in anchors for p in phrases)
                or len({_normalize(p) for p in phrases}) != len(phrases)
                or any(SequenceMatcher(None,q,p,autojunk=False).ratio() >= .8 for p in seen)):
            raise ValueError("invalid_case")
        dual += len(gold)==2
        mixed += len(set(signs))==2
        anchors.update(_normalize(p) for p in phrases)
        seen.add(q)
        products.update(items)
        used.update(gold)
    if len(products)<8 or dual<4 or not mixed:
        raise ValueError("insufficient_variety")


def load_cases(raw=None):
    raw = SOURCE.read_bytes() if raw is None else raw
    if sha256(raw.replace(b"\r\n",b"\n")).hexdigest() != FINGERPRINT:
        raise ValueError("case_change")
    cases = json.loads(raw)
    validate(cases)
    return cases


def snapshot(rows, owned, cases):
    keys = sorted((r["item_name"], str(r["chunk_id"]), r["title"], r["content"]) for r in rows)
    if (legacy.base.digest(keys) != CORPUS or legacy.base.digest(sorted(owned)) != OWNERS
            or len({(n,k) for n,k,_,_ in keys}) != len(keys)):
        raise ValueError("corpus_change")
    docs = {(n,k):text for n,k,_,text in keys if (n,k) in owned}
    prior = exposed()
    historical = [_normalize(t) for (n,k),t in docs.items() if k in prior]
    for c in cases:
        for i, key in enumerate(c["gold"]):
            name, phrase = c["items"][i], c["phrases"][i]
            matches = {k for (n,k),t in docs.items() if n == name and phrase in "".join(t.split())}
            if matches != {key}:
                raise ValueError("unverified_anchor")
            if c["id"].startswith("R") and (key in prior or any(_normalize(phrase) in x for x in historical)):
                raise ValueError("previous_anchor")
    return docs


def score(case, docs, answer, method):
    if method not in METHODS:
        raise ValueError("invalid_strategy")
    row = legacy.score(case, docs, answer, method)
    if case["gold"] and not row["source_errors"]:
        matches = {p["slot"] for p in row["proof"] if p["target"]}
        opposing = {p["slot"] for p in row["proof"] if p["polarity"] != case["directions"][p["slot"]]}
        row.update(gold_hits=len(matches-opposing), ok=row["ok"] and not opposing)
    return row


def schedule(cases, repeats=2):
    for n in range(1,repeats+1):
        for i,case in enumerate(cases):
            modes = METHODS[i%3:]+METHODS[:i%3]
            if case["id"] == "D07":
                modes = ("semantic","scoped")
            for method in modes if n==1 else modes[::-1]:
                yield case,method,n
