"""本机原始规划消息和首轮工具提示的独立五题对照。"""
import argparse
from contextlib import redirect_stderr, redirect_stdout
from graphlib import CycleError
import json
import math
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch


def _usage(record, case, scoped):
    if (type(record) is not dict
            or record.keys() != {"case", "scoped", "input_tokens", "output_tokens", "seconds"}
            or type(record["case"]) is not str or record["case"] != case or record["scoped"] is not scoped
            or any(type(record[k]) is not int or record[k] <= 0 for k in ("input_tokens", "output_tokens"))
            or type(record["seconds"]) is not float or not math.isfinite(record["seconds"])
            or record["seconds"] < 0):
        raise ValueError("invalid_record")
    return {k: record[k] for k in ("input_tokens", "output_tokens", "seconds")}


def _steps(plan, intent):
    """保留真实声明顺序和依赖，模型自拟任务名只以从 1 开始的位置表示。"""
    order = {step.key: n for n, step in enumerate(plan.steps, 1)}
    goals = {g.key: n for n, g in enumerate(intent.goals, 1)}
    return [dict(goal=goals[s.goal], tool=s.tool, after=[order[k] for k in s.after]) for s in plan.steps]


def _one(planner, case, intent, scoped, grants):
    from knowledge.processor.query_process.agent.context import Budget
    from knowledge.processor.query_process.agent.graph import AgentGraph
    from knowledge.processor.query_process.agent.model import StructuredModel
    from knowledge.processor.query_process.agent.planning import make_plan
    from knowledge.processor.query_process.agent.tools import ToolRun
    from knowledge.processor.query_process.retrieval.registry import Registry
    from knowledge.test.query.bge_replay import replay_config

    class Observed(StructuredModel):
        parsed = False

        def ask(self, *args):
            result = super().ask(*args)
            self.parsed = True
            return result

    class CheckedBudget(Budget):
        def reserve(self, messages, reply):
            expected = 128 + reply + sum(len(m.content.encode("utf-8")) for m in messages)
            super().reserve(messages, reply)
            if self.calls != 1 or self.used != expected:
                raise ValueError("invalid_budget")

    run = ToolRun(Registry(replay_config()), isolated=True, snapshot="bge-live", allowed_actions=grants)
    budget = CheckedBudget()
    run.bind_model_budget(budget)
    model = Observed(planner, check=run.check, budget=budget)
    graph = AgentGraph(run, model)
    offset = len(planner.records)
    error, usage, steps = None, None, []
    try:
        plan = make_plan(intent, "agentic", graph.model, run.remaining)
        steps = _steps(plan, intent)
        graph._check_actions(plan, intent, 1)
        run.check()
    except CycleError:
        error = "cycle"
    except TimeoutError:
        error = "expired"
    except ValueError as exc:
        safe = {"model_invalid", "invalid_plan", "duplicate_action", "incomplete_goals",
                "invalid_dependencies", "unauthorized_action", "model_budget_exhausted", "invalid_budget"}
        error = str(exc) if str(exc) in safe else "invalid_plan"
    except Exception:
        error = "planning_failed"
    coverage = bool(steps) or error in ("cycle", "invalid_dependencies")
    authorized = error is None
    records = planner.records[offset:]
    if not records and error == "model_invalid":
        error = "generation_failed"
    elif records or error is None:
        try:
            record, = records
            usage = _usage(record, case, scoped)
        except ValueError:
            error = "invalid_record"
    if not error and (budget.calls != 1 or not budget.used):
        error = "invalid_budget"
    return dict(case=case, schema=model.parsed, coverage=coverage, dag=bool(steps), authorized=authorized,
                accepted=error is None, error=error, steps=steps, calls=budget.calls, reserved=budget.used, usage=usage)


def _group(planner, scoped):
    from knowledge.test.query.bge_cases import cases
    from knowledge.test.query.workbench_catalog import LIVE_INTERFACES, LIVE_LAYOUTS

    items = set(LIVE_INTERFACES).union(*LIVE_LAYOUTS)
    grants = frozenset((1, item, "embedding") for item in items) | {(2, "D3", "hyde")}
    rows = [_one(planner, key, intent, scoped, grants) for key, intent in cases().items()]
    stages = ("schema", "coverage", "dag", "authorized", "accepted")
    return dict(rows=rows, counts=dict(total=len(rows), **{key: sum(r[key] for r in rows) for key in stages}))


def evaluate(planner):
    from knowledge.test.query.qwen_planner import scoped_prompt

    baseline = _group(planner, False)
    with scoped_prompt():
        scoped = _group(planner, True)
    return dict(baseline=baseline, scoped=scoped, eligible=scoped["counts"]["accepted"] == 5)


def _deliver(planner, data):
    from knowledge.test.query.bge_cases import cases
    from knowledge.test.query.bge_live_runtime import warmup
    from knowledge.test.query.bge_milvus_index import LiteIndex
    from knowledge.test.query.bge_milvus_probe import verify
    from knowledge.test.query.bge_milvus_store import load_corpus, open_lite
    from knowledge.test.query.qwen_planner import scoped_prompt
    from knowledge.tools.reranker_utils import get_reranker_model

    model = get_reranker_model()
    warmup(model)
    with open_lite() as client:
        index = LiteIndex(data, client)
        load_corpus(client, index._documents)
        offset = len(planner.records)
        with scoped_prompt(), patch.object(planner, "invoke", wraps=planner.invoke) as generate:
            results = verify(index, model, planner=planner)
            if generate.call_count != 10:
                raise ValueError("invalid_generation_count")
    expected = {mode: dict(searches=19, hits=95, citations=18) for mode in ("sync", "sse")}
    if json.dumps(results, sort_keys=True, allow_nan=False) != json.dumps(expected, sort_keys=True):
        raise ValueError("invalid_delivery_counts")
    # 此轮须重新生成十次，不能把规划对照阶段的记录算入交付。
    records = [dict(case=key, **_usage(record, key, True))
               for key, record in zip(list(cases()) * 2, planner.records[offset:], strict=True)]
    return dict(ok=True, results=results, records=records)


def _run(root, qwen, temp, *, delivery):
    from importlib import metadata
    from knowledge.test.query import bge_probe

    data = None
    if delivery:
        required = {"pymilvus": "2.6.12", "milvus-lite": "3.2.2", "faiss-cpu": "1.10.0"}
        try:
            if any(metadata.version(k) != v for k, v in required.items()):
                raise RuntimeError("incompatible_lite_runtime")
            bge_probe.check_models(root)
            data = bge_probe.worker("encode-delivery", root, temp)
        except Exception:
            # 编码器需在安装禁用子进程的钩子前启动。失败仍可独立核对规划。
            data = None
    sys.addaudithook(bge_probe._offline)
    from knowledge.test.query.qwen_planner import QwenPlanner

    planner = QwenPlanner.load(qwen)
    report = evaluate(planner)
    if delivery:
        if not report["eligible"]:
            report["delivery"] = dict(ok=False, error="not_eligible")
        elif data is None:
            report["delivery"] = dict(ok=False, error="preparation_failed")
        else:
            try:
                report["delivery"] = _deliver(planner, data)
            except Exception:
                report["delivery"] = dict(ok=False, error="delivery_failed")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", help="联合实验的本机 BAAI 权重目录")
    parser.add_argument("--packages", type=Path, help="本机插件安装目录")
    parser.add_argument("--qwen", type=Path, required=True, help="本机 Qwen 权重目录")
    parser.add_argument("--delivery", action="store_true", help="在五题规划合格后追加联合实验")
    args = parser.parse_args(argv)
    if not sys.flags.isolated:
        parser.error("请使用独立解释器 -I")
    if args.delivery and not args.root:
        parser.error("联合实验需指定 BAAI 权重目录")
    for path in (args.root, args.qwen, args.packages):
        if path and (not path.is_absolute() or path.drive.startswith("\\") or not path.is_dir()):
            parser.error("只接受本机绝对目录")
    if args.packages:
        sys.path.append(str(args.packages))
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
    from knowledge.test.query.bge_live_preview import offline_environment

    try:
        with TemporaryDirectory(prefix="qwen-plan-") as temp, open(os.devnull, "w") as sink:
            env = offline_environment(args.root or args.qwen, temp, os.environ)
            with patch.dict(os.environ, env, clear=True), redirect_stdout(sink), redirect_stderr(sink):
                result = _run(args.root, args.qwen, temp, delivery=args.delivery)
    except Exception:
        print("本机规划实验未完成。", file=sys.stderr)
        return 1
    print(json.dumps(result, allow_nan=False))
    return int(args.delivery and not result["delivery"]["ok"])


if __name__ == "__main__":
    sys.exit(main())
