"""固定成对原句与独立 NLI。不给模型初始方向、预期结果或其他策略输出。"""
from hashlib import sha256
import json

from knowledge.services.live_manual_service import private_agent_text
from . import constraint_judge as previous
from . import live_calibration as nli
from .inference_cases import SOURCE

TARGETS = ("R01","R02","R03","R04","R07","R08","R10","R12")
CONTROL = "4b050e8c43ab02fa737b762b5097b3436bb56ad9c0742122e2215861bdbe73b3"


def controls(raw=None):
    raw = SOURCE.with_name("live_controls_v1.json").read_bytes() if raw is None else raw
    if sha256(raw.replace(b"\r\n",b"\n")).hexdigest() != CONTROL:
        raise ValueError("control_changed")
    return json.loads(raw)


def context(case, docs, row):
    if row.get("failed") is not False or row.get("tool_error") is not False or row.get("source_errors") != 0:
        return None,"unavailable"
    if row.get("proof")==[] and row.get("sources")==[]:
        return None,"no_evidence"
    text, error = nli._context(case, docs, row)
    if error or not text or private_agent_text(text):
        return None,"invalid_proof"
    try:
        if [p["cid"] for p in row["proof"]] != row["sources"]:
            raise ValueError
        for p in row["proof"]:
            i = p["slot"]
            clip = docs[case["items"][i],p["cid"]][p["start"]:p["end"]]
            target = (bool(case["gold"]) and p["cid"] == case["gold"][i]
                      and case["phrases"][i] in "".join(clip.split()))
            if p["target"] is not target or p["polarity"] not in ("supports","refutes"):
                raise ValueError
    except (IndexError,KeyError,ValueError,TypeError):
        return None,"invalid_proof"
    return text,None


def evaluate_claim(judge, case, docs, row):
    if case["id"] not in TARGETS or row["id"] != case["id"]:
        raise ValueError("wrong_case")
    text, issue = context(case,docs,row)
    if issue:
        return dict(verdict=0 if issue=="no_evidence" else None, issue=issue)
    claim = "、".join(case["items"])+"："+case["reference"]
    return next(previous._ask(judge, [(text,claim)]))


def calibration():
    for pair in controls():
        for i,claim in enumerate(pair["claims"]):
            yield dict(id=pair["id"]+("+" if i==0 else "-"), context="\n".join(pair["lines"]),
                       claim=claim, expected=1-i)


def counterfactuals():
    for j,pair in enumerate(controls()):
        for i,row in enumerate(pair["tests"]):
            modes = ("semantic","scoped")
            for method in (modes if (i+j)%2==0 else reversed(modes)):
                yield dict(id=pair["id"]+"AB"[i],method=method,lines=pair["lines"],**row)


def measure_review(client, case):
    """复用实际复核函数。固定可见原句及中性初选，单独观察结构合法性。"""
    from types import SimpleNamespace
    from knowledge.processor.query_process.agent.context import Budget, Manifest
    from knowledge.processor.query_process.agent.grading import Citation, Grade
    from knowledge.processor.query_process.agent.model import StructuredModel, bounded_chat
    from knowledge.processor.query_process.agent.routing import Goal
    from knowledge.services.live_constraints import SemanticEvidence
    from knowledge.services.live_scope import ScopedEvidence

    method = case["method"]
    engine = {"semantic":SemanticEvidence, "scoped":ScopedEvidence}[method]
    clips = tuple(Citation(goal="g1", key=f"control{i}", chunk_id=str(i), start=0, end=len(t),
                           digest=sha256(t.encode()).hexdigest(), text=t, polarity="supports", semantic=True)
                  for i,t in enumerate(case["lines"],1))
    grade = Grade(goal=Goal(key="g1",item="测试设备",attribute="手册条件"),citations=clips)
    budget = Budget(limit=1)

    class Observed:
        valid = False
        def ask(self, task, data, schema):
            model = bounded_chat(client, 14, lambda:None, output_tokens=1024, budget=budget)
            r = StructuredModel(model,budget=budget,reply=1024).ask(task,data,schema)
            offered = {x["id"] for x in data["review"]}
            self.valid = (r.bound(offered) if method == "semantic" else
                          len(r.labels) == len(offered) and {x.id for x in r.labels} == offered)
            return r

    graph = SimpleNamespace(question=case["question"], model=Observed(), run=SimpleNamespace(check=lambda:None))
    evidence = engine(graph,None)
    (verified,), accepted, _ = evidence._assess((grade,), Manifest(clips=clips), "yes")
    if not graph.model.valid:
        decision = "invalid"
    elif accepted != {c.ref for c in verified.citations}:
        decision = "rejected"
    else:
        decision = verified.status
    return dict(id=case["id"],method=method,observed=decision,ok=decision==case["expected"],
                failed=not graph.model.valid)
