"""冻结开发组的本地判据。数据不完整时拒绝，评测代码不提供发布权限。"""
from sys import float_info

from .agent_benchmark import B1, expected_actions, expected_sources, expected_usage


def _valid(row, case, limit, action, final):
    """用独立标注核验公开列，不信任报告自带的匹配与成功标志。"""
    expected = {
        "case": case, "limit": limit, "action": action, "expected": final,
        "matched": action == final, "verified": True, "eligible": action in ("facts", "yes", "no"),
        "group": "B1" if case in B1 else "control", "sources": expected_sources(case, limit),
        "missing": "service_failure" if action == "failed" else None, "tokens": None, "cost": None,
        **expected_usage(case, limit),
    }
    if row.keys() != expected.keys() | {"elapsed_ms"}:
        return False
    if any(type(row[k]) is not type(v) or row[k] != v for k, v in expected.items()):
        return False
    elapsed = row["elapsed_ms"]
    return (type(elapsed) in (int, float) and 0 <= elapsed <= float_info.max
            and row["tools"] == row["embedding"] + row["hyde"] <= 12
            and row["rounds"] <= limit and row["calls"] <= 16 and row["budget_units"] <= 65536)


def assess_pairs(rows):
    """逐档统计，未核验和重复位置都不计命中。违规信息不带来路不明的字段或内容。"""
    labels = [expected_actions(n) for n in range(3)]
    result = {
        "submitted": 0, "expected": sum(map(len, labels)),
        "actions": [0] * 3, "b1_actions": [0] * 3, "service_failures": [0] * 3,
        "unverified": [len(group) for group in labels], "release": False,
        "holdout": None, "faithfulness": None,
    }
    problems = set()
    index = {}
    try:
        for row in rows:
            result["submitted"] += 1
            if type(row) is not dict:
                problems.add("invalid_row")
                continue
            limit, name = row.get("limit"), row.get("case")
            if (type(limit) is not int or not 0 <= limit <= 2 or type(name) is not str
                    or name not in labels[limit]):
                problems.add("invalid_position")
                continue
            key = limit, name
            if key in index:
                problems.add("duplicate")
                index[key] = None
            else:
                index[key] = row
    except Exception:
        problems.add("input_error")

    for limit, group in enumerate(labels):
        for case, action in group.items():
            row = index.get((limit, case))
            if row is None:
                problems.add("missing_or_duplicate")
                continue
            final = labels[2][case]
            if not _valid(row, case, limit, action, final):
                problems.add("unverified")
                continue
            result["unverified"][limit] -= 1
            result["service_failures"][limit] += int(action == "failed")
            result["actions"][limit] += int(action == final)
            result["b1_actions"][limit] += int(action == final and case in B1)
    return {**result, "passed": not problems, "violations": sorted(problems)}
