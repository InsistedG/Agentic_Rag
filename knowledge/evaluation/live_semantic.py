"""仅对经过出处复核的已发布引文计分，裁判独立计量。"""
from hashlib import sha256
from .live_benchmark import SEMANTIC, load_cases


def score(value):
    if type(value) in (int, float) and 0 <= value <= 1:
        return float(value)
    return None


def fields(case, docs, proof, *, attributed=False):
    if case["id"] not in SEMANTIC or case not in load_cases() or not 1 <= len(proof) <= 6:
        raise ValueError("outside_semantic_set")
    lines, response = [], []
    for row in proof:
        slot, a, b = row["slot"], row["start"], row["end"]
        if type(slot) is not int or not 0 <= slot < len(case["items"]):
            raise ValueError("bad_slot")
        item = case["items"][slot]
        doc = docs.get((item, row["cid"]), "")
        if type(a) is not int or type(b) is not int or not 0 <= a < b <= len(doc):
            raise ValueError("bad_range")
        text = doc[a:b]
        if sha256(text.encode()).hexdigest() != row["digest"]:
            raise ValueError("bad_excerpt")
        lines.append(f"商品：{item}\n手册原文：{text}" if attributed else text)
        response.append(item+" "+text)
    return dict(user_input="、".join(case["items"])+" "+case["question"], reference=case["reference"],
                retrieved_contexts=lines, response="\n".join(response))


class Judge:
    """每一次派发（含格式修正）先扣次数，不保存输入输出。"""
    def __init__(self, send, *, limit=96):
        if type(limit) is not int or not 1 <= limit <= 96:
            raise ValueError("invalid_limit")
        self.limit, self.send, self.receipts = limit, send, []

    def ask(self, text):
        if len(self.receipts) >= self.limit or not text or len(text.encode()) > 65536:
            raise ValueError("judge_budget")
        self.receipts.append(None)
        packet = self.send(text)
        self.receipts[-1] = packet.get("usage")
        choices = packet["choices"]
        if len(choices) != 1 or choices[0]["finish_reason"] != "stop":
            raise ValueError("judge_incomplete")
        return choices[0]["message"]["content"]


def metrics(judge):
    from importlib.metadata import version
    if version("ragas") != "0.4.3":
        raise ValueError("ragas_version")
    from langchain_core.outputs import Generation, LLMResult
    from ragas.llms.base import BaseRagasLLM
    from ragas.metrics import Faithfulness, LLMContextPrecisionWithReference, LLMContextRecall
    from ragas.run_config import RunConfig

    class Flash(BaseRagasLLM):
        def generate_text(self, prompt, n=1, **kwargs):
            if n != 1:
                raise ValueError("judge_count")
            text = judge.ask(prompt.to_string())
            return LLMResult(generations=[[Generation(text=text)]])

        async def agenerate_text(self, prompt, n=1, **kwargs):
            return self.generate_text(prompt, n)

        def is_finished(self, response):
            return True

    llm = Flash(run_config=RunConfig(max_retries=1,timeout=25,max_workers=1))
    return [cls(llm=llm) for cls in (Faithfulness, LLMContextPrecisionWithReference, LLMContextRecall)]


async def assess(rows, docs, judge, *, attributed=False):
    from .live_benchmark import METRICS, billing, evaluate
    evaluate(rows, {})  # 对齐所有业务记录，禁止从缺失批次挑选成功样本。
    scorers = metrics(judge)
    keys = METRICS[:1] if attributed else METRICS
    from ragas import SingleTurnSample
    index = {(r["method"],r["id"]):r for r in rows}
    scores, issues = {"agent":{}, "compact":{}}, []
    for case in load_cases():
        key = case["id"]
        if key not in SEMANTIC:
            continue
        for method in scores:
            row = index[method,key]
            values = scores[method][key] = dict.fromkeys(keys)
            if row["failed"] or row["source_errors"] or not row["proof"]:
                issues.append([method,key,"no_verified_excerpt"])
                continue
            sample = SingleTurnSample(**fields(case, docs, row["proof"], attributed=attributed))
            for name, metric in zip(keys, scorers[:len(keys)], strict=True):
                try:
                    value = await metric.single_turn_ascore(sample,timeout=90)
                    values[name] = score(value.item() if hasattr(value,"item") else value)
                except Exception:
                    pass
                if values[name] is None:
                    issues.append([method,key,name])
            print(method,key,"scored",sum(v is not None for v in values.values()),flush=True)
    return dict(scores=scores,issues=issues,billing=billing(judge.receipts),ragas="0.4.3")
