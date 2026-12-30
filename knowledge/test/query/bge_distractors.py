"""首轮五片与十五片配对。只在独立合成实验使用，不向查询端提供金标。"""
from knowledge.processor.query_process.agent.planning import search_text
from .bge_cases import corpus
from .bge_modes import mode_cases
from .decision_samples import ATTR


_MODES = ("1080p 50Hz", "1080p 59Hz", "1080p 72Hz", "1080p 85Hz", "1080p 100Hz", "1080p 120Hz",
          "720p 60Hz", "720p 75Hz", "1440p 60Hz", "1440p 75Hz")
_NOTES = ("接口清洁方法", "接口保护盖的安装", "接口故障排查", "端口防尘说明", "HDMI 线缆保养",
          "USB 接口驱动更新", "接口标识说明", "端口检测方法", "USB 线缆收纳", "端口接触不良的处理")


def expanded():
    rows = corpus()
    items = tuple(dict.fromkeys(d["item_name"] for d in rows))
    for i, item in enumerate(items):
        for j, mode in enumerate(_MODES):
            text = (f"{item} 在 {mode} 下支持 {ATTR[item]}。" if item in ATTR
                    else f"{item} 使用手册：{_NOTES[j]}。")
            rows.append(dict(item_name=item, title=item + " 手册", content=text,
                             chunk_id=str(9200000000000001 + 10 * i + j)))
    return rows


def query_texts():
    return tuple(dict.fromkeys(search_text(g) for q in mode_cases().values() for g in q.goals))


def verify_manifest(data, *, delivery=False):
    from .bge_probe import restore_manifest

    if type(delivery) is not bool:
        raise ValueError("invalid_distractor_manifest")
    texts, frozen = query_texts(), expanded()
    if delivery:
        from .bge_live_index import query_texts as delivery_texts
        texts = delivery_texts(modes=True)
    if len(frozen) != 135 or len(texts) != (17 if delivery else 16):
        raise ValueError("invalid_distractor_manifest")
    return restore_manifest(data, frozen, texts, "invalid_distractor_manifest")


def _fixture_matches(content, goal):
    """仅作事后审计。合成集的模式陈述以固定位置标注，接口和其余说明均不排除。"""
    return (not goal.condition or not content.startswith(goal.item + " 在 ")
            or content.startswith(f"{goal.item} 在 {goal.condition} 下"))


def scoped_rank(graph, rows, steps, goals):
    """实测每个目标进入重排的输入对，冻结手册的独立核对不参与图内筛选。"""
    from unittest.mock import patch
    from knowledge.tools import reranker_utils

    model = reranker_utils.get_reranker_model()
    batches = []

    class Observed:
        def compute_score(self, pairs):
            batches.append([list(pair) for pair in pairs])
            return model.compute_score(pairs)

    with patch.object(reranker_utils, "get_reranker_model", return_value=Observed()):
        state = graph.rank(rows, steps, goals)
    evidence = state["pool"]["evidence"]
    expected = []
    pending = set(state["rankings"])
    for step, row in zip(steps.values(), rows, strict=True):
        goal = goals[step.goal]
        kept = [c for c in row.candidates if _fixture_matches(c.content, goal)]
        if not kept:
            continue
        table = state["rankings"].get(step.key)
        if (not table or table["reason"] or not table["selected"]
                or [evidence[h["key"]]["chunk_id"] for h in table["fused"]] != [c.chunk_id for c in kept]):
            raise ValueError("incomplete_scoped_rerank")
        pending.remove(step.key)
        expected.append([[search_text(goal), c.content] for c in kept])
    if pending or batches != expected:
        raise ValueError("scoped_rerank_mismatch")
    return state


_STAGES = ("fused", "selected", "citations")


def _measure_case(row, refs, owners, size, scoped, sources, intent):
    if (type(row) is not dict or row.keys() != {"verdict", "targets"}
            or type(row["verdict"]) is not str
            or row["verdict"] not in ("yes", "no", "unknown", "conflict", "facts")
            or type(row["targets"]) is not dict or row["targets"].keys() != refs.keys()):
        raise ValueError("invalid_case")
    stages = ("retrieved", *_STAGES) if scoped else _STAGES
    found = dict.fromkeys(stages, 0)
    pairs = 0
    goals = {goal.item: goal for goal in intent.goals}
    missing, extra = {}, []
    for item, required in refs.items():
        table = row["targets"][item]
        if type(table) is not dict or table.keys() != found.keys():
            raise ValueError("invalid_stage")
        previous = owners[item]
        for stage in stages:
            keys = table[stage]
            if (type(keys) is not list or any(type(k) is not str for k in keys)
                    or len(set(keys)) != len(keys) or not set(keys) <= previous
                    or stage == stages[0] and len(keys) != size
                    or stage == "selected" and len(keys) < min(3, len(previous))):
                raise ValueError("invalid_selection")
            if scoped and stage == "fused":
                if keys != [k for k in table["retrieved"] if _fixture_matches(sources[k], goals[item])]:
                    raise ValueError("invalid_scope")
                pairs += len(keys)
            current = set(keys)
            found[stage] += len(required & current)
            if lost := (required & previous) - current:
                missing.setdefault(stage, []).extend(sorted(lost))
            previous = current
        extra.extend(sorted(previous - required))
    if scoped:
        found["ranked_pairs"] = pairs
    return dict(outcome=row["verdict"], missing=missing, extra=extra, **found)


def summarize(results, *, wide, scoped=False):
    """失败题保留在总数内，但不将执行失败冒充为某个阶段的漏召。"""
    from .bge_cases import EXPECTED, gold
    from .bge_terminal import _GOLD_60

    questions = mode_cases()
    if (type(wide) is not bool or type(scoped) is not bool or type(results) is not dict
            or results.keys() - questions.keys()):
        raise ValueError("invalid_group")
    docs = expanded() if wide else corpus()
    owners = {item: {d["chunk_id"] for d in docs if d["item_name"] == item} for item in gold()}
    counters = ("retrieved", "ranked_pairs", *_STAGES) if scoped else _STAGES
    sources = {doc["chunk_id"]: doc["content"] for doc in docs}
    report = dict(complete=True, required=0, targets=0, correct=0, extra=0, rows={}, **dict.fromkeys(counters, 0))
    for name, intent in questions.items():
        mode60 = name.endswith("-60")
        expected = "yes" if mode60 else EXPECTED[name]
        refs = {item: {_GOLD_60[item]} if mode60 else set(gold()[item]) for item in intent.items}
        report["targets"] += len(refs)
        report["required"] += sum(map(len, refs.values()))
        try:
            case = _measure_case(results.get(name), refs, owners, 10 if wide else 5, scoped, sources, intent)
        except ValueError:
            case = {"error": "invalid_or_failed"}
            report["complete"] = False
        else:
            report["correct"] += case["outcome"] == expected
            report["extra"] += len(case["extra"])
            for stage in counters:
                report[stage] += case[stage]
        report["rows"][name] = dict(expected=expected, **case)
    report["ok"] = (report["complete"] and report["correct"] == len(questions) == 9 and not report["extra"]
                    and report["targets"] == report["required"] == report["citations"] == 34)
    return report


def compare(data, *, scoped=False):
    from .bge_milvus_store import load_corpus, open_lite
    from .bge_replay import _one

    if type(scoped) is not bool:
        raise ValueError("invalid_scope_flag")
    options = {"filter_display_modes": True} if scoped else {}
    documents, queries = verify_manifest(data)
    report = {}
    for label, wide in (("base", False), ("expanded", True)):
        rows = documents if wide else documents[:45]
        results = {}
        database_failed = False
        try:
            with open_lite() as client:
                load_corpus(client, rows, distractors=wide)
                for name, intent in mode_cases().items():
                    try:
                        results[name] = _one(intent, rows, queries, lite=client, **options)
                    except Exception:
                        # 不输出第三方错误或原始内容。该题计为失败，继续保留其余题的实际分母。
                        results[name] = None
        except Exception:
            database_failed = True
        report[label] = summarize(results, wide=wide, scoped=scoped)
        if database_failed:
            report[label].update(ok=False, complete=False, error="database_failure")
    report["ok"] = report["base"]["ok"] and report["expanded"]["ok"]
    return report
