"""RAGAS 检索评估器

加载测试集，逐条执行检索管道，收集 RAGAS 所需数据，
使用 LLM-as-judge 计算三项指标：
  - Faithfulness：答案是否基于检索上下文（反幻觉）
  - Context Precision：检索的 chunks 中有多少真正相关
  - Context Recall：关键信息是否都被检索到
"""

import json
import hashlib
import os
import uuid
import logging
from langsmith import tracing_context
import time
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any

# ragas 兼容性修复（须在任何 ragas 导入之前）
from knowledge.evaluation import _patch_ragas_vertexai_import  # noqa: F401

from knowledge.evaluation.agent_id_metrics import normalize_ids
from knowledge.evaluation.config import get_eval_config

logger = logging.getLogger("eval.evaluator")

METRICS = ("faithfulness", "context_precision", "context_recall")
JUDGE_FIELDS = frozenset({"user_input", "retrieved_contexts", "response", "reference"})


def _judge_input(record):
    """发送与验收共用同一份投影。空上下文的占位不计入实际检索数。"""
    return {
        "user_input": record.get("user_input"),
        "retrieved_contexts": list(record["retrieved_contexts"] or [""]),
        "response": record.get("response") or "",
        "reference": record.get("reference") or "",
    }


def _matches_judge_input(record, scored):
    # 先检查回显类型，避免数组或 pandas 缺失值参与布尔比较。
    contexts = scored.get("retrieved_contexts")
    if type(contexts) is not list or any(type(part) is not str for part in contexts):
        return False
    if any(type(scored.get(k)) is not str for k in ("user_input", "response", "reference")):
        return False
    return all(scored[key] == value for key, value in _judge_input(record).items())


def valid_score(value) -> bool:
    """区间比较直接排除非有限值，避免在校验前把大整数转换成浮点数。"""
    return type(value) in (int, float) and 0 <= value <= 1


def valid_snapshot(value) -> bool:
    """快照必须是非空可打印文本，不能依赖裁去首尾空白才能匹配。"""
    return type(value) is str and bool(value) and value == value.strip() and value.isprintable()


def valid_query_id(value) -> bool:
    """文本题号与快照同样检查，另允许非负整数，不接受布尔和浮点数。"""
    return (type(value) is int and value >= 0) or valid_snapshot(value)


class RetrievalEvaluator:
    """基于 RAGAS 的检索质量评估器。

    对测试集中每条 query 执行完整检索管道，收集：
      - user_input: 用户问题
      - retrieved_contexts: 检索到的文档文本列表
      - response: LLM 生成的答案
      - reference: 参考答案（ground truth）

    然后使用 RAGAS LLM-as-judge 计算多维指标。
    """

    def __init__(self, config=None, *, group="baseline", snapshot="", manifest=None, overrides=None):
        self.overrides = dict(overrides or {})
        self.group = group
        self.snapshot = (os.getenv("EVAL_INDEX_SNAPSHOT", "")
                         if type(snapshot) is str and snapshot == "" else snapshot)
        self.manifest = manifest or {}
        self.dataset = ""
        self.run = ""

        self.config = config or get_eval_config()

    def evaluate(self, testset_path: str) -> Dict[str, Any]:
        """运行完整评估。

        Returns:
            评估报告 dict，含 summary / per_query / ragas_score。
        """
        # 1. 加载测试集
        if os.getenv("EVAL_ISOLATED") != "1" or not valid_snapshot(self.snapshot):
            raise RuntimeError("评测要求独立隔离环境和明确索引快照")
        raw = Path(testset_path).read_bytes()
        items = self._parse_testset(raw)
        self.dataset = hashlib.sha256(raw).hexdigest()
        logger.info(f"加载测试集: {len(items)} 条查询")

        # 2. 批量执行检索管道，收集 RAGAS 输入数据
        logger.info("执行检索管道...")
        records = self._run_pipeline(items)

        # 3. RAGAS 评估
        logger.info("RAGAS LLM-as-judge 评估中...")
        try:
            scores = self._run_ragas_evaluate(records)
        except Exception:
            logger.warning("裁判不可用")
            scores = []
        per_query, summary, coverage = self._aggregate(records, scores)
        report = {
            "timestamp": datetime.now().isoformat(),
            "testset": Path(testset_path).name,
            "dataset_sha256": self.dataset,
            "snapshot": self.snapshot,
            "run": self.run,
            "group": self.group,
            "coverage": coverage,
            "num_queries": len(items),
            "summary": summary,
            "per_query": per_query,
            "config_snapshot": self._snapshot_config(),
        }

        return report

    def evaluate_and_save(self, testset_path: str, output_path: str = None) -> str:
        """评估并保存报告。"""
        report = self.evaluate(testset_path)

        if output_path is None:
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            reports_dir = Path(self.config.eval_reports_dir)
            reports_dir.mkdir(parents=True, exist_ok=True)
            output_path = str(reports_dir / f"eval_{ts}_{self.run}.json")

        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "x", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)

        self._print_summary(report["summary"])
        logger.info("评估报告已保存")
        return output_path

    # ------------------------------------------------------------------ #
    #  数据加载                                                             #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _load_testset(path: str) -> List[Dict]:
        return RetrievalEvaluator._parse_testset(Path(path).read_bytes())

    @staticmethod
    def _parse_testset(raw: bytes) -> List[Dict]:
        items = json.loads(raw.decode("utf-8"))
        if type(items) is not list or not items:
            raise ValueError("题集必须是非空数组")
        seen = set()
        for i, item in enumerate(items):
            if type(item) is not dict or type(item.get("query")) is not str or not item["query"].strip():
                raise ValueError("缺少有效问题")
            key = item.get("query_id", i)
            if not valid_query_id(key) or str(key) in seen:
                raise ValueError("无效或重复题号")
            seen.add(str(key))
            item["expected_chunk_ids"] = normalize_ids(item.get("expected_chunk_ids", []))
        return items

    def _ranking_status(self, item, snapshot):
        """只有经过外部人工核定的快照映射可用于排名。"""
        ids = item.get("expected_chunk_ids")
        query_id = item.get("query_id")
        if not ids or not valid_query_id(query_id) or type(self.manifest) is not dict:
            return "unverified"
        if not valid_snapshot(snapshot) or self.manifest.get("snapshot") != snapshot:
            return "unverified"
        mapping = self.manifest.get("verified_ids")
        if type(mapping) is not dict or not self.dataset or self.manifest.get("dataset") != self.dataset:
            return "unverified"
        try:
            if normalize_ids(ids) == ids == mapping.get(str(query_id)):
                return "verified"
        except ValueError:
            pass
        return "unverified"

    def _run_pipeline(self, items: List[Dict]) -> List[Dict]:
        """逐条执行查询管道，收集 RAGAS 输入数据。"""
        # 并行分支启动前先核对两路上限，避免另一分支在非法配置下仍产生调用。
        effective_k = self._snapshot_config()["effective_k"]
        try:
            from knowledge.processor.query_process.main_graph import query_app
        except ImportError:
            raise RuntimeError("查询图加载失败") from None

        self.run = uuid.uuid4().hex
        records = []
        for i, item in enumerate(items):
            result = {}
            query = item["query"]
            begin = time.time()

            try:
                key = json.dumps([self.dataset, self.run, self.group, i, item.get("query_id")])
                scope = "eval_" + hashlib.sha256(key.encode()).hexdigest()
                state = {
                    "evaluation": True,
                    "eval_overrides": self.overrides,
                    "original_query": query,
                    "session_id": scope,
                    "task_id": scope,
                    "is_stream": False,
                }
                with tracing_context(enabled=False):
                    result = query_app.invoke(state)

            except Exception:
                logger.warning("查询执行失败")
                result = {"outcome": "failed", "error_code": "pipeline_error"}
            finally:
                from knowledge.utils.task_utils import clear_task
                clear_task(scope)
            visible = result.get("visible_evidence") or []
            ranked = result.get("reranked_docs") or []
            records.append({
                "query_id": item.get("query_id", i),
                "user_input": query, "response": result.get("answer", ""),
                "reference": item.get("reference", ""),
                "retrieved_contexts": [d["text"] for d in visible],
                "sources": [d["source"] for d in visible],
                "branches": {name: result[name + "_status"] for name in ("embedding", "hyde", "kg", "web")
                             if name + "_status" in result},
                "visible_ids": [str(d["chunk_id"]) for d in visible if d.get("chunk_id")],
                "reranked_ids": [str(d["chunk_id"]) if d.get("chunk_id") is not None
                                   else None for d in ranked],
                "omitted": result.get("omitted", {}),
                "action": result.get("outcome", "answer"),
                "error": result.get("error_code") or None,
                "elapsed_s": round(time.time() - begin, 5),
                "ranking": self._ranking_status(item, self.snapshot),
                "effective_k": effective_k.copy(),
                "usage": result.get("usage") or {"tokens": None, "cost": None},
            })
            if (i + 1) % 5 == 0 or i == len(items) - 1:
                logger.info(f"检索进度: {i + 1}/{len(items)}")

        return records

    # ------------------------------------------------------------------ #
    #  RAGAS 评估                                                          #
    # ------------------------------------------------------------------ #

    def _run_ragas_evaluate(self, records: List[Dict]) -> list:
        """使用 RAGAS LLM-as-judge 计算指标。"""
        if not records:
            return []

        from ragas import evaluate, EvaluationDataset
        # 使用旧版指标 API（ragas 0.4.x collections 指标与 evaluate() 不兼容）
        from ragas.metrics import (
            faithfulness,
            context_precision,
            context_recall,
        )

        # 构建 RAGAS 评估 LLM（ragas 0.4.x 使用 llm_factory）
        from openai import OpenAI
        from ragas.llms import llm_factory
        from knowledge.processor.import_process.config import get_config

        cfg = get_config()
        # 评估专用 API（优先 EVAL_API_KEY，留空则复用管线 DashScope 凭证）
        import os as _os
        eval_api_key = _os.getenv("EVAL_API_KEY") or cfg.openai_api_key
        eval_api_base = _os.getenv("EVAL_API_BASE") or cfg.openai_api_base
        judge_client = OpenAI(api_key=eval_api_key, base_url=eval_api_base)
        judge_model = self.config.eval_judge_model or cfg.item_model or "deepseek-chat"
        evaluator_llm = llm_factory(
            judge_model, client=judge_client,
            max_tokens=4096,
        )

        # 构建 EvaluationDataset
        dataset = EvaluationDataset.from_list([_judge_input(rec) for rec in records])

        try:
            result = evaluate(
                dataset=dataset,
                metrics=[faithfulness, context_precision, context_recall],
                llm=evaluator_llm,
                batch_size=4,  # 限制并发避免 DashScope 限流
            )
            return result.to_pandas().to_dict(orient="records")
        except Exception:
            logger.warning("评判失败")
            return []

    @staticmethod
    def _aggregate(records, scores):
        """先按题保留缺失原因。裁判缺行时不能把后续分数错配到其他题。"""
        aligned = type(scores) in (list, tuple) and len(scores) == len(records)
        # 仅整批不含输入列的旧调用沿用位置配对，混合返回须逐行验证。
        has_echo = aligned and any(
            type(score) is dict and not JUDGE_FIELDS.isdisjoint(score) for score in scores
        )
        rows = []
        for i, rec in enumerate(records):
            row = {k: v for k, v in rec.items() if k not in JUDGE_FIELDS}
            row["num_retrieved"] = len(rec["retrieved_contexts"])
            row["scores"], row["missing"] = {}, {}
            scored = scores[i] if aligned and type(scores[i]) is dict else {}
            if has_echo and not _matches_judge_input(rec, scored):
                scored = {}
            for metric in METRICS:
                value = scored.get(metric)
                if rec.get("error") or rec.get("action") == "failed":
                    reason = "pipeline_error"
                elif metric not in scored:
                    reason = "judge_failed"
                elif not valid_score(value):
                    reason = "missing_score"
                else:
                    row["scores"][metric] = float(value)
                    continue
                row["scores"][metric] = None
                row["missing"][metric] = reason
            rows.append(row)
        summary, coverage = {}, {}
        for metric in METRICS:
            values = [r["scores"][metric] for r in rows if r["scores"][metric] is not None]
            coverage[metric] = {"valid": len(values), "expected": len(rows)}
            summary[metric] = round(sum(values) / len(values), 4) if values else None
        return rows, summary, coverage

    def _snapshot_config(self):
        from dataclasses import replace
        from knowledge.processor.query_process.config import get_config
        qc = replace(get_config(), **self.overrides)
        snapshot = {key: getattr(qc, key) for key in (
            "rrf_k", "rrf_kg_weight", "rrf_web_weight", "rrf_embedding_weight",
            "rrf_hyde_weight", "rrf_max_results", "embedding_search_limit",
            "hyde_search_limit", "rerank_max_top_k")}
        snapshot["effective_k"] = {name: qc.search_limit(name) for name in ("embedding", "hyde")}
        return snapshot

    @staticmethod
    def _print_summary(summary: Dict):
        print("\n" + "=" * 60)
        print("RAGAS 评估结果")
        print("=" * 60)
        for metric, score in summary.items():
            if score is None:
                print(f"  {metric}: 待验证")
            elif metric == "error":
                print(f"  ERROR: {score}")
            else:
                print(f"  {metric}: {score:.4f}")
        print("-" * 60)
        print("  指标说明:")
        print("    faithfulness       — 答案是否基于检索内容（反幻觉）")
        print("    context_precision  — 检索的文档是否相关")
        print("    context_recall     — 关键信息是否都召回")
        print("  注: AnswerRelevancy 需要额外 embedding 模型，暂未启用")
        print("=" * 60)


# ================================================================== #
#  测试入口                                                              #
# ================================================================== #

if __name__ == "__main__":
    import argparse

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    parser = argparse.ArgumentParser(description="RAGAS 检索评估器")
    parser.add_argument("--testset", "-t", required=True, help="测试集 JSON 文件路径")
    parser.add_argument("--output", "-o", default=None, help="评估报告输出路径")
    args = parser.parse_args()

    evaluator = RetrievalEvaluator()
    evaluator.evaluate_and_save(args.testset, args.output)
