"""仅访问 VMware 只读检索和本机 BGE。不给模型客户端，也不合成回答。"""
from time import perf_counter

from knowledge.processor.query_process.agent.graph import AgentGraph, _load
from knowledge.processor.query_process.agent.planning import Plan, Step
from knowledge.processor.query_process.retrieval.contracts import EvidencePool
from knowledge.services.live_agent import LiveRun, prepare
from knowledge.services.live_evidence import LiveEvidence
from knowledge.services.live_manual_service import _visible_lines, private_agent_text


class _Inspect(LiveEvidence):
    def _select(self, intent, options):
        self.base = options
        self.focused = _visible_lines([d.model_dump() for d in self.docs.values()], intent.items,
                                      question=self.graph.question, private=private_agent_text, focus=True)
        return ()


def inspect_case(service, case):
    start = perf_counter()
    intent = prepare(service, case["items"], case["question"], lambda _: None)
    if isinstance(intent, dict):
        return dict(id=case["id"], state=intent["path"], slots=[], ms=round((perf_counter()-start)*1000,3))
    run = LiveRun(service, None)
    graph = AgentGraph(run)
    graph.question = case["question"]
    goals = {g.key:g for g in intent.goals}
    steps = {g.key:Step(key=g.key,goal=g.key,tool="embedding") for g in intent.goals}
    plan = Plan(version=1, steps=tuple(steps.values()))
    # 仅在取证完成后访问参考片号和短语。两种窗口共享完全相同的融合结果。
    rows = [run.perform(steps[key],goal) for key,goal in goals.items()]
    if any(r.attempt.status not in ("ok","empty") for r in rows):
        raise RuntimeError("retrieval_failed")
    ranked = graph.rank(rows, steps, goals)
    pool = _load(EvidencePool, ranked["pool"])
    inspection = _Inspect(graph, service.confirm)
    inspection(intent, plan, pool, ranked["rankings"], run.request, attempts=[r.attempt for r in rows])
    output = []
    for i,goal in enumerate(intent.goals):
        cid = case["gold"][i] if case["gold"] else None
        keys = {k for k,d in pool.evidence.items() if (d.item_name,d.chunk_id) == (goal.item,cid)}
        table = ranked["rankings"].get(goal.key,{})
        def position(ids):
            return next((n for n,k in enumerate(ids,1) if k in keys),None)
        def visible(window):
            return cid is not None and any(r["slot"] == i+1 and origin["chunk_id"] == cid
                    and case["phrases"][i] in "".join(r["text"].split()) for r, origin in window)
        output.append(dict(slot=i+1, target=cid, fused=position(d["key"] for d in table.get("fused", ())),
                           ranked=position(table.get("selected", ())), owned=(goal.item,cid) in inspection.docs,
                           base=visible(inspection.base), focused=visible(inspection.focused)))
    return dict(id=case["id"], state="measured", slots=output, ms=round((perf_counter()-start)*1000,3))


def measure(service, case):
    start = perf_counter()
    try:
        return inspect_case(service, case)
    except Exception:
        return dict(id=case["id"], state="failed", slots=[], ms=round((perf_counter()-start)*1000,3))


def run(config):
    from hashlib import sha256
    import json
    from knowledge.api.live_manual import connect
    from knowledge.evaluation import inference_cases as cases
    from knowledge.evaluation.inference_run import ROOT
    from knowledge.test.live_phase10_probe import read_corpus
    from knowledge.test.live_phase11_probe import now, save

    output = ROOT/"retrieval"
    if ROOT.resolve() != ROOT.absolute() or output.exists() or output.is_symlink():
        raise ValueError("invalid_destination")
    questions = cases.load_cases()
    names = cases.catalog()
    def snapshot():
        return cases.snapshot(*read_corpus(config,names), questions)

    docs = snapshot()
    service = connect(config, retrieval_only=True)
    if list(service.catalog) != names or any(x is not None for x in (
            service.client,service.kg_client,service.hyde_client)):
        raise ValueError("unexpected_service")
    output.mkdir(parents=True,exist_ok=False)
    path = output/"rows.jsonl"
    start = now()
    with path.open("x", encoding="utf8", newline="\n") as log:
        for case in questions:
            row = measure(service,case)
            log.write(json.dumps(row,allow_nan=False)+"\n")
            log.flush()
            print(case["id"], row["state"], flush=True)
    if snapshot() != docs:
        raise ValueError("changed_corpus")
    save(output/"manifest.json",dict(stage="retrieval",model=None,start=start,end=now(),calls=0,
         cases=cases.FINGERPRINT,corpus=cases.CORPUS,ownership=cases.OWNERS,positions=len(questions),
         sha256=sha256(path.read_bytes()).hexdigest()))


if __name__ == "__main__":
    import argparse
    import logging
    import os
    from pathlib import Path
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--read-only-vm", action="store_true", required=True)
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args()
    logging.disable(logging.CRITICAL)
    os.environ.update(PYTHON_DOTENV_DISABLED="1", HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
                      RAGAS_DO_NOT_TRACK="true", DO_NOT_TRACK="1", LANGCHAIN_TRACING="false",
                      LANGCHAIN_TRACING_V2="false", LANGSMITH_TRACING="false")
    for key in list(os.environ):
        if key.lower().endswith("_proxy") or key in ("OPENAI_API_KEY","DEEPSEEK_API_KEY"):
            os.environ.pop(key)
    try:
        run(args.config)
    except Exception as exc:
        raise SystemExit(type(exc).__name__) from None
