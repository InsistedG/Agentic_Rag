"""Phase 19 · 两份已见的首批模型标签。核验两版消息、结果和引文，最后才判分。"""
from collections import Counter
from hashlib import sha256
from itertools import product
import json
import operator
from pathlib import Path
from types import SimpleNamespace

from knowledge.processor.query_process.agent.context import Manifest
from knowledge.processor.query_process.agent.grading import Citation, Grade
from knowledge.processor.query_process.agent.routing import Goal
from knowledge.services.live_scope import PROMPT, Review
from knowledge.services.precision_review import PrecisionEvidence, _RULES
from . import clause_benchmark, field_replay, trial_cases, trial_review


ROOT = Path(__file__).parent / "reports"
SOURCES = {
    15: ("6b62f32f163e3f356f88f0cc8407ad89d9a4c631b8dd2f012fea7916c649ad85",
         "d8bf311dd28d4865e47680d2a4ebcccc074951c4e557adf0072a981c16b4d52f", 43),
    17: ("d6dcd2dac40a801d5584736d66a05d51e836f2f506e80d7e85d6ee2658f8e1d8",
         "06d6fe2092061872c83f0ee13f2aeb9d4188b17b37c8bf9c19955eab42789795", 44),
}


def cases(phase):
    if type(phase) is not int or phase not in SOURCES:
        raise ValueError("unknown_batch")
    module = clause_benchmark if phase == 15 else trial_cases
    if (module.DIGEST if phase == 15 else module.CONTROL) != SOURCES[phase][1]:
        raise ValueError("different_cases")
    return module


def _read(phase):
    path = ROOT / f"phase{phase}" / "pairs" / "rows.jsonl"
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    if sha256(raw).hexdigest() != SOURCES[phase][0]:
        raise ValueError("different_rows")
    return [json.loads(row) for row in raw.splitlines()]


def review(question, lines, votes, *, rules=_RULES):
    """只接收原始问题、窗口和有序标签。两版均调用实际 _assess，模型只读同一票。"""
    job = dict(method="scoped", id="probe", question=question, lines=lines)
    old = trial_review.replay(job, votes)
    clips = tuple(Citation(goal="g1", key=f"control{i}", chunk_id=str(i), start=0, end=len(t),
                           digest=sha256(t.encode()).hexdigest(), text=t, polarity="supports", semantic=True)
                  for i,t in enumerate(lines, 1))
    grade = Grade(goal=Goal(key="g1", item="测试设备", attribute="手册条件"), citations=clips)
    requests = []

    def ask(task, data, schema):
        if schema is not Review:
            raise ValueError("different_schema")
        requests.append(field_replay.payload(task, data, schema))
        return schema.model_validate(dict(labels=tuple(dict(id=i,effect=v) for i,v in enumerate(votes,11))))

    graph = SimpleNamespace(question=question, model=SimpleNamespace(ask=ask), run=SimpleNamespace(check=lambda:None))
    engine = PrecisionEvidence(graph, None, rules=rules)
    (updated,), refs, _ = engine._assess((grade,), Manifest(clips=clips), "yes")
    if (engine.invalid or requests != [old["request"]] or [r["model"] for r in engine.audit] != votes
            or [r["id"] for r in engine.audit] != list(range(11,11+len(clips)))):
        raise ValueError("different_review")
    kept = {c.chunk_id:c for c in updated.citations if c.ref in refs}
    if len(kept) != len(refs) or (refs and len(kept) != len(updated.citations)):
        raise ValueError("partial_evidence")
    for card, clip in zip(engine.audit, clips, strict=True):
        c = kept.get(clip.chunk_id)
        if (card["final"] != (c.polarity if c else "unknown")
                or (c and c.model_copy(update={"polarity":"supports"}) != clip)):
            raise ValueError("different_evidence")
    return dict(request=requests[0], before=old["observed"]["scoped"], after=updated.status if refs else "rejected",
                votes=votes.copy(), audit=list(engine.audit))


def gates(after, *, losses, same, requests):
    return dict(correct=after["correct"] >= 46, pairs=after["pairs"] >= 22,
                false_allow=after["false_allow"] == 0, false_block=after["false_block"] == 0,
                split_conflict=after["split_conflict"] == 0, no_regression=not losses,
                same_payload=same == 48, offline=requests == 0)


def load(phase, *, rules=_RULES):
    module = cases(phase)
    raw = _read(phase)
    predictions = []
    for job, record in zip(module.counterfactuals(), raw, strict=True):
        if (job["id"],job["method"]) != (record["id"],record["method"]):
            raise ValueError("different_position")
        if job["method"] != "scoped":
            continue
        if record["failed"] is not False or type(record["calls"]) is not int or record["calls"] != 1:
            raise ValueError("incomplete_review")
        pair = review(job["question"], job["lines"], record["votes"], rules=rules)
        original = record["observed"]
        if phase == 17:
            if pair["request"] != record["request"]:
                raise ValueError("different_history")
            original = original["scoped"]
        if pair["before"] != original:
            raise ValueError("different_baseline")
        predictions.append(dict(id=job["id"], **pair))
    if len(predictions) != 48 or len({r["id"] for r in predictions}) != 48:
        raise ValueError("incomplete_batch")

    answers = [(c["id"]+suffix, t["expected"]) for c in module.controls()
               for suffix,t in zip("AB", c["tests"], strict=True)]
    rows = []
    for pred,(key,target) in zip(predictions, answers, strict=True):
        if key != pred["id"]:
            raise ValueError("different_target")
        rows.append(dict(**pred, target=target))
    before, after = (field_replay.summarize(rows, k) for k in ("before","after"))
    if before["correct"] != SOURCES[phase][2]:
        raise ValueError("different_result")
    gains = [r["id"] for r in rows if r["before"] != r["target"] == r["after"]]
    losses = [r["id"] for r in rows if r["after"] != r["target"] == r["before"]]
    score = gates(after, losses=losses, same=len(rows), requests=0)
    return dict(kind="development_replay", phase=phase, rows=rows, before=before, after=after,
                requests=0, payload_equal=len(rows), historical_messages=len(rows) if phase==17 else 0,
                gains=gains, losses=losses, gates=score, advance=all(score.values()), production=False)


def inspect_slots(question, slots, *, rules=_RULES):
    """变换实验允许双款与初选反证。每次仅装配一次完整标签，不读取预期。"""
    grades, labels, expected, calls = [], [], [], []
    for i, slot in enumerate(slots, 1):
        goal = Goal(key=f"g{i}", item=f"设备{i}", attribute="手册条件")
        clips = []
        for j,(text, prior, vote) in enumerate(slot, 1):
            ref = i*10+j
            clips.append(Citation(goal=goal.key, key=f"c{ref}", chunk_id=str(ref), start=0, end=len(text),
                                  text=text, digest=sha256(text.encode()).hexdigest(), polarity=prior, semantic=True))
            labels.append(dict(id=ref, effect=vote))
            expected.append(dict(id=ref, slot=i, text=text))
        grades.append(Grade(goal=goal, citations=tuple(clips)))

    def ask(prompt, data, schema):
        calls.append(1)
        if (prompt != PROMPT or schema is not Review or data != dict(
                question=question, products=[g.goal.item for g in grades], review=expected)):
            raise ValueError("matrix_message")
        return Review.model_validate(dict(labels=tuple(reversed(labels))))

    graph = SimpleNamespace(question=question, model=SimpleNamespace(ask=ask), run=SimpleNamespace(check=lambda:None))
    engine = PrecisionEvidence(graph, None, rules=rules)
    context = Manifest(clips=tuple(c for g in grades for c in g.citations))
    updated, refs, _ = engine._assess(tuple(grades), context, "yes")
    if engine.invalid or calls != [1] or len(engine.audit) != len(labels):
        raise ValueError("matrix_review")
    return tuple(g.status if g.citations and all(c.ref in refs for c in g.citations) else "rejected" for g in updated)


def matrix_inputs():
    """独立判据只比较预先定义的整数毫秒，不调用被测转换器或规则。每项均可复算。"""
    signs = (("至少",operator.ge),("大于",operator.gt),("小于",operator.lt),("不超过",operator.le))
    amounts = (("半分钟",30000),("一分半钟",90000),("1.25秒",1250),("2毫秒",2),("0.5小时",1800000))
    effects = ("allow","block","unclear","outside","fact")
    for action,(sign,compare),(limit,ms),delta,vote,prior in product(
            ("运行","录音","测量","待机"),signs,amounts,(-1,0,1),effects,("supports","refutes")):
        value = ms + delta
        inside = compare(value, ms)
        expected = "rejected"
        if inside and vote in ("fact","allow") and prior=="supports":
            expected = "supports"
        if not inside and (vote=="block" or (vote=="fact" and prior=="supports")):
            expected = "refutes"
        # 七位连续数字会命中原入口隐私规则。用等价的整秒与三位毫秒小数。
        seconds, milli = divmod(value, 1000)
        quantity = f"{seconds}.{milli:03}秒" if value >= 1_000_000 else f"{value}毫秒"
        question = f"{action}{quantity}合规吗？"
        statement = f"{action}时间{sign}{limit}。"
        yield "duration", question, (((statement,prior,vote),),), (expected,)

    for part,scope,vote in product(("卡槽","端口","托盘","通道"),("整机","全机","合计","总共"),effects):
        text = f"每个{part}最多连接两台设备。"
        yield "scope", f"{scope}最多连接多少台设备？", (((text,"supports",vote),),), ("rejected",)

    for feature,vote in product(("扫描","打印","充电","运行"),effects):
        for text in (f"{feature}之前必须盖好盖子。",f"建议在{feature}前盖好盖子。", f"盖好盖子后可能正常{feature}。"):
            yield "certainty", f"盖好盖子一定能正常{feature}吗？", (((text,"supports",vote),),), ("rejected",)

    for (left,right),vote in product((("录音","录像"),("上传","下载"),("音频输入","音频输出"),
                                     ("从手机复制","向手机复制")),effects):
        for action,other in ((left,right),(right,left)):
            yield "motion", f"能否{action}？", (((f"允许{other}。","supports",vote),),), ("rejected",)

    for action,pos,neg,reverse in product(("录音","录像","扫描"),effects,effects,(False,True)):
        lines = ((f"可以{action}。","supports",pos),(f"不能{action}。","supports",neg))
        expected = "conflict" if (pos,neg) == ("allow","block") else "rejected"
        yield "conflict", f"能否{action}？", (lines[::-1] if reverse else lines,), (expected,)

    for left,right,reverse in product((49,50,51),(59,60,61),(False,True)):
        parts = [f"第一款等待{left}秒合规吗？",f"第二款录像{right}秒合规吗？"]
        slots = ((("等待时间至少50秒。","supports","fact"),),(("录像时间必须小于1分钟。","supports","fact"),))
        expected = ("supports" if left>=50 else "refutes","supports" if right<60 else "refutes")
        yield "dual", "".join(reversed(parts) if reverse else parts), slots, expected


_ARMS = {"base":frozenset(), "full":_RULES, **{"no_"+key:_RULES-{key} for key in sorted(_RULES)}}
_CODE = (
    "evaluation/precision_replay.py", "evaluation/clause_benchmark.py", "evaluation/trial_cases.py",
    "evaluation/trial_review.py", "evaluation/field_replay.py", "evaluation/clause_metrics.py",
    "services/precision_time.py", "services/precision_scope.py", "services/precision_review.py",
    "services/live_agent.py", "services/live_scope.py", "services/live_manual_service.py",
    "services/live_evidence.py", "services/live_decisions.py", "services/constraint_values.py",
    "services/constraint_rules.py", "services/clause_policy.py",
    "processor/query_process/agent/grading.py", "processor/query_process/agent/routing.py",
    "processor/query_process/agent/context.py", "processor/query_process/agent/model.py",
    "processor/query_process/retrieval/contracts.py",
)
_FILES = ("protocol.json","matrix.jsonl","replay.json","seal.json")


def encode(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",",":"))+"\n").encode()


def identity():
    home = Path(__file__).parents[1]
    files = {name:sha256((home/name).read_bytes().replace(b"\r\n",b"\n")).hexdigest() for name in _CODE}
    rows = list(matrix_inputs())
    return dict(version=1, kind="development_replay", files=files, count=len(rows),
                inputs=sha256(encode(rows)).hexdigest(), sources={str(k):v for k,v in SOURCES.items()},
                arms={key:sorted(rules) for key,rules in _ARMS.items()},
                gates=dict(correct=46,pairs=22,false_allow=0,false_block=0,split_conflict=0,losses=0,
                           same_payload=48,requests=0), production=False)


def build():
    protocol = identity()
    groups = {}
    for phase in SOURCES:
        runs = {key:load(phase,rules=rules) for key,rules in _ARMS.items()}
        full = runs["full"]
        for run in runs.values():
            for a,b in zip(full["rows"],run["rows"],strict=True):
                if any(a[k]!=b[k] for k in ("request","id","target","votes","before")):
                    raise ValueError("changed_ablation_input")
        groups[str(phase)] = dict(full=full, ablation={k:v["after"] for k,v in runs.items()})
    matrix = []
    failures = {name:Counter() for name in _ARMS}
    categories = Counter()
    seen = set()
    for i,(group,q,slots,expected) in enumerate(matrix_inputs(),1):
        key = sha256(encode([q,slots])).hexdigest()
        if key in seen:
            raise ValueError("duplicate_case")
        seen.add(key)
        categories[group] += 1
        actual = {name:inspect_slots(q,slots,rules=rules) for name,rules in _ARMS.items()}
        matrix.append(encode(dict(position=i, digest=key, group=group, expected=expected, results=actual)))
        for name, result in actual.items():
            if result != expected:
                failures[name][group] += 1
    if len(matrix) < 500 or len(matrix) != protocol["count"] or protocol != identity():
        raise ValueError("changed_experiment")
    scores = {name:dict(correct=len(matrix)-sum(counts.values()), failures=dict(counts))
              for name,counts in failures.items()}
    report = dict(groups=groups, matrix=scores, categories=dict(categories),
                  advance=not failures["full"] and all(g["full"]["advance"] for g in groups.values()),
                  production=False, requests=0)
    output = {"protocol.json":encode(protocol), "replay.json":encode(report), "matrix.jsonl":b"".join(matrix)}
    return dict(output, **{"seal.json":encode({k:sha256(v).hexdigest() for k,v in output.items()})})


def save(folder, raw):
    """封存包只允许首次创建或原样复核。拒绝接续残缺的先前输出。"""
    if (set(raw) != set(_FILES) or any(type(data) is not bytes for data in raw.values())
            or raw["seal.json"] != encode({k:sha256(raw[k]).hexdigest() for k in _FILES[:-1]})
            or raw["protocol.json"] != encode(identity())):
        raise ValueError("changed_record")
    paths = {name:folder/name for name in _FILES}
    if folder.is_symlink() or any(p.is_symlink() for p in paths.values()):
        raise ValueError("unexpected_link")
    if any(p.exists() for p in paths.values()):
        if all(p.is_file() and p.read_bytes().replace(b"\r\n",b"\n")==raw[k] for k,p in paths.items()):
            return "identical"
        raise ValueError("existing_record")
    folder.mkdir(exist_ok=True)
    for name,path in paths.items():
        with path.open("xb") as file:
            file.write(raw[name])
    return "generated"


if __name__ == "__main__":
    print(save(ROOT/"phase19", build()))
