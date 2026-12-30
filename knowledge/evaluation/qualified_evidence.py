"""验证历史 U06 的来源和缺失信息。实际回执与四种初选假设分别登记。"""
from hashlib import sha256
from itertools import product
import json
import os

from knowledge.processor.query_process.agent.grading import Citation,Grade,applicable_manual
from knowledge.processor.query_process.agent.routing import Goal
from knowledge.processor.query_process.retrieval.contracts import Evidence,RetrievalRequest
from knowledge.processor.query_process.retrieval.evidence import source_key
from . import qualified_replay as replay, passage_benchmark as previous, trial_cases, trial_metrics, trial_pins
from .bge_reliability import BASE, SNAPSHOT, _json, _local, _load, _require, _signature


ROOT=previous.ROOT.with_name("phase22")
ARCHIVE=ROOT.with_name("phase17")
FILES=tuple(dict.fromkeys((*previous.FILES,
    "evaluation/qualified_cases.py","evaluation/qualified_replay.py","evaluation/qualified_evidence.py",
    "services/qualified_review.py","services/qualified_rule.py","evaluation/precision_replay.py",
    "evaluation/field_replay.py","evaluation/clause_metrics.py","evaluation/trial_review.py",
    "evaluation/trial_metrics.py","evaluation/trial_pins.py","evaluation/inference_metrics.py",
    "test/live_phase17_probe.py","evaluation/bound_metrics.py","evaluation/field_pins.py",
    "evaluation/reports/phase15/pairs/rows.jsonl","evaluation/reports/phase17/protocol.json",
    "evaluation/reports/phase17/evidence.json","evaluation/reports/phase19/protocol.json",
    "evaluation/reports/phase21/protocol.json",
    *("evaluation/reports/phase17/"+s for s in trial_pins.PINNED),
)))
_METHODS=("field","agent","scoped","scoped","agent","field")
_SIGNS=("supports","refutes")
_raw=previous._bytes


def _sha(data):
    return sha256(data).hexdigest()


def history():
    """复用封存校验器，再逐字核对回执对象，禁止在内存中重写缺票或旧批失败。"""
    batch=trial_metrics.load()
    raw=_raw(ARCHIVE/"facts/rows.jsonl")
    proof=_raw(ARCHIVE/"evidence.json")
    _require(_sha(raw)==trial_pins.PINNED["facts/rows.jsonl"] and _sha(proof)==trial_pins.EVIDENCE
             and _json(batch["facts"])==_json([json.loads(line) for line in raw.splitlines()])
             and _json(batch["evidence"])==_json(json.loads(proof))
             and len(batch["facts"])==112 and batch["evidence"]["counts"]["technical"]==6
             and batch["evidence"]["counts"]["complete"] is False)
    return batch


def select(batch):
    case,=[c for c in trial_cases.load_cases() if c["id"]=="U06"]
    rows=[r for r in batch["facts"] if r["id"]==case["id"]]
    _require(len(rows)==6 and all(trial_metrics.valid_fact(row,case) for row in rows))
    return case,rows


def _existing(row,method,repeat):
    _require(row["id"]=="U06" and row["method"]==method and type(row["repeat"]) is int and row["repeat"]==repeat
             and row["ok"] is row["failed"] is row["tool_error"] is False and row["limit_ok"] is True
             and all(type(row[k]) is int and row[k]==0 for k in ("source_errors","link_errors"))
             and len(row["links"])==2)
    expected=None
    if method=="field":
        _require(len(row["audit"])==2)
        for i,card in enumerate(row["audit"],11):
            _require(type(card["id"]) is int and card["id"]==i and card["slot"]==1
                     and card["before"]==card["final"]=="unknown" and card["model"]=="fact")
        expected=[card["model"] for card in row["audit"]]
    else:
        _require(row["audit"]==[])
    return expected


def _hypotheses(question,goal,request,doc,clips,votes):
    results=[]
    for signs in product(_SIGNS,repeat=2):
        values=tuple(c.model_copy(update={"polarity":s}) for c,s in zip(clips,signs,strict=True))
        grade=Grade(goal=goal,citations=values)
        result=replay.compare_sources(question,grade,{(goal.item,doc.chunk_id):doc},request,votes)
        approved=[r["id"] for r in result["audit"] if r["final"]!="unknown"]
        results.append(dict(assume=list(signs),before=result["before"],after=result["after"],approved=approved))
    return results


def inspect(case,records,source):
    """只使用来源已确认的两行。run、snapshot 和初选是本地重放身份，不冒充历史运行。"""
    _require(case["id"]=="U06" and len(case["items"])==1 and len(records)==6)
    item=case["items"][0]
    request=RetrievalRequest(snapshot="attested",run_ref="offline",deadline=100)
    goal=Goal(key="g1",item=item,attribute="手册条件")
    doc=Evidence(source="local",chunk_id=str(source["chunk_id"]),item_name=source["item_name"],
                 title=source["title"],content=source["content"],snapshot=request.snapshot)
    _require(applicable_manual(doc,goal,request))
    text={(item,doc.chunk_id):doc.content}
    common=None
    summary=[]
    for n,(row,method) in enumerate(zip(records,_METHODS,strict=True)):
        repeat=n//3+1
        votes=_existing(row,method,repeat)
        links=row["links"]
        current=[]
        for i,link in enumerate(links,11):
            _require(type(link["id"]) is int and link["id"]==i and link["cid"]==doc.chunk_id
                     and link["accepted"] is (method=="agent"))
            excerpt=trial_metrics._quote(text,item,link)
            current.append(Citation(key=source_key(request.run_ref,doc),goal=goal.key,chunk_id=doc.chunk_id,
                                    text=excerpt,start=link["start"],end=link["end"],
                                    digest=_sha(doc.content.encode()),semantic=True,polarity="supports"))
        _require(current[0].end<=current[1].start and (common is None or common==current))
        common=current
        scenarios=[] if votes is None else _hypotheses(case["question"],goal,request,doc,current,votes)
        summary.append(dict(method=method,repeat=repeat,actual=False,initial=None,matched=len(current),
                            votes=votes,same_prompt=False if votes else None,scenarios=scenarios))
    return summary


def passes(items):
    """独立验收真值。初选没有保存，四种假设均需如实列出。"""
    expected=[]
    for n,method in enumerate(_METHODS):
        field=method=="field"
        scenarios=[]
        if field:
            for a,b in product(_SIGNS,repeat=2):
                ok=a==b=="supports"
                scenarios.append(dict(assume=[a,b],before="rejected",after="refutes" if ok else "rejected",
                                      approved=[11] if ok else []))
        expected.append(dict(method=method,repeat=1+n//3,actual=False,initial=None,matched=2,
                             votes=["fact","fact"] if field else None,same_prompt=False if field else None,
                             scenarios=scenarios))
    return _json(items)==_json(expected)


def collect(config):
    from knowledge.test.live_phase10_probe import read_corpus
    from . import inference_cases

    batch=history()
    case,records=select(batch)
    raw,owned=read_corpus(config,inference_cases.catalog())
    docs=inference_cases.snapshot(raw,owned,[])
    _require(len(raw)==660 and len(docs)==616)
    trial_metrics.verify_quotes(batch["facts"],trial_cases.load_cases(),docs)
    identity=case["items"][0],records[0]["links"][0]["cid"]
    matches=[r for r in raw if (r["item_name"],str(r["chunk_id"]))==identity]
    _require(len(matches)==1 and matches[0]["content"]==docs[identity])
    return inspect(case,records,matches[0])


def protocol():
    _require(replay.input_digest()==replay.MATRIX_DIGEST)
    return dict(schema=1,files={f:_sha(_raw(BASE/f)) for f in FILES},matrix=replay.MATRIX_DIGEST,
                corpus=SNAPSHOT,original=660,technical=6,unexecuted=8,calls=0,
                positions=[16,17,18,76,77,78],assumptions=4,historical=[47,48],
                gates=dict(mismatches=0,lost=0,altered=0,requests=0,qualified=288,opposite=144,conflicts=144))


def freeze():
    raw=_json(protocol())
    _local(ROOT).mkdir(parents=True,exist_ok=True)
    with _local(ROOT/"protocol.json").open("xb") as handle:
        handle.write(raw)


def check():
    raw=_raw(ROOT/"protocol.json")
    _require(_json(protocol())==raw)
    return _sha(raw)


def benchmarks():
    groups=[replay.historical(n) for n in (15,17)]
    matrix=replay.matrix()
    passed=(all(g["passed"] for g in groups) and matrix["passed"] and matrix["converted"]==288
            and matrix["veto"]==144 and matrix["preserved_conflict"]==144)
    return dict(passed=passed,groups=groups,matrix=matrix)


def run(config,*,read_only_vm):
    _require(read_only_vm is True and os.environ.get("PYTHON_DOTENV_DISABLED")=="1"
             and not os.environ.get("DEEPSEEK_API_KEY") and not os.environ.get("OPENAI_API_KEY"))
    binding=check()
    with _local(ROOT/"result.json").open("xb") as out:
        stage="before"
        try:
            first=collect(config)
            stage="benchmark"
            results=benchmarks()
            stage="after"
            second=collect(config)
            _require(check()==binding and _json(first)==_json(second))
            stage="complete"
            success=passes(first) and results["passed"] is True
            result=dict(stage=stage,passed=success,protocol=binding,calls=0,production=False,benchmarks=results,
                        assumptions=first if passes(first) else None)
        except Exception:
            result=dict(stage=stage,passed=False,protocol=binding,calls=0,production=False)
        out.write(_json(result))
    return result


def read(expected):
    raw=_raw(ROOT/"result.json")
    _require(_signature(expected) and _sha(raw)==expected)
    result=_load(raw)
    _require(result["protocol"]==check() and type(result["calls"]) is int and result["calls"]==0
             and result["production"] is False and type(result["passed"]) is bool)
    return result
