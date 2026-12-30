"""Phase 14 · 同目录手册新事实、合成条件和逐商品证据。"""
from hashlib import sha256
import json
from difflib import SequenceMatcher
import re

from knowledge.services.live_manual_service import private_agent_text
from .split_audit import _inputs, _normalize
from . import inference_cases as previous

DATA = previous.SOURCE.with_name("live_manual_v5.json")
PAIRS = DATA.with_name("bound_pairs_v1.json")
SAMPLES = "606940029a1dbb27c5bb342859a82da14509c36f409ab31165ea4020894f0062"
CONTROL = "d32047d8f4e5423cb162328fe1c58cd4c4ef77eb9e54ca44c69caec275e230e3"
HISTORY = "00a770427bc4bd952d763948b37f068f386e19d1550561acb7e5ad411cfd3aa1"
METHODS = ("agent","scoped","bound")


def _read(file, key, raw=None):
    data = file.read_bytes() if raw is None else raw
    if sha256(data.replace(b"\r\n",b"\n")).hexdigest() != key:
        raise ValueError("data_changed")
    return json.loads(data)


def exposed():
    used = previous.exposed()
    used.update(k for c in _read(previous.SOURCE, previous.FINGERPRINT) for k in c["gold"])
    for stage in ("dev", "facts"):
        path = DATA.parents[1]/"reports"/"phase13"/stage/"rows.jsonl"
        for line in path.read_bytes().splitlines():
            used.update(json.loads(line)["sources"])
    if previous.legacy.base.digest(sorted(used)) != HISTORY:
        raise ValueError("exposure_changed")
    return used


def _safe(v):
    return type(v) is str and 0 < len(v) <= 300 and v.strip() and v.isprintable() and not private_agent_text(v)


def validate(group):
    if type(group) is not list or len(group) != 20:
        raise ValueError("invalid_cases")
    old,names = previous._prior()
    prior = [q for rows in _inputs()[0].values() for q in rows]
    prior += [q for _,q in previous.legacy.base.CASES]
    prior += [c["question"] for c in old + previous.development() + _read(previous.SOURCE, previous.FINGERPRINT)]
    seen = {_normalize(q) for q in prior}
    used = exposed()
    products,anchors = set(),set()
    dual = mixed = 0
    fields = {"id","items","question","reference","expected","gold","phrases","directions"}
    for i,c in enumerate(group,1):
        if type(c) is not dict or set(c) != fields:
            raise ValueError("invalid_fields")
        items,keys,phrases,signs = (c[k] for k in ("items","gold","phrases","directions"))
        if (any(type(v) is not list for v in (items,keys,phrases,signs))
                or not all(map(_safe,[*items,*phrases,c["question"],c["reference"]]))
                or any(type(k) is not str or not re.fullmatch(r"[0-9]{18}",k) for k in keys)
                or any(x not in ("supports","refutes") for x in signs)):
            raise ValueError("invalid_values")
        target = "restriction" if i<=6 else "facts" if i<=14 else "unknown" if i<=18 else "clarify"
        q = _normalize(c["question"])
        if (c["id"] != f"T{i:02}" or c["expected"] != target or not q
                or not 1 <= len(items) == len(set(items)) <= (1 if i>18 else 2)
                or not set(items) <= names or not len(keys)==len(phrases)==len(signs)==(len(items) if i<=14 else 0)
                or ("refutes" in signs) != (target=="restriction")
                or used.intersection(keys) or len(set(keys)) != len(keys)
                or any(len(p)<6 or p!="".join(p.split()) or _normalize(p) in anchors for p in phrases)
                or len({_normalize(p) for p in phrases}) != len(phrases)
                or any(SequenceMatcher(None,q,r,autojunk=False).ratio() >= .8 for r in seen)):
            raise ValueError("invalid_case")
        dual += len(keys)==2
        mixed += len(set(signs))==2
        products.update(items)
        anchors.update(_normalize(p) for p in phrases)
        used.update(keys)
        seen.add(q)
    if len(products)<8 or dual<4 or not mixed:
        raise ValueError("too_narrow")


def load_cases(raw=None):
    group = _read(DATA, SAMPLES, raw)
    validate(group)
    return group


def controls(raw=None):
    group = _read(PAIRS, CONTROL, raw)
    validate_controls(group)
    return group


def schedule(group):
    for n in (1,2):
        for i,case in enumerate(group):
            start = i % len(METHODS)
            order = METHODS[start:] + METHODS[:start]
            for method in order if n==1 else reversed(order):
                yield case, method, n


def counterfactuals():
    for j,case in enumerate(controls()):
        for i,test in enumerate(case["tests"]):
            methods = METHODS[1:]
            for method in methods if (i+j)%2==0 else reversed(methods):
                yield dict(id=case["id"]+"AB"[i], method=method, lines=case["lines"], **test)


def score(case, docs, answer, method):
    if method not in METHODS:
        raise ValueError("strategy")
    row = previous.legacy.score(case, docs, answer, method)
    if case["gold"] and not row["source_errors"]:
        matched = {p["slot"] for p in row["proof"] if p["target"]}
        opposed = {p["slot"] for p in row["proof"] if p["polarity"] != case["directions"][p["slot"]]}
        row.update(gold_hits=len(matched-opposed), ok=row["ok"] and not opposed)
    return row


def validate_controls(group):
    if type(group) is not list or len(group)!=16:
        raise ValueError("invalid_controls")
    seen = set()
    for i,c in enumerate(group,1):
        if (type(c) is not dict or set(c)!={"id","title","lines","tests"} or c["id"]!=f"P{i:02}"
                or not _safe(c["title"]) or type(c["lines"]) is not list or not 1<=len(c["lines"])<=3
                or not all(map(_safe,c["lines"])) or len(set(c["lines"]))!=len(c["lines"])
                or type(c["tests"]) is not list or len(c["tests"])!=2):
            raise ValueError("invalid_control")
        for t in c["tests"]:
            if (type(t) is not dict or set(t)!={"question","expected"} or not _safe(t["question"])
                    or not _normalize(t["question"]) or _normalize(t["question"]) in seen
                    or t["expected"] not in ("supports","refutes","conflict","rejected")):
                raise ValueError("invalid_control_question")
            seen.add(_normalize(t["question"]))


def snapshot(rows, owned, group):
    docs = previous.snapshot(rows, owned, group)
    used = exposed()
    history = [_normalize(t) for (_,k),t in docs.items() if k in used]
    for c in group:
        for k,phrase in zip(c["gold"],c["phrases"],strict=True):
            if k in used or any(_normalize(phrase) in t for t in history):
                raise ValueError("previous_anchor")
    return docs


def assess(job, model):
    """两版只看同一组中性引用。区别内容拒绝和结构异常。"""
    from types import SimpleNamespace
    from knowledge.processor.query_process.agent.context import Manifest
    from knowledge.processor.query_process.agent.grading import Grade, Citation
    from knowledge.processor.query_process.agent.routing import Goal
    from knowledge.services.constraint_review import BoundEvidence
    from knowledge.services.live_scope import ScopedEvidence

    method = job["method"]
    if method not in METHODS[1:]:
        raise ValueError("strategy")
    clips = tuple(Citation(goal="g1", key=f"control{i}", chunk_id=str(i), start=0, end=len(t),
                           digest=sha256(t.encode()).hexdigest(), text=t, polarity="supports", semantic=True)
                  for i,t in enumerate(job["lines"],1))
    grade = Grade(goal=Goal(key="g1",item="测试设备",attribute="手册条件"),citations=clips)
    valid = False

    def ask(prompt, data, schema):
        nonlocal valid
        answer = model.ask(prompt, data, schema)
        valid = len(answer.labels)==len(clips) and {v.id for v in answer.labels}=={r["id"] for r in data["review"]}
        return answer

    graph = SimpleNamespace(question=job["question"],model=SimpleNamespace(ask=ask),
                            run=SimpleNamespace(check=lambda:None))
    engine = (BoundEvidence if method=="bound" else ScopedEvidence)(graph, None)
    (revised,), accepted, _ = engine._assess((grade,), Manifest(clips=clips), "yes")
    observed = "invalid"
    if valid:
        observed = revised.status if accepted=={clip.ref for clip in revised.citations} else "rejected"
    return dict(id=job["id"],method=method,observed=observed,ok=observed==job["expected"],
                failed=not valid,audit=list(getattr(engine,"audit",())))
