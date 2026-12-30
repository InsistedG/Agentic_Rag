"""SPEC-154 · 在复核入口验证方向、引用和模型预算。"""
from hashlib import sha256
from types import SimpleNamespace

import pytest

from knowledge.services.constraint_review import BoundEvidence
from knowledge.processor.query_process.agent.grading import Grade,Citation,verdict
from knowledge.processor.query_process.agent.routing import Goal


def fixture(q, grouped, effects, *, omitted=False, extra=(), missing=False):
    calls = []
    def ask(task, data, schema):
        calls.append((task,data))
        if isinstance(effects,Exception):
            raise effects
        entries=[dict(id=r["id"],effect=v) for r,v in zip(data["review"],effects)]
        return schema.model_validate(dict(labels=tuple(entries)+tuple(extra)))

    run = SimpleNamespace(check=lambda: None)
    graph = SimpleNamespace(question=q,run=run,model=SimpleNamespace(ask=ask))
    grader = BoundEvidence(graph, None)
    grades,clips = [],[]
    for n,items in enumerate(grouped,1):
        goal = Goal(key=f"g{n}",item=f"设备{n}",attribute="手册 条件")
        group = tuple(Citation(goal=goal.key,key=f"src{n}{i}",chunk_id=f"{n}{i}",start=0,end=len(t),
                               text=t,digest=sha256(t.encode()).hexdigest(),polarity=pol,semantic=True)
                      for i,(t,pol) in enumerate(items,1))
        grades.append(Grade(goal=goal,citations=group))
        clips.extend(group)
    window = SimpleNamespace(omitted=omitted,clips=tuple(clips[1:] if missing else clips))
    original = tuple(grades)
    result = grader._assess(original,window,verdict(original))
    return original,result,calls,grader


@pytest.mark.parametrize("q,line,label,expected", [
    ("电流为4A时测量0.5分钟行吗？","在4A时测量时间不得超过25秒。","allow","refutes"),
    ("允许在4A档测量30秒吗？","在4A时测量时间不得超过25秒。","fact","refutes"),
    ("所有型号都支持指纹识别吗？","仅部分机型支持指纹识别。","allow","refutes"),
    ("是不是不能直接退出登录？","无法直接退出登录。","allow","refutes"),
    ("在飞行模式下可以联机吗？","在飞行模式下禁止联机。","fact","refutes"),
    ("带电时能更换硬盘吗？","请勿带电更换硬盘。","block","refutes"),
    ("能运行10秒吗？","运行时间上限为10秒。","allow","supports"),
    ("能运行10秒吗？","运行时间上限为10秒。","block","unknown"),
    ("能运行10秒吗？","运行时间上限为10秒。","fact","unknown"),
    ("可以在5A档测量10秒吗？","2A档测量时间最多30秒。","allow","unknown"),
    ("我这台能拍照吗？","仅部分型号支持拍照。","allow","unknown"),
    ("是不是开不了蓝牙？","可开启蓝牙。","unclear","unknown"),
    ("这台能录制吗？","禁止录制。","outside","unknown"),
    ("能否开灯？","允许开灯，禁止开灯。","allow","unknown"),
    ("标准模式可以录制视频吗？","专业模式允许录制视频。","allow","unknown"),
    ("如何启动同步？","点击启动同步。","fact","supports"),
])
def test_rule_arbitration(q,line,label,expected):
    """TEST-531 / SC-531 · 错误允许不可覆盖明确反证，单项符合仍需核验。"""
    original,(grades,approved,reason),calls,engine=fixture(q,[[(line,"supports")]],[label])
    assert len(calls)==1
    grade,=grades
    assert (grade.status if approved else "unknown")==expected
    if approved:
        c,=grade.citations
        assert {c.ref}==approved and c.text==line and c.digest==sha256(line.encode()).hexdigest()
        assert reason==("no" if expected=="refutes" else "yes")
        if expected=="refutes":
            assert original[0].citations[0].ref not in approved
    assert set(calls[0][1])=={"question","products","review"}
    assert calls[0][1]["review"]==[{"slot":1,"text":line,"id":11}]
    assert len(engine.audit)==1 and engine.audit[0]["model"]==label
    assert engine.audit[0]["final"]==expected
    assert not any(word in str(engine.audit) for word in (q,line,"设备1","src11"))


@pytest.mark.parametrize("labels, flags", [
    ([],{}),(["allow"],{"extra":[dict(id=11,effect="block")]}),([],{"extra":[dict(id=22,effect="allow")]}),
    (["allow"],{"missing":True}),(["allow"],{"omitted":True}),(ValueError("bad"),{}),
    (["outside"],{}),(["unclear"],{}),(["fact"],{}),
])
def test_missing_or_mismatched(labels,flags):
    """TEST-531 / SC-531 · 拒绝缺行、越槽、重复、截断和异常，不能自动重试。"""
    _,(_,approved,_),calls,_=fixture("能否允许播放？",[[("见手册。","supports")]],labels,**flags)
    assert not approved and len(calls)==(0 if flags.get("omitted") or flags.get("missing") else 1)


@pytest.mark.parametrize("votes,keep",[
    (["block","allow"],True),(["allow","allow"],False),(["outside","allow"],False),
    (["block","outside"],False),(["block","unclear"],False),(["block","block"],False)])
def test_conflict(votes,keep):
    """TEST-531 / SC-531 · 初选冲突永不片面确认。"""
    rows=[[("禁止启动录音。","refutes"),("允许启动录音。","supports")]]
    _,(revised,approved,reason),_,_=fixture("能否启动录音？",rows,votes)
    assert len(approved)==(2 if keep else 0) and reason=="conflict"
    assert revised[0].status=="conflict"


def test_opposite_slots():
    """TEST-531 / SC-531 · 两款相同文字使用不同条件，不能混合。"""
    q="第2款能运行41秒吗？第1款能运行20秒吗？"
    rows=[[("运行时间不得超过30秒。","supports")]]*2
    _,(grades,approved,reason),calls,engine=fixture(q,rows,["allow","allow"])
    assert [g.status for g in grades]==["supports","refutes"]
    assert reason=="no" and len(approved)==2 and len(calls)==1
    assert [a["rule"] for a in engine.audit]==["within","beyond"]


def test_bad_slots_do_not_dispatch():
    """TEST-531 / SC-531 · 槽位有歧义则禁止猜测。"""
    q="第一款能运行10秒吗？第一款最多运行多久？"
    rows=[[("运行时间不得超过30秒。","supports")]]*2
    _,(_,approved,_),calls,_=fixture(q,rows,["allow","allow"])
    assert not approved and not calls
