"""Phase 16 · 封存回放与只变一张模型票的离线反例。"""
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path

from . import field_replay as replay
from .clause_report import write


def _simulations(item,question,row):
    original = [a["model"] for a in row["audit"]]
    options = []
    for idx in range(len(original)):
        current = {}
        for prior in ("supports","refutes"):
            outcomes = {}
            for label in ("allow","block","fact","outside","unclear"):
                votes = original.copy()
                votes[idx] = label
                old,new = (replay.review(question,item["lines"],votes,mode=m,prior=prior) for m in ("clause","field"))
                if old["request"]!=new["request"] or new["request"]!=row["request"]:
                    raise ValueError("changed_prompt")
                outcomes[label] = [old["observed"],new["observed"],new["audit"][idx]["check"]]
            current[prior] = outcomes
        options.append(current)
    return options


def snapshot():
    record = replay.load()
    raw = replay.PROBE._local(replay.RESULT).read_bytes().replace(b"\r\n",b"\n")
    if sha256(raw).hexdigest()!=replay.pins.OUTPUT or not replay.source._equal(record,json.loads(raw)):
        raise ValueError("changed_replay")
    cases = replay.cases.controls()
    simulations = {}
    for pos,row in enumerate(record["rows"]):
        item = cases[pos//2]
        q = item["tests"][pos%2]
        if item["id"]+"AB"[pos%2]!=row["id"] or q["expected"]!=row["target"]:
            raise ValueError("wrong_question")
        simulations[row["id"]] = _simulations(item,q["question"],row)
    return dict(record=record,cases=cases,simulations=simulations,checksum=replay.pins.OUTPUT)


def render(data):
    view = Path(__file__).with_name("field_view.html").read_text("utf8")
    script = Path(__file__).with_name("field_view.js").read_text("utf8")
    style = view.split("<style>")[1].split("</style>")[0]
    for key,source in (("%%STYLE%%",style),("%%TOKEN%%",script)):
        view = view.replace(key,b64encode(sha256(source.encode()).digest()).decode())
    packet = json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(",",":"))
    packet = packet.translate({ord(c):"\\u%04x"%ord(c) for c in "&<>\u2028\u2029"})
    return view.replace("%%SCRIPT%%",script).replace("%%DATA%%",packet)


if __name__=="__main__":
    print(write(replay.ROOT/"index.html",render(snapshot())))
