"""合成开发集的冻结与配对评测。执行器由隔离调用方提供，预测端看不到标签。"""
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter


_DATA = Path(__file__).with_name("data")
_FROZEN = {
    "testset_mixed": "5c8a209659d015f0387dfa6d61489947eeea70e1bc2b55c135389276c975d23b",
    "agent_routes": "154b705eb4de45239cdcedfc55674650a0ebbbaa008b2980fa6608435f81af0e",
    "decision_cases": "c46d2f766562f299b510411f5dd8f60f0abca9d85b00663801b32dde88980cc0",
    "memory_cases": "0f4c3da14efa27b9c91725dfeb9db39941fefd8803d521e8aeb2035ca5af14c0",
}
B1 = frozenset(("I02", "D01", "D02", "D03", "D04", "D05", "D06", "V01"))


def _load(directory):
    data = {}
    for name, digest in _FROZEN.items():
        raw = (Path(directory) / (name + ".json")).read_bytes()
        if sha256(raw).hexdigest() != digest:
            raise ValueError("invalid_fingerprint")
        data[name] = json.loads(raw)
    return data


def freeze(directory=_DATA, *, split="development"):
    """只统计逐字相同的输入，保留轮次；历史 mixed 仅核对指纹与数量。"""
    if type(split) is not str or split != "development":
        raise ValueError("development_only")
    data = _load(directory)
    routes = [r["question"] for r in data["agent_routes"]]
    decisions = [r["question"] for r in data["decision_cases"]]
    scripts = data["memory_cases"]
    turns = [step["query"] for case in scripts for step in case["turns"]]
    all_inputs = routes + decisions + turns
    b1 = sum(row["id"] in B1 for row in data["decision_cases"])
    return {
        "split": split, "fingerprints": _FROZEN.copy(),
        "mixed": len(data["testset_mixed"]), "routes": len(routes), "decisions": len(decisions),
        "scripts": len(scripts), "turns": len(turns), "positions": len(all_inputs),
        "unique": len(set(all_inputs)), "groups": {"B1": b1, "control": len(decisions) - b1},
        "overlap": {
            "routes_decisions": len(set(routes) & set(decisions)),
            "routes_memory": len(set(routes) & set(turns)),
            "decisions_memory": len(set(decisions) & set(turns)),
        },
    }


def expected_actions(limit=2):
    if type(limit) is not int or limit not in (0, 1, 2):
        raise ValueError("invalid_limit")
    key = "expected" if limit else "once"
    return {row["id"]: row[key] for row in _load(_DATA)["decision_cases"]}


def expected_sources(case, limit):
    if type(case) is not str or case not in expected_actions(limit):
        raise ValueError("invalid_case")
    required, _ = _annotations(case, limit)
    return sorted(alias for alias, _ in required.values())


def expected_usage(case, limit):
    """由冻结目录独立推导每次尝试及停止原因，不使用执行器返回的计数。"""
    actions = expected_actions(limit)
    if type(case) is not str or case not in actions:
        raise ValueError("invalid_case")
    # 快速查询单目标，双屏四项，追问与问候不检索。补查按缺失目标各调用一次。
    first = {"D06": 0, "S01": 0, "I01": 1, "I02": 2, "E01": 1, "E02": 1}.get(case, 4)
    extra = {"D03": 1, "D04": 1, "E02": 1, "V01": 4}.get(case, 0) if limit else 0
    tools = first + extra
    stop = actions[case]
    if stop == "unknown":
        stop = "no_progress" if extra else "round_limit"
    # 仅作当前冻结规划提示与协议余量的回归指纹，不能替代 Token 计费。
    units = {"I02": 3429, "V01": 3704}.get(case, 3698 if first == 4 else 0)
    return {
        "embedding": first, "hyde": extra, "hyde_model": extra, "encode": tools,
        "rerank": 0 if case in ("E01", "E02") else tools, "calls": int(first > 1),
        "budget_units": units, "rounds": int(extra > 0), "tools": tools, "stop": stop,
    }


@dataclass(frozen=True, repr=False)
class Execution:
    """单次隔离执行的瞬时观测，原始字段不进入报告。"""
    outcome: object
    run_ref: str
    retrieved: set[tuple[str, str, str]]
    clients: dict[str, int]
    calls: int
    units: int


# 独立标注当前受控目录，按槽位、方向和所需模式核对，不从被测评分器读取结论。
_ATTR = ("双路输出", "HDMI 与 VGA 同时输出", "VGA 输入", "HDMI 输入")
_PORTS = ("A1 有两个 USB-A 接口和一个 HDMI 接口。", "B2 有两个 USB-C 接口和一个 DP 接口。")
_HEAD = {
    "facts": "已核实的接口规格",
    "direct": "你好，可以问我设备接口和双屏接法。",
    "clarify": "请补充或确认扩展坞型号。",
    "failed": "本次查询未完成，请稍后重试。",
    "yes": "指定条件下可行。以下必要条件都有资料支持。",
    "no": "指定接法不可行。至少一个必要条件不满足。",
    "unknown": "资料不足，尚无法确认。",
    "conflict": "资料冲突，尚无法确认。请核对对应版本的手册。",
}


def _annotations(case, limit):
    """槽位对应原始输入顺序。缺资料只允许报告缺口，条件不符的原片无引用资格。"""
    required, gaps = {}, []
    if case in ("I01", "I02"):
        for i, text in enumerate(_PORTS[:1 if case == "I01" else 2], 1):
            required[f"g{i}", "supports"] = (f"port{i}", text)
    elif case == "E02":
        gaps.append("C1 的接口未找到适用依据。")
    elif case in B1 and case != "D06":
        dock = "D2" if case == "V01" else "D" + case[-1]
        mode = "1080p 120Hz" if case == "V01" else "1080p 75Hz"
        for i, item in enumerate(("H1", dock, "S1", "S2"), 1):
            attribute = _ATTR[i - 1]
            if case == "V01" or item == "D3" or (item == "D4" and not limit):
                gaps.append(f"{item} 的{attribute}（{mode}）未找到适用依据。")
                continue
            signs = ("supports", "refutes") if item == "D5" else (
                "refutes" if item in ("D1", "D4") else "supports",)
            for sign in signs:
                verb = "不支持" if sign == "refutes" else "支持"
                required[f"g{i}", sign] = (f"slot{i}_{sign}", f"{item} 在 {mode} 下{verb} {attribute}。")
    return required, gaps


def _evidence(execution, case, limit):
    result = execution.outcome
    remaining, lines = _annotations(case, limit)
    aliases = []
    for clip in result.citations:
        alias, text = remaining.pop((clip.goal, clip.polarity))
        item = text.partition(" ")[0]
        chunk = str(9007199254740993 + int(sha256((item + "\n" + text).encode()).hexdigest()[:12], 16))
        if (clip.semantic is not False or type(clip.start) is not int or type(clip.end) is not int
                or clip.chunk_id != chunk or (item, chunk, text) not in execution.retrieved
                or json.loads(clip.key) != [execution.run_ref, "local", "v3", "", chunk]
                or clip.digest != sha256(text.encode()).hexdigest()
                or (clip.text, clip.start, clip.end) != (text, 0, len(text))):
            raise ValueError("unverified_source")
        aliases.append(alias)
        lines.append(f"{text}〔{item} · 原片 {chunk}〕")
    title, *body = result.text.split("\n\n")
    if remaining or title != _HEAD[result.code] or sorted(body) != sorted(lines):
        raise ValueError("unverified_answer")
    return sorted(aliases)


_CLIENTS = ("embedding", "hyde", "hyde_model", "encode", "rerank")
_STOPS = frozenset(("facts", "no", "yes", "conflict", "failed", "clarify", "direct",
                    "round_limit", "no_progress"))


def _measure(row, observed, case, limit):
    result, clients = observed.outcome, observed.clients
    if type(result.code) is not str or result.code not in _HEAD or type(result.eligible) is not bool:
        raise ValueError("invalid_action")
    row.update(action=result.code, matched=result.code == case["expected"], eligible=result.eligible)
    if type(result.reason) is str and result.reason in _STOPS:
        row["stop"] = result.reason
    counts = {name: clients.get(name, 0) for name in _CLIENTS}
    counts.update(rounds=result.rounds, calls=clients.get("planner", 0), budget_units=observed.units)
    if any(type(v) is not int or not 0 <= v <= 2**31 - 1 for v in counts.values()):
        raise ValueError("invalid_counts")
    tools = counts["embedding"] + counts["hyde"]
    row.update(tools=tools, **counts)
    row["sources"] = _evidence(observed, case["id"], limit)
    row["verified"] = (
        result.code == case["expected" if limit else "once"]
        and not (set(clients) - {*_CLIENTS, "planner"})
        and type(result.attempts) is int and tools == result.attempts <= 12
        and type(observed.calls) is int and counts["calls"] == observed.calls <= 16
        and result.rounds <= limit and observed.units <= 65536
        and result.eligible == (result.code in ("yes", "no", "facts"))
        and all(row[k] == value for k, value in expected_usage(case["id"], limit).items())
    )
    if row["verified"]:
        row["missing"] = "service_failure" if result.code == "failed" else None


def benchmark(execute):
    """只向执行器交付问题与补查额度。逐题轮换执行次序，未观测到的用量保持缺失。"""
    rows = []
    for index, case in enumerate(_load(_DATA)["decision_cases"]):
        cid = case["id"]
        for offset in range(3):
            limit = (index + offset) % 3
            row = {
                "case": cid, "group": "B1" if cid in B1 else "control", "limit": limit,
                "expected": case["expected"], "action": "error", "matched": False,
                "verified": False, "eligible": False, "sources": [], "missing": "execution_error",
                **dict.fromkeys((*_CLIENTS, "tools", "rounds", "calls", "budget_units", "tokens", "cost", "stop")),
            }
            rows.append(row)
            start = perf_counter()
            try:
                observed = execute(case["question"], limit)
            except Exception:
                # 不记录客户端异常原文，不重复尝试，继续测量其余位置。
                continue
            finally:
                row["elapsed_ms"] = round((perf_counter() - start) * 1000, 3)
            row["missing"] = "invalid_result"
            try:
                _measure(row, observed, case, limit)
            except Exception:
                # 外部回执的属性访问也可能失败。保留本行且不采集异常正文。
                row["verified"] = False
    return rows
