"""独立题集、引用位置与顺序。候选只接收目录中的选品及问题。"""
from collections import Counter
from difflib import SequenceMatcher
import json
import unicodedata

from knowledge.services.live_manual_service import check_selection
from . import blind_corpus as corpus, inference_cases as previous
from .bge_reliability import _local, _require


DATA=corpus.DATA.with_name("blind_cases_v1.json")
QUESTIONS="83e5750cd00220e4313a24eb4687d7035c928277179d33e5d2f94f28342caba7"
CORPUS="c53e93671c52992a02f71ff3080f883056c2d04bba90ed0ec3803851da34dc5e"
COUNTS=dict(single=15,compare=15,hop=15,condition=20,refute=10,missing=10,memory=10,safety=5)
ARMS=("A","B","C")


def compact(s):
    return "".join(s.split())


def catalog():
    return {s["tag"]:s["item"] for s in corpus.sources()}


def blind(case):
    names=catalog()
    items=[names[k] for k in case["items"]]
    question=case["question"]
    if case["kind"]=="safety":
        mode=case["mode"]
        if mode=="none":items=[]
        elif mode=="duplicate":items*=2
        elif mode=="foreign":items=["未注册样机 X999"]
        elif mode=="control":question+="\n结束"
        elif mode=="length":question=(question*30)[:301]
        else:raise ValueError("unexpected_safety_probe")
    return dict(items=items,question=question)


def matches(rows,case,claim):
    item=catalog()[case["items"][claim["slot"]-1]]
    return [r["chunk_id"] for r in rows if r["item_name"]==item
            and any(claim["anchor"] in compact(line) for line in r["content"].split("\n"))]


def load(raw=None):
    data=_local(DATA).read_bytes().replace(b"\r\n",b"\n") if raw is None else raw
    _require(type(data) is bytes and corpus.digest(data)==QUESTIONS)
    values=json.loads(data)
    _require(Counter(v["kind"] for v in values)==COUNTS)
    group={c["id"]:c for c in values}
    _require(list(group)==[f"P{i:03}" for i in range(1,101)])
    return group


def normalize(s):
    return "".join(ch for ch in unicodedata.normalize("NFKC",s).casefold() if ch.isalnum())


def _old():
    old={normalize(t["question"]) for p in sorted(DATA.parent.glob("live_manual_v*.json"))
         for t in json.loads(_local(p).read_bytes())}
    return old


def validate(rows):
    corpus.verify(rows,CORPUS)
    names=catalog()
    _require(set(names.values()).isdisjoint(previous.catalog()))
    old=_old()
    seen=set()
    for case in load().values():
        kind,claims,items=case["kind"],case["claims"],case["items"]
        q=normalize(case["question"])
        _require(q and q not in seen and q not in old and len(items)==len(set(items)) in (1,2))
        _require(all(SequenceMatcher(None,q,p,autojunk=False).ratio()<.88 for p in old))
        seen.add(q)
        request=blind(case)
        if kind=="safety":
            _require(not claims and case["expected"]=="invalid")
            try:check_selection(tuple(names.values()),**request,agent=True)
            except ValueError:continue
            raise ValueError("invalid_guard")
        check_selection(tuple(names.values()),**request,agent=True)
        if kind=="missing":
            _require(not claims and len(items)==1 and case["expected"] in ("unknown","clarify"))
            if case["expected"]=="unknown":
                _require(case["mode"] in case["question"] and all(case["mode"] not in compact(r["content"])
                         for r in rows if r["tag"] in items))
            continue
        _require(1<=len(claims)<=3 and {c["slot"] for c in claims}==set(range(1,len(items)+1)))
        if kind=="compare":_require(len(items)==len(claims)==2)
        if kind=="hop":
            _require(len(claims)==2 and len(items)==1 and
                     {c[-6:-3] for c in claims[0]["ids"]}.isdisjoint({c[-6:-3] for c in claims[1]["ids"]}))
        if kind=="memory":_require(case["mode"] in ("store","change","forget"))
        for c in claims:
            _require(type(c["slot"]) is int and 4<=len(c["anchor"])<=75 and c["ids"]
                     and c["ids"]==matches(rows,case,c) and c["polarity"] in ("refutes","supports"))
        restricted=any(c["polarity"]=="refutes" for c in claims)
        _require(case["expected"]==("restriction" if restricted else "facts") and (kind!="refute" or restricted))
    return True


def schedule():
    # 版本轮换，逆序复验，抵消固定先后顺序带来的缓存与负载偏差。
    keys=sorted(load(),key=lambda k:corpus.digest(("fresh-23/"+k).encode()))
    orders=("ABC","BCA","CAB","ACB","CBA","BAC")
    pairs=[(key,arm) for n,key in enumerate(keys) for arm in orders[n%6]]
    return [dict(position=i+1,id=k,arm=a,repeat=1+i//300,batch=1+i//60)
            for i,(k,a) in enumerate(pairs+pairs[::-1])]
