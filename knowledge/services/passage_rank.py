"""仅在原片之外补充局部排序信号。原文、图证据与最终引文始终保留原始定位。"""
from dataclasses import dataclass
from hashlib import sha256
import math
import re
import unicodedata

from knowledge.processor.query_process.agent.grading import applicable_manual
from knowledge.processor.query_process.retrieval.evidence import source_key
from . import clause_policy
from .constraint_values import _normalize
from .live_manual_service import _focus_terms, private_agent_text


_CODE = re.compile(r"[a-z0-9]+(?:[-_.+][a-z0-9]+)*")


@dataclass(frozen=True)
class Passage:
    text: str
    start: int
    end: int


def _codes(text):
    return {t for t in _CODE.findall(text) if len(t)>1 and (not t.isdecimal() or len(t)>=3)}


def choose(question,content):
    """按明确技术词和连续中文词匹配整行。匹配副本可以归一化，结果仍为同一段原文。"""
    if (type(question) is not str or not 1<=len(question)<=80 or not question.isprintable()
            or type(content) is not str or not 5<=len(content)<=65536 or private_agent_text(question)
            or clause_policy._COMMAND.search(question) or clause_policy._COMMAND.search(_normalize(question))):
        return None
    codes = _codes(unicodedata.normalize("NFKC",question).casefold())
    phrases,_ = _focus_terms(question)
    if not codes and not phrases:
        return None
    best, chosen = -1,None
    # splitlines 会把换页和记录分隔符也解释成新行，可能切掉同一行前半段的否定。
    for line in re.finditer(r"[^\r\n]+",content):
        raw = line.group()
        start = line.start() + len(raw)-len(raw.lstrip(" \t"))
        text = raw.strip(" \t")
        if (not 5<=len(text)<=320 or not text.isprintable() or text.startswith(("#","<"))
                or "![" in text or "](" in text or clause_policy._COMMAND.search(text)
                or not clause_policy.trusted(text)):
            continue
        normalized = unicodedata.normalize("NFKC",text).casefold()
        if codes and not codes.issubset(_codes(normalized)):
            continue
        weight = sum(phrase in normalized for phrase in phrases)
        if (codes or weight) and weight>best:
            chosen = Passage(text,start,start+len(text))
            best = weight
    return chosen


@dataclass(frozen=True)
class Promotion:
    selected: tuple[str,...]
    action: str
    owned: frozenset[str]
    passages: dict[str,Passage]


def _require(ok):
    if not ok:
        raise ValueError("invalid_passage_scope")


def _sources(run,goal,task,pool,table,capacity):
    """只有当前任务、本轮命中、原始摘要相符的融合片段才能进入附加重排。"""
    request = run.request
    _require(type(capacity) is int and 1<=capacity<=12 and pool.run_ref==request.run_ref
             and not pool.conflicts and not pool.missing_snapshot and type(table) is dict
             and table.get("reason")==""
             and type(table.get("fused")) is list and 1<=len(table["fused"])<=16
             and type(table.get("selected")) is list and 1<=len(table["selected"])<=capacity
             and all(type(k) is str for k in table["selected"]))
    hits = [h for h in pool.hits if h.task==task]
    index = {h.key:h for h in hits}
    _require(len(index)==len(hits)==len({h.rank for h in hits}))
    sources = {}
    for entry in table["fused"]:
        _require(type(entry) is dict and type(entry.get("key")) is str)
        key = entry.get("key")
        _require(key in pool.evidence and key in index and key not in sources)
        doc,hit = pool.evidence[key],index[key]
        contributions = entry.get("contributions",{})
        _require(type(contributions) is dict and set(contributions)=={"embedding"})
        part = contributions["embedding"]
        score = entry.get("rrf_score")
        _require(type(part) is dict and type(part.get("rank")) is int and part["rank"]==hit.rank
                 and type(score) in (int,float) and 0<=score<=3.4e38
                 and type(part.get("score")) in (int,float) and part["score"]==score)
        _require(applicable_manual(doc,goal,request,run.manual_versions.get(goal.item,""))
                 and source_key(request.run_ref,doc)==key and hit.round==1 and hit.channel=="embedding"
                 and 1<=hit.rank<=16 and hit.digest==sha256(doc.content.encode()).hexdigest())
        sources[key]=doc
    _require(len(set(table["selected"]))==len(table["selected"]) and set(table["selected"])<=sources.keys())
    return sources


def _scores(pairs):
    from knowledge.tools.reranker_utils import get_reranker_model
    model=get_reranker_model()
    if model is None:
        raise RuntimeError("reranker_unavailable")
    scores=model.compute_score(pairs)
    if (type(scores) is not list or len(scores)!=len(pairs)
            or any(type(v) not in (int,float) or abs(v)>3.4e38 or not math.isfinite(v) for v in scores)):
        raise RuntimeError("invalid_reranker_scores")
    return scores


def promote(run,goal,task,question,pool,table,*,confirm):
    """一份融合表追加至多一次归属确认和一次本地打分。满额时只替换明确未归属的原片。"""
    run.check()
    capacity=run.authority.registry.config.rerank_max_top_k
    docs=_sources(run,goal,task,pool,table,capacity)
    prior=tuple(table["selected"])
    if not any(len(d.content)>400 for d in docs.values()):
        return Promotion(prior,"short",frozenset(),{})
    locations={key:(d.item_name,d.chunk_id) for key,d in docs.items()}
    try:
        confirmed=run.call(confirm,list(locations.values()))
    except TimeoutError:
        raise
    except Exception:
        run.check()
        raise RuntimeError("passage_ownership_unavailable") from None
    _require(type(confirmed) in (set,frozenset) and confirmed<=set(locations.values()))
    owned=frozenset(k for k,v in locations.items() if v in confirmed)
    passages={key:p for key,d in docs.items() if key in owned and (p:=choose(question,d.content))}
    run.check()
    if not passages:
        return Promotion(prior,"empty",owned,{})
    try:
        scores=run.call(_scores,[[question,p.text] for p in passages.values()])
    except TimeoutError:
        raise
    except Exception:
        run.check()
        raise RuntimeError("passage_rerank_unavailable") from None
    high=max(scores)
    if scores.count(high)>1:
        return Promotion(prior,"tie",owned,passages)
    winner=tuple(passages)[scores.index(high)]
    if winner in prior:
        rest=tuple(key for key in prior if key!=winner)
        action="kept" if winner==prior[0] else "promoted"
    else:
        rest=prior
        if len(prior)==capacity:
            removed=next((key for key in reversed(prior) if key not in owned),None)
            if removed is None:
                return Promotion(prior,"full",owned,passages)
            rest=tuple(key for key in prior if key!=removed)
        action="restored"
    return Promotion((winner,*rest),action,owned,passages)
