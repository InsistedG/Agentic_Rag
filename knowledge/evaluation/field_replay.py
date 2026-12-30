"""Phase 16 · 使用已登记的枚举判定作同输入开发回放，导入和运行均不触发外部推理。"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace

from knowledge.processor.query_process.agent.context import Manifest
from knowledge.processor.query_process.agent.grading import Citation,Grade
from knowledge.processor.query_process.agent.model import structured_messages
from knowledge.processor.query_process.agent.routing import Goal
from knowledge.services.clause_review import ClauseEvidence
from knowledge.services.field_review import FieldEvidence
from knowledge.services.live_scope import Review
from . import clause_benchmark as cases, clause_metrics as source, field_pins as pins

PROBE = source.probe
ROOT = PROBE.ROOT.with_name("phase16")
RESULT = ROOT/"development.json"


def identity():
    expected = {f"services/field_{name}.py" for name in ("action","facts","review")}
    if (set(pins.CORE)!=expected or pins.PROTOCOL!=PROBE.pins.PROTOCOL
            or pins.REGISTERED!=PROBE.pins.PINNED or PROBE.prior.fingerprint(Path(__file__))!=pins.REPLAY):
        raise ValueError("unregistered_version")
    for item,digest in pins.CORE.items():
        path = PROBE._local(PROBE.BASE/item)
        if PROBE.prior.fingerprint(path)!=digest:
            raise ValueError("candidate_changed")
    return dict(source=pins.PROTOCOL,rows=pins.REGISTERED["pairs/rows.jsonl"],replay=pins.REPLAY,core=pins.CORE)


def payload(task,data,schema):
    """同一运行环境内核对实际消息结构，避免把提示改动误作规则收益。"""
    messages = structured_messages(task,data,schema)
    raw = json.dumps([(message.type,message.content) for message in messages],
                     ensure_ascii=False,allow_nan=False,separators=(",",":"))
    return sha256(raw.encode()).hexdigest()


def review(question,lines,votes,*,mode="field",prior="supports"):
    if (mode not in ("field","clause") or prior not in ("supports","refutes")
            or type(lines) is not list or type(votes) is not list or not 1<=len(votes)==len(lines)<=3
            or not all(cases.prior._safe(t) for t in [question,*lines]) or len(set(lines))!=len(lines)):
        raise ValueError("wrong_input")
    clips = tuple(Citation(goal="g1",key=f"control{i}",chunk_id=str(i),text=t,start=0,end=len(t),
                           digest=sha256(t.encode()).hexdigest(),polarity=prior,semantic=True)
                  for i,t in enumerate(lines,1))
    original = Grade(goal=Goal(key="g1",item="测试设备",attribute="手册条件"),citations=clips)
    expected = dict(question=question,products=["测试设备"],
                    review=[dict(slot=1,id=i,text=t) for i,t in enumerate(lines,11)])
    requests = []

    def ask(task,data,schema):
        requests.append(payload(task,data,schema))
        if len(requests)!=1 or schema is not Review or not source._equal(data,expected):
            raise ValueError("unexpected_call")
        return schema.model_validate(dict(labels=tuple(dict(id=i,effect=v) for i,v in enumerate(votes,11))))

    graph = SimpleNamespace(question=question,model=SimpleNamespace(ask=ask),run=SimpleNamespace(check=lambda:None))
    engine = (FieldEvidence if mode=="field" else ClauseEvidence)(graph,None)
    (updated,),accepted,_ = engine._assess((original,),Manifest(clips=clips),"yes")
    if (engine.invalid or len(requests)!=1 or [a["model"] for a in engine.audit]!=votes
            or [a["id"] for a in engine.audit]!=list(range(11,11+len(lines)))):
        raise ValueError("unverified_result")
    observed = updated.status if accepted and accepted=={c.ref for c in updated.citations} else "rejected"
    approved = {c.chunk_id:c.polarity for c in updated.citations if c.ref in accepted}
    if any(a["final"]!=approved.get(str(i),"unknown") for i,a in enumerate(engine.audit,1)):
        raise ValueError("audit_mismatch")
    return dict(request=requests[0],calls=len(requests),observed=observed,audit=list(engine.audit))


def compare(job,r):
    """两次本地核验，共用一份模型判定。参考答案在核验结束后才参与比较。"""
    args = job["question"],job["lines"],r["votes"]
    old = review(*args,mode="clause")
    new = review(*args)
    if (old["request"]!=new["request"] or old["observed"]!=r["observed"]
            or not source._equal(old["audit"],r["audit"])
            or any(a["before"]!=b["final"] for a,b in zip(new["audit"],old["audit"],strict=True))):
        raise ValueError("replay_changed")
    return dict(id=job["id"],target=job["expected"],before=old["observed"],after=new["observed"],
                request=old["request"],audit=new["audit"])


def summarize(rows,key):
    counts = Counter(source.outcome(r["target"],r[key]) for r in rows)
    passed = [r[key]==r["target"] for r in rows]
    split = sum(r["target"]=="conflict" and r[key] in ("supports","refutes") for r in rows)
    return dict(correct=counts["correct"],pairs=sum(a and b for a,b in zip(passed[::2],passed[1::2],strict=True)),
                false_allow=counts["false_allow"],false_reject=counts["false_reject"],false_block=counts["false_block"],
                false_conflict=counts["false_conflict"],split_conflict=split)


def gates(before,after,losses,same):
    return dict(correct=after["correct"]>=max(44,before["correct"]),pairs=after["pairs"]>=max(20,before["pairs"]),
                false_allow=after["false_allow"]==0,split_conflict=after["split_conflict"]==0,
                false_block=after["false_block"]<=before["false_block"],
                false_reject=after["false_reject"]<before["false_reject"],no_regression=not losses,
                same_payload=same==48)


def load():
    binding = identity()
    data = source.load()
    meta = data["meta"]
    if (data["scoreable"] is not True or data["production"] is not False or not meta or meta["complete"] is not True
            or meta["sha256"]!=binding["rows"] or data["identity"]["protocol"]!=binding["source"]
            or not source._equal(data["rows"],source._read("pairs/rows.jsonl"))
            or not source._equal(meta,source._read("pairs/manifest.json"))):
        raise ValueError("source_changed")
    rows = [compare(job,row) for job,row in zip(cases.counterfactuals(),data["rows"],strict=True)
            if job["method"]=="clause"]
    before,after = (summarize(rows,k) for k in ("before","after"))
    original = data["methods"]["clause"]
    if (len(rows)!=48 or original["correct"]!=before["correct"] or original["pairs"]!=before["pairs"]
            or any(original["failures"][k]!=v for k,v in before.items() if k.startswith("false_"))):
        raise ValueError("reference_changed")
    gains = [r["id"] for r in rows if r["before"]!=r["target"]==r["after"]]
    losses = [r["id"] for r in rows if r["before"]==r["target"]!=r["after"]]
    score = gates(before,after,losses,len(rows))
    return dict(kind="development_replay",identity=binding,rows=rows,before=before,after=after,requests=0,
                payload_equal=len(rows),gains=gains,losses=losses,gates=score,advance=all(score.values()),production=False)


def save(file,data):
    raw = (json.dumps(data,allow_nan=False,ensure_ascii=False,sort_keys=True,indent=2)+"\n").encode()
    if pins.OUTPUT and sha256(raw).hexdigest()!=pins.OUTPUT:
        raise ValueError("different_replay")
    if PROBE._local(file).is_file() and file.read_bytes().replace(b"\r\n",b"\n")==raw:
        return "identical"
    file.parent.mkdir(exist_ok=True)
    with file.open("xb") as target:
        target.write(raw)
    return "generated"


if __name__=="__main__":
    print(save(RESULT,load()))
