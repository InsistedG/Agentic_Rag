"""固定 20 题三组双轮的离线判据。永远不改变生产开关。"""
from decimal import Decimal
from hashlib import sha256
import json

from . import constraint_benchmark as b
from . import constraint_judge as cj
from . import decision_metrics as prior


def batch_hash(rows):
    return sha256("".join(json.dumps(row)+"\n" for row in rows).encode()).hexdigest()


def _trace(row, case):
    trace, width = row.get("trace"), len(case["items"])
    if row["action"] == "clarify":
        return trace == [] and not row["proof"] and row["calls"] == row["rounds"] == 0
    if not isinstance(trace, list) or len(trace) != width * (1 + row["rounds"]):
        return False
    for index, part in enumerate(trace):
        iteration, slot = divmod(index, width)
        last = iteration == row["rounds"]
        keys = ["ranked","owned","visible","selected"] + (["approved","published"] if last else [])
        if (not isinstance(part,dict) or set(part) != {"slot","iteration",*keys}
                or not prior._int(part["slot"]) or not prior._int(part["iteration"])
                or part["slot"] != slot+1 or part["iteration"] != iteration):
            return False
        for i, key in enumerate(keys):
            value = part[key]
            if (not isinstance(value,list) or len(value) != 2 or not prior._int(value[0])
                    or type(value[1]) is not bool or value[1] and (not value[0] or not case["gold"])
                    or i and value[1] and not part[keys[i-1]][1]):
                return False
            # 重排和归属数片，入模后数行，一个片可以有多行。
            if i and key != "visible" and value[0] > part[keys[i-1]][0]:
                return False
        if part["selected"][0] > 3 or (not part["owned"][0] and part["visible"][0]):
            return False
        if last:
            shown = [p for p in row["proof"] if p["slot"] == slot]
            if part["published"] != [len(shown), any(p["target"] for p in shown)]:
                return False
    return True


def _complete(row, case):
    if (row is None or not prior._complete(row, case)
            or any(t not in ("embedding","hyde","kg") for t in row["tools"])):
        return False
    matched = set()
    for proof in row["proof"]:
        if (set(proof) != {"slot","cid","start","end","digest","target","polarity"}
                or type(proof["target"]) is not bool or proof["polarity"] not in ("supports","refutes")):
            return False
        if proof["target"]:
            i = proof["slot"]
            if not case["gold"] or case["gold"][i] != proof["cid"]:
                return False
            if case["directions"][i] == proof["polarity"]:
                matched.add(i)
    return len(matched) == row["gold_hits"] and _trace(row, case)


def _summary(slots):
    checked = [(c,r,_complete(r,c)) for c,r in slots]
    data = prior._summary([(c,r if valid or r is None else dict(r,ok=False)) for c,r,valid in checked])
    data["incomplete"] = sum(not valid for _,_,valid in checked)
    data["restriction"] = sum(c["expected"] == "restriction" and valid and r["ok"]
                              for c,r,valid in checked)
    data["false_blocks"] = sum(c["expected"] != "restriction" and r is not None and r.get("action") == "restriction"
                               for c,r in slots)
    return data


def _compare(index, cases, method):
    lost, gained = [], []
    for n in (1,2):
        for case in cases:
            pos = n, case["id"]
            old = index.get((*pos,method),{}).get("ok")
            new = index.get((*pos,"semantic"),{}).get("ok")
            if type(old) is bool and type(new) is bool and old != new:
                (lost if old else gained).append(dict(id=case["id"],repeat=n))
    return dict(lost=lost, gained=gained)


def _paid(receipt, n):
    return (isinstance(receipt,dict) and "hit" in receipt and b.base._metered(receipt,n)
            and receipt["calls"] == n)


def _calibrated(controls):
    if (not isinstance(controls,dict) or controls.get("ragas") != "0.4.3"
            or controls.get("calibrated") is not True or not _paid(controls.get("billing"),18)):
        return False
    data = controls.get("controls")
    if (not isinstance(data,dict) or not isinstance(data.get("rows"),list) or len(data["rows"]) != 18
            or any(not prior._int(data.get(k)) or data[k] != 18 for k in ("expected","valid","correct"))):
        return False
    for row,(key,kind,expected) in zip(data["rows"],cj.positions(),strict=True):
        if (row != dict(id=key,kind=kind,expected=expected,verdict=expected,issue=None)
                or type(row["expected"]) is not int or type(row["verdict"]) is not int):
            return False
    return True


def _semantic(rows, controls, judge, blockers):
    calibrated = _calibrated(controls)
    data = judge if isinstance(judge,dict) else {}
    votes = data.get("results")
    positions = [r for r in rows if isinstance(r,dict) and r.get("id") in cj.TARGETS]
    valid = (calibrated and data.get("ragas") == "0.4.3" and data.get("model") == "deepseek-flash"
             and data.get("batch") == batch_hash(rows) and isinstance(votes,list)
             and len(votes) == len(positions) == 48)
    counts = {m:dict(expected=16,valid=0,empty=0,supported=0) for m in cj.METHODS}
    for row, vote in zip(positions, votes if isinstance(votes,list) else ()):
        method = row.get("method")
        if (method not in cj.METHODS or not isinstance(vote, dict)
                or set(vote) != {"id","method","repeat","verdict","issue"}
                or any(row.get(k) != vote[k] for k in ("id","method","repeat"))
                or type(vote["repeat"]) is not int or not prior._int(vote["verdict"],1)):
            valid = False
            continue
        empty = row.get("proof") == [] and row.get("failed") is False and row.get("tool_error") is False
        if (empty and (vote["issue"] != "no_evidence" or vote["verdict"] != 0)
                or not empty and (vote["issue"] is not None or not row.get("proof"))):
            valid = False
            continue
        counts[method]["valid"] += 1
        counts[method]["empty"] += empty
        counts[method]["supported"] += vote["verdict"]
    required = 48 - sum(s["empty"] for s in counts.values())
    if not valid or not _paid(data.get("billing"),required) or any(s["valid"]!=16 for s in counts.values()):
        blockers.append("judge_incomplete")
    elif any(counts["semantic"]["supported"] < s["supported"] for s in counts.values()):
        blockers.append("semantic_regression")
    return dict(calibrated=calibrated,methods=counts)


def evaluate(rows, controls, judge):
    cases = b.load_cases()
    expected = [(n,c["id"],m) for c,m,n in b.schedule(cases,2)]
    index = {}
    for row in rows:
        if not isinstance(row, dict) or type(row.get("repeat")) is not int:
            continue
        key = row["repeat"], row.get("id"), row.get("method")
        if key in expected:
            index.setdefault(key, row)
    blockers = [] if len(rows)==len(expected) and list(index)==expected else ["pair_mismatch"]
    methods = {}
    for method in cj.METHODS:
        split = {str(n):[(c,index.get((n,c["id"],method))) for c in cases] for n in (1,2)}
        methods[method] = _summary(split["1"]+split["2"])
        methods[method]["repeats"] = {n:_summary(group) for n,group in split.items()}
    paired = {m:_compare(index,cases,m) for m in ("agent","candidate")}
    old, new = methods["agent"], methods["semantic"]
    if any(s["incomplete"] for s in methods.values()):
        blockers.append("incomplete_or_error")
    if any(p["lost"] for p in paired.values()):
        blockers.append("regression")
    if any(s["correct"] < 18 for s in new["repeats"].values()):
        blockers.append("quality")
    if new["restriction"] != 12 or new["false_blocks"]:
        blockers.append("direction")
    if new["correct"] <= old["correct"] or any(new["groups"]["dual"] < methods[m]["groups"]["dual"] for m in paired):
        blockers.append("coverage")
    if not old["calls"] or new["calls"] is None or 100*new["calls"] > 95*old["calls"]:
        blockers.append("calls")
    for key, name in (("input","input"),("usd","cost")):
        if None in (old[key],new[key]) or new[key]>old[key]:
            blockers.append(name)
    a, z = old["terminal"]["p95"], new["terminal"]["p95"]
    if None in (a,z) or Decimal(str(z))*100 > Decimal(str(a))*105:
        blockers.append("p95")
    semantic = _semantic(rows,controls,judge,blockers)
    return dict(methods=methods, paired=paired, semantic=semantic, blockers=blockers,
                recommend=not blockers, release=False)
