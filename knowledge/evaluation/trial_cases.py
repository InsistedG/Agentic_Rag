"""Phase 17 · 新原文对照和同目录新证据。计划中的模型输入与答案单独构造。"""
from collections import Counter
from difflib import SequenceMatcher
from functools import lru_cache
import json
import re

from . import bound_cases as prior, clause_benchmark as past
from . import inference_cases as previous
from .split_audit import _normalize


PAIRS = past.DATA.with_name("trial_pairs_v1.json")
CONTROL = "06d6fe2092061872c83f0ee13f2aeb9d4188b17b37c8bf9c19955eab42789795"
GROUPS = ("数值","量词","分支","属性","前提","冲突")
TARGETS = dict(supports=17,refutes=12,rejected=15,conflict=4)


@lru_cache(maxsize=1)
def _history():
    items = past.controls()
    questions = past._historical() | {_normalize(t["question"]) for c in items for t in c["tests"]}
    old = items+prior.controls()+past.inference_judge.controls()
    return questions,frozenset(_normalize(line) for c in old for line in c["lines"])


def validate_controls(cases):
    if type(cases) is not list or len(cases)!=24:
        raise ValueError("pair_count")
    questions,clips = map(set,_history())
    titles,counts = set(),Counter()
    for i,c in enumerate(cases):
        if (type(c) is not dict or c.keys()!={"id","group","title","lines","tests"}
                or c["id"]!=f"N{i+1:02}" or c["group"]!=GROUPS[i//4]
                or not prior._safe(c["title"]) or _normalize(c["title"]) in titles
                or type(c["tests"]) is not list or len(c["tests"])!=2
                or type(c["lines"]) is not list or len(c["lines"]) not in ((2,3) if i>=20 else (1,))):
            raise ValueError("pair_fields")
        titles.add(_normalize(c["title"]))
        for text in c["lines"]:
            if (not prior._safe(text) or not text.endswith("。") or not past.clause_policy.trusted(text)
                    or not _normalize(text) or _normalize(text) in clips):
                raise ValueError("pair_source")
            clips.add(_normalize(text))
        results = set()
        for t in c["tests"]:
            if (type(t) is not dict or t.keys()!={"question","expected"}
                    or type(t["expected"]) is not str or t["expected"] not in TARGETS
                    or not prior._safe(t["question"]) or not past.clause_policy.trusted(t["question"].rstrip("？?"))
                    or not _normalize(t["question"]) or _normalize(t["question"]) in questions):
                raise ValueError("pair_question")
            questions.add(_normalize(t["question"]))
            results.add(t["expected"])
            counts[t["expected"]] += 1
        if len(results)!=2 or ("conflict" in results)!=(i>=20):
            raise ValueError("pair_contrast")
    if counts!=TARGETS:
        raise ValueError("pair_distribution")


def controls(raw=None):
    group = prior._read(PAIRS,CONTROL,raw)
    validate_controls(group)
    return group


def counterfactuals():
    for c in controls():
        for index,t in enumerate(c["tests"]):
            for method in (("scoped","shared") if index==0 else ("shared","scoped")):
                yield dict(id=c["id"]+"AB"[index],method=method,question=t["question"],lines=c["lines"].copy())


DATA = PAIRS.with_name("live_manual_v6.json")
SAMPLES = "97f7f3010668a8ee25650aeddf2b9219ced5b94d985d0889c917c5ad1ad4a6d2"
HISTORY = "aab4ac078691b3ef82d61ed7d1ae844a963af6f54b1f7c4a5b52db9cdbac1135"
METHODS = ("agent","scoped","field")


def exposed():
    used = prior.exposed() | {k for c in prior._read(prior.DATA,prior.SAMPLES) for k in c["gold"]}
    path = DATA.parents[1]/"reports/phase14/facts/rows.jsonl"
    for line in path.read_bytes().splitlines():
        used.update(json.loads(line)["sources"])
    if previous.legacy.base.digest(sorted(used))!=HISTORY:
        raise ValueError("previous_sources")
    return used


@lru_cache(maxsize=16384)
def _near(a,b):
    return SequenceMatcher(None,a,b,autojunk=False).ratio()>=0.8


def validate(group):
    if type(group) is not list or len(group)!=20:
        raise ValueError("business_count")
    names = set(previous.catalog())
    seen = set(_history()[0]) | {_normalize(t["question"]) for c in controls() for t in c["tests"]}
    used,products,anchors = exposed(),set(),set()
    fields = {"id","items","question","reference","expected","gold","phrases","directions"}
    dual = mixed = 0
    for i,c in enumerate(group,1):
        if type(c) is not dict or c.keys()!=fields:
            raise ValueError("business_fields")
        items,keys,phrases,signs = (c[n] for n in ("items","gold","phrases","directions"))
        if (any(type(v) is not list for v in (items,keys,phrases,signs))
                or not all(map(prior._safe,[*items,*phrases,c["question"],c["reference"]]))
                or not past.clause_policy.trusted(c["question"].rstrip("？?"))
                or any(type(k) is not str or not re.fullmatch("[0-9]{18}",k) for k in keys)
                or any(s not in ("supports","refutes") for s in signs)):
            raise ValueError("business_values")
        target = "restriction" if i<=6 else "facts" if i<=14 else "unknown" if i<=18 else "clarify"
        q = _normalize(c["question"])
        if (c["id"]!=f"U{i:02}" or c["expected"]!=target or not q
                or not 1<=len(items)==len(set(items))<=(1 if i>18 else 2) or not set(items)<=names
                or not len(keys)==len(set(keys))==len(phrases)==len(signs)==(len(items) if i<=14 else 0)
                or ("refutes" in signs)!=(target=="restriction") or used.intersection(keys)
                or any(len(p)<6 or p!="".join(p.split()) or _normalize(p) in anchors for p in phrases)
                or len(set(map(_normalize,phrases)))!=len(phrases) or any(_near(q,r) for r in seen)):
            raise ValueError("business_scope")
        dual += len(keys)==2
        mixed += len(set(signs))==2
        products.update(items)
        anchors.update(map(_normalize,phrases))
        used.update(keys)
        seen.add(q)
    if len(products)<8 or dual<4 or not mixed:
        raise ValueError("missing_contrast")


def load_cases(raw=None):
    group = prior._read(DATA,SAMPLES,raw)
    validate(group)
    return group


def snapshot(rows,owned,group):
    docs = previous.snapshot(rows,owned,group)
    used = exposed()
    historic = [_normalize(t) for (_,k),t in docs.items() if k in used]
    for c in group:
        for k,p in zip(c["gold"],c["phrases"],strict=True):
            if k in used or any(_normalize(p) in t for t in historic):
                raise ValueError("known_phrase")
    return docs


def schedule(group):
    for n in (1,2):
        for i,c in enumerate(group):
            start = i%len(METHODS)
            order = METHODS[start:]+METHODS[:start]
            for m in order if n==1 else reversed(order):
                yield c,m,n
