"""SPEC-152 · 无回执保护，所有网络部分以模拟传输代替。"""
import asyncio
from datetime import datetime, timedelta, timezone
import json
from types import SimpleNamespace

import httpx
import pytest

from knowledge.test import live_phase12_probe as probe

pytestmark = pytest.mark.usefixtures("isolated")


def install(monkeypatch, statuses):
    from knowledge.api import live_manual
    service = SimpleNamespace(catalog=("样机",))
    monkeypatch.setattr(live_manual,"connect",lambda *_:service)
    monkeypatch.setattr(probe,"read",lambda *_:{})
    digest=probe.bench.base.digest
    monkeypatch.setattr(probe.bench.base,"digest",lambda v:
                        "4f1ffa92d19d984192b3ebba0b4b2c86c88663e6d472fda98e6a151d909268d1"
                        if v==["样机"] else digest(v))
    monkeypatch.setattr(probe.legacy.Meter,"attach",lambda *_:None)
    executed=[]
    def measure(svc,case,method,repeat,docs,meter):
        i=len(executed)
        status=statuses[i] if i<len(statuses) else "empty"
        if status!="clarify":
            meter.start(None)
        executed.append(status)
        return dict(id=case["id"], method=method, repeat=repeat, source_errors=0,
                    calls=int(status!="clarify"),usd=None if status=="empty" else 0 if status=="clarify" else .01,
                    action="failed" if status=="empty" else "facts")
    monkeypatch.setattr(probe,"measure",measure)
    return executed


@pytest.mark.parametrize("statuses,n",[
    (["empty","empty"],2),(["empty","clarify","empty"],3),(["empty","ok","empty","empty"],4),
])
def test_unbilled_stops_dispatch(monkeypatch,tmp_path,statuses,n):
    """TEST-515 / SC-515 · 两次缺回执停止，不以无调用澄清当成上游恢复。"""
    executed=install(monkeypatch,statuses)
    from knowledge.evaluation import constraint_judge as scoring
    monkeypatch.setattr(scoring,"ROOT",tmp_path)
    output=tmp_path/"dev"
    probe.run(SimpleNamespace(config=None,development=True,output=output))
    assert len(executed)==n
    records=[json.loads(s) for s in (output/"rows.jsonl").read_text().splitlines()]
    assert len(records)==n and records[-1]["usd"] is None
    meta=json.loads((output/"manifest.json").read_bytes())
    assert meta["positions"]==n and meta["complete"] is False
    assert meta["stop"]=="missing_receipts" and meta["expected"]==30


def test_gate_before_load(monkeypatch,tmp_path):
    """TEST-515 / SC-515 · 复验未通过推理探针前不能装载模型、开结果目录或派发。"""
    executed=install(monkeypatch,["ok"]*120)
    output=tmp_path/"replica"
    with pytest.raises(ValueError,match="replica"):
        probe.run(SimpleNamespace(config=None,development=False,replica=True,output=output))
    assert not executed and not output.exists()


def test_reserve_for_next(monkeypatch,tmp_path):
    """TEST-515 / SC-515 · 连同首轮已消耗的预算预留整次调用，余量不足提前中止。"""
    executed=install(monkeypatch,["ok"]*120)
    output=tmp_path/"replica"
    monkeypatch.setattr(probe,"replica_limit",lambda path:12,raising=False)
    probe.run(SimpleNamespace(config=None,development=False,replica=True,output=output))
    assert len(executed)==1
    meta=json.loads((output/"manifest.json").read_bytes())
    assert meta["positions"]==1 and meta["expected"]==120 and meta["stop"]=="insufficient_reserve"
    assert meta["complete"] is False


@pytest.mark.parametrize("fault",["redirect","empty","receipt","body","late","type","timeout","wrong","reason","rate"])
def test_health_probe(fault):
    """TEST-515 / SC-515 · 不能把成功响应头、超时、假账单或截断当作健康。"""
    attempts=[]
    async def dispatch(request):
        attempts.append(str(request.url.host))
        if fault=="timeout":
            raise httpx.ReadTimeout("PRIVATE")
        if fault=="late":
            await asyncio.sleep(.12)
        if fault=="redirect":
            return httpx.Response(307,headers={"Location":"https://example.invalid/"})
        if fault=="rate":
            return httpx.Response(429,text="PRIVATE")
        if fault=="empty":
            return httpx.Response(200)
        usage=dict(prompt_tokens=30,completion_tokens=4,total_tokens=34,
                   prompt_cache_hit_tokens=0,prompt_cache_miss_tokens=30)
        if fault=="receipt":
            usage["total_tokens"]=True
        body={"ready":True}
        if fault=="wrong":
            body["x"]=None
        if fault=="type":
            body["ready"]=1
        part=dict(index=0,finish_reason="length" if fault=="reason" else "stop",
                  message=dict(role="assistant",content="PRIVATE" if fault=="body" else json.dumps(body)))
        return httpx.Response(200,json=dict(usage=usage,choices=[part]))
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(dispatch),follow_redirects=True) as client:
            from knowledge.test import live_phase12_health as health
            return await health.check(client,timeout=.05)
    result=asyncio.run(run())
    assert not result["ready"] and len(result["checks"])==1
    assert attempts==["api.deepseek.com"] and "PRIVATE" not in str(result)


def healthy(second='{"ready": true}'):
    from knowledge.test import live_phase12_health as health
    from httpx import Response
    sent=[]
    def dispatch(request):
        sent.append(json.loads(request.content))
        message=dict(role="assistant",content=second if len(sent)>1 else '{"ready":true}')
        part=dict(index=0,finish_reason="stop",message=message)
        usage=dict(prompt_tokens=27,completion_tokens=6,total_tokens=33,
                   prompt_cache_hit_tokens=0,prompt_cache_miss_tokens=27)
        return Response(200,json=dict(choices=[part],usage=usage))
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(dispatch)) as client:
            return await health.check(client)
    data=asyncio.run(run())
    assert len(sent)==2 and sent[0]==sent[1] and sent[0]["model"]=="deepseek-flash"
    assert sent[0]["thinking"]=={"type":"disabled"} and sent[0]["response_format"]=={"type":"json_object"}
    assert all(r["billing"]["input"]==27 and r["billing"]["calls"]==1 for r in data["checks"])
    return data


@pytest.mark.parametrize("second",['{"ready":1}', '{"ready":false,"ready":true}', 'PRIVATE', '{}'])
def test_second_must_pass(second):
    """TEST-515 / SC-515 · 正文无效时保留有效计量，不泄露回复。"""
    data=healthy(second)
    assert data["ready"] is False and "PRIVATE" not in str(data)


def test_missing_credential(monkeypatch,tmp_path):
    """TEST-515 / SC-515 · 空凭据不能占用席位或访问网络。"""
    from knowledge.test import live_phase12_health as health
    monkeypatch.setenv("DEEPSEEK_API_KEY","  ")
    with pytest.raises(ValueError,match="credential"):
        health.run()
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("fault",["ok","stale","future","one","bool","time","model","price","bad","duplicate",
                                   "alias","old","wrong_hash","over","missing_time","partial","newer"])
def test_recheck_guard(fault,tmp_path,monkeypatch):
    """TEST-515 / SC-515 · 仅用刚完成的双成功预检，预留累计预算，拒绝更换来源或目的地。"""
    from knowledge.evaluation import constraint_judge as scoring
    from knowledge.test import live_phase12_judge as current
    from shutil import copytree
    copytree(scoring.ROOT/"holdout",tmp_path/"holdout")
    monkeypatch.setattr(scoring,"ROOT",tmp_path)
    data=healthy()
    assert data["ready"] is True
    out=tmp_path/"replica"
    gate=tmp_path/"health/001.json"
    gate.parent.mkdir()
    checks=data["checks"]
    if fault in ("stale","future"):
        for item in checks:
            item["end"]=(datetime.now(timezone.utc)+timedelta(minutes=-25 if fault=="stale" else 1)).isoformat()
    if fault=="one":
        checks.pop()
    if fault=="time":
        checks[0]["ms"]=14001
    if fault=="missing_time":
        del checks[0]["end"]
    if fault=="model":
        data["model"]="other"
    if fault=="bool":
        data["ready"]=1
    if fault=="price":
        checks[0]["billing"]["usd"]=0
    if fault=="bad":
        checks[1]["issue"]="timeout"
    if fault=="duplicate":
        out.mkdir()
    if fault=="alias":
        out=tmp_path/"replica2"
    if fault=="old":
        (tmp_path/"holdout/rows.jsonl").write_bytes(b"")
    if fault=="wrong_hash":
        monkeypatch.setattr(current,"FROZEN","0"*64)
    if fault=="over":
        for n in range(2,252):
            (gate.parent/f"{n:03}.json").write_text(json.dumps(data))
    if fault=="newer":
        (gate.parent/"002.json").write_text(json.dumps({"ready":False}))
    gate.write_text("{" if fault=="partial" else json.dumps(data),"utf8")
    if fault=="ok":
        assert probe.replica_limit(out)==1332
    else:
        with pytest.raises(ValueError,match="replica"):
            probe.replica_limit(out)


@pytest.mark.parametrize("fault",["valid","stage","hash","partial","stopped","budget","over","source","copied","swapped","bool"])
def test_judge_replica_identity(monkeypatch,tmp_path,fault):
    """TEST-515 / SC-515 · 复验独立绑定，冻结前、错位、来源异常或超预算时不评分。"""
    from hashlib import sha256
    from knowledge.test import live_phase12_judge as current
    from knowledge.evaluation import constraint_judge as scoring
    from shutil import copytree
    copytree(scoring.ROOT/"holdout",tmp_path/"holdout")
    monkeypatch.setattr(scoring,"ROOT",tmp_path)
    initial=current.frozen(tmp_path/"holdout")
    rows=[dict(r,ms=r["ms"]+1) for r in initial]
    meta=json.loads((tmp_path/"holdout/manifest.json").read_bytes())
    meta.update(stage="replica",expected=120,limit=1332,previous_calls=108,stop=None)
    if fault=="stage":
        meta.update(stage="holdout")
    if fault=="partial":
        meta.update(complete=False)
    if fault=="stopped":
        meta.update(stop="missing_receipts")
    if fault=="budget":
        meta.update(limit=1440)
    if fault=="source":
        rows[0]["source_errors"]=1
    if fault=="over":
        for row in rows:
            row["calls"]=12
    if fault=="copied":
        rows=initial
    if fault=="swapped":
        rows[0],rows[1]=rows[1],rows[0]
    if fault=="bool":
        rows[0]["calls"]=True
    data="".join(json.dumps(r)+"\n" for r in rows).encode()
    meta.update(sha256=sha256(data).hexdigest())
    folder=tmp_path/"replica"
    folder.mkdir()
    (folder/"rows.jsonl").write_bytes(data)
    (folder/"manifest.json").write_text(json.dumps(meta))
    monkeypatch.setattr(current,"REPLICA",None if fault=="hash" else meta["sha256"],raising=False)
    if fault=="valid":
        assert current.frozen(folder,replica=True)==rows
        assert current.frozen(tmp_path/"holdout")==initial
    else:
        with pytest.raises(ValueError):
            current.frozen(folder,replica=True)


@pytest.mark.parametrize("events,expected",[("xxoo",2),("xoxxx",4),("mmox",2),("oooo",4)])
def test_judge_circuit(monkeypatch,events,expected):
    """TEST-515 / SC-515 · 复验裁判也不能在连续缺失有效回执后继续付费派发。"""
    from knowledge.test import live_phase12_judge as current
    sent=[]
    def invoke(http,text):
        event=events[len(sent)]
        sent.append(event)
        if event=="x":
            raise TimeoutError()
        usage=dict(prompt_tokens=28,completion_tokens=4,total_tokens=32,prompt_cache_hit_tokens=0,
                   prompt_cache_miss_tokens=28)
        return {"choices":[{"finish_reason":"stop","message":{"content":"OK"}}],
                "usage":usage if event=="o" else {}}
    monkeypatch.setattr(current,"invoke",invoke)
    with current.client(48) as client:
        for _ in events:
            try:
                client.ask("x")
            except (ValueError,TimeoutError):
                pass
        assert len(client.receipts)==len(sent)==expected


@pytest.mark.parametrize("stage",["holdout","development","controls","judge","replica_judge"])
def test_cli_destination(stage,tmp_path,monkeypatch):
    """TEST-515 / SC-515 · 不得绕开唯一结果目录重跑一个付费批次。"""
    from knowledge.test import live_phase12_judge as current
    executed=install(monkeypatch,["ok"]*120)
    out=tmp_path/"other"
    monkeypatch.setattr(current.old,"corpus",lambda *_:{})
    with pytest.raises(ValueError,match="destination"):
        if stage in ("development","holdout"):
            probe.run(SimpleNamespace(config=None,development=stage=="development",replica=False,
                                      run_paid_live=True,output=out))
        elif stage=="controls":
            current.run_controls(None,out)
        else:
            current.run_judge(None,out,replica=stage=="replica_judge")
    assert not out.exists() and not executed
