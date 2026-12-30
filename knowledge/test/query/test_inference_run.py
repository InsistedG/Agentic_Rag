"""SPEC-153 · 真实模型出站前预留，本地故障和无回执不混账。"""
import json
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from knowledge.evaluation.inference_run import Book, CHECKS, health, valid
from knowledge.test.query.test_live_transport import BILL, URL, attempt, client, packet


def test_dispatch_budget(monkeypatch, isolated):
    """TEST-521 / SC-521 · 一笔额度下，第二次调用即使没有 SDK 重试也须拦截。"""
    seen = []
    with client(monkeypatch, lambda req: seen.append(1) or httpx.Response(200, content=packet())) as (_, http):
        available = iter([True, False])
        http._transport.admit = lambda: next(available)
        assert attempt(http).is_success
        assert attempt(http) is None
        assert len(seen) == 1
        assert http._transport.events[-1]["outcome"] == "budget_blocked"
        assert not http._transport.events[-1]["sent"]


def test_callback_crash(monkeypatch, isolated):
    """TEST-521 / SC-521 · 预留失败，不能继续派发。"""
    seen = []
    with client(monkeypatch, lambda req: seen.append(1) or httpx.Response(200, content=packet())) as (_, http):
        http._transport.admit = lambda: 1/0
        assert attempt(http) is None and not seen
        assert http._transport.events[-1]["outcome"] == "budget_blocked"


def test_short_probes_do_not_qualify(monkeypatch, isolated):
    """TEST-521 / SC-521 · 原来两个短回包可放行，必须拦住长资料或对照均未验证的组。"""
    with client(monkeypatch, lambda req: httpx.Response(200, content=packet())) as (model, _):
        check = health(model)
        assert check["ready"] is False


def test_only_two_is_not_ready(isolated):
    """TEST-521 / SC-521 · 旧格式两次短输出有效，必须拒绝用作第三方预检凭证。"""
    from knowledge.evaluation.live_benchmark import billing
    stamp = datetime.now(timezone.utc).isoformat()
    row = dict(start=stamp,end=stamp,ms=1,issue=None,billing=billing([BILL]))
    report = dict(model="deepseek-flash",ready=True,checks=[row,row])
    assert not valid(report)


def test_sequence(monkeypatch, isolated):
    """TEST-521 / SC-521 · 三次负载必须依次返回预期内容，不能接受空白计费或陈旧回包。"""
    prompts = []
    def serve(req):
        prompts.append(json.loads(req.content)["messages"][0]["content"])
        return httpx.Response(200, content=packet(json.dumps(CHECKS[len(prompts)-1][2])))
    with client(monkeypatch, serve) as (model, _):
        group = health(model)
    assert valid(group) and len(prompts) == 3 and len(prompts[1]) > 2000
    assert not valid(group, now=datetime.now(timezone.utc)+timedelta(seconds=306))
    assert not valid(group, now=datetime.now(timezone.utc)-timedelta(seconds=1))
    assert not valid({**group, "checks":group["checks"][::-1]})
    for key, val in [("sent",1),("status",201),("ms",14000.1),("ms",float("nan")),
                     ("head_ms",-1),("usage",None),("start","bad"),("outcome","no_usage")]:
        changed = json.loads(json.dumps(group))
        changed["checks"][0]["events"][0][key] = val
        assert not valid(changed)


@pytest.mark.parametrize("bad", [0,1,2])
def test_no_usage_not_ready(monkeypatch, isolated, bad):
    """TEST-521 / SC-521 · 预检首个缺失立即终止。"""
    responses = iter([packet(json.dumps(r[2]),usage=None if i==bad else BILL) for i,r in enumerate(CHECKS)])
    with client(monkeypatch, lambda _: httpx.Response(200, content=next(responses))) as (model, _):
        group = health(model)
    assert not valid(group) and len(group["checks"]) == bad+1


def test_missing_receipt_pause(monkeypatch, isolated):
    """TEST-521 / SC-521 · 同一问答出现两次完整回答缺用量，也要阻止第三次派发。"""
    seen = []
    def incomplete(_):
        seen.append(1)
        return httpx.Response(200, content=packet(usage=None))
    with client(monkeypatch, incomplete) as (model,http), Book(model, 12) as book:
        book.begin(12)
        assert attempt(http) and attempt(http)
        assert attempt(http) is None
        events = book.finish()
        assert len(seen) == 2 and book.sent == 2 and book.records == [None,None]
        assert book.pause and not book.halt and events[-1]["sent"] is False
        with pytest.raises(ValueError):
            book.begin(1)


def test_reservation(monkeypatch, isolated):
    """TEST-521 / SC-521 · 先预留足额，付费失败与只读澄清分开。"""
    with client(monkeypatch, lambda _: httpx.Response(200, content=packet())) as (model,http), Book(model,12) as book:
        book.begin(12)
        with pytest.raises(ValueError):
            book.begin(1)
        assert not book.finish() and book.sent == 0
        book.begin(1)
        assert attempt(http).is_success
        book.finish()
        with pytest.raises(ValueError):
            book.begin(12)
        assert book.sent == 1 and book.records == [BILL]


@pytest.mark.parametrize("code", [401,402,403,301])
def test_immediate_stop(monkeypatch, isolated, code):
    """TEST-521 / SC-521 · 身份、余额或非法重定向禁止后续扣费。"""
    with client(monkeypatch, lambda _: httpx.Response(code)) as (model,http), Book(model,12) as book:
        book.begin(12)
        assert attempt(http) is None
        events = book.finish()
        assert book.halt == events[0]["outcome"]
        with pytest.raises(ValueError):
            book.begin(1)


def test_expired_or_replayed_receipt(monkeypatch, isolated):
    """TEST-521 / SC-521 · 不允许把一次请求的回报复制成三条不同的负载。"""
    from copy import deepcopy
    now = datetime.now(timezone.utc)
    event = dict(start=now.isoformat(), sent=True, outcome="ok", head_ms=10, ms=200,
                 usage=BILL, status=200)
    report = dict(model="deepseek-flash", ready=True,
                  checks=[dict(name=k,correct=True,events=[deepcopy(event)]) for k,_,_ in CHECKS])
    assert not valid(report, now=now+timedelta(seconds=2))


def test_one_admission_per_slot(monkeypatch, isolated):
    """TEST-521 / SC-521 · 一个真实模型不能同时服务两个活动账本。"""
    with client(monkeypatch, lambda _: httpx.Response(200, content=packet())) as (model,http), Book(model,12) as book:
        book.begin(1)
        with pytest.raises(ValueError):
            with Book(model,12):
                pass
        assert attempt(http)
        assert len(book.finish()) == 1


def test_rebind_health(monkeypatch, isolated):
    """TEST-521 / SC-521 · 冷却后仅允许完整且发生在故障后的预检解锁。"""
    with client(monkeypatch,lambda _:httpx.Response(429)) as (model,http), Book(model,12) as book:
        book.begin(1)
        assert attempt(http) is None
        book.finish()
        assert book.pause
        with pytest.raises(ValueError):
            book.resume({"ready":True})


def test_health_group_ceiling(tmp_path, monkeypatch, isolated):
    """TEST-521 / SC-521 · 20 组预检额度先按组保留，中断的组也必须计入。"""
    from knowledge.evaluation import inference_run as run
    monkeypatch.setattr(run, "ROOT", tmp_path)
    (tmp_path/"health").mkdir()
    for i in range(1,21):
        (tmp_path/"health"/f"{i:03}.json").touch()
    seen = []
    with client(monkeypatch, lambda req:seen.append(1) or httpx.Response(200,content=packet())) as (model,_):
        with pytest.raises(ValueError, match="health_budget"):
            run.preflight(model)
        assert not seen


def test_health_group_sequence(tmp_path, monkeypatch, isolated):
    """TEST-521 / SC-521 · 旧批缺号不得跳过或覆盖原文件。"""
    from knowledge.evaluation import inference_run as run
    monkeypatch.setattr(run, "ROOT", tmp_path)
    (tmp_path/"health").mkdir()
    path = tmp_path/"health"/"002.json"
    path.write_text("frozen", encoding="utf8")
    with client(monkeypatch, lambda req:httpx.Response(200,content=packet())) as (model,_):
        with pytest.raises(ValueError, match="health_budget"):
            run.preflight(model)
    assert path.read_text("utf8") == "frozen"


@pytest.mark.parametrize("available", [False, None, "true", 1])
def test_preflight_stops_at_unavailable(tmp_path, isolated, monkeypatch, available):
    """TEST-521 / SC-521 · 余额不可用或不可判定时零推理派发。"""
    from knowledge.evaluation import inference_run as run
    monkeypatch.setattr(run,"ROOT",tmp_path)
    monkeypatch.setattr(run,"available",lambda:available)
    sent = []
    with client(monkeypatch,lambda _:sent.append(1) or httpx.Response(402)) as (model,_):
        with pytest.raises(ValueError,match="account_unavailable"):
            run.preflight(model)
    assert not sent and not list((tmp_path/"health").glob("*.json"))


def test_active_gate(tmp_path, monkeypatch, isolated):
    """TEST-521 / SC-521 · 上次拒绝保留，新预检必须重新实测。"""
    from knowledge.evaluation import inference_run as run
    monkeypatch.setattr(run,"ROOT",tmp_path)
    monkeypatch.setattr(run,"available",lambda:True)
    with client(monkeypatch,lambda _:httpx.Response(402)) as (model,_):
        name, report=run.preflight(model)
        assert name=="001.json" and not valid(report)
    earlier = (tmp_path/"health"/name).read_bytes()
    responses=iter([packet(json.dumps(r[2])) for r in CHECKS])
    with client(monkeypatch,lambda _:httpx.Response(200,content=next(responses))) as (model,_):
        name, report=run.preflight(model)
        assert name=="002.json" and valid(report)
    assert earlier==(tmp_path/"health"/"001.json").read_bytes()


def test_status_kept_during_measure(monkeypatch, isolated):
    """TEST-521 / SC-521 · 异常折叠到 service_rejected 时仍需保留真实传输阶段。"""
    from types import SimpleNamespace
    from knowledge.test.live_phase13_probe import measure
    case = dict(id="R10", items=["样机"], question="尺寸是多少", gold=["123456789"], phrases=["尺寸"], directions=["supports"])
    with client(monkeypatch, lambda _:httpx.Response(502)) as (model,http), Book(model,12) as book:
        def query(*args,**kw):
            attempt(http)
            raise ValueError("unsafe")
        service = SimpleNamespace(agent_query=query)
        row = measure(service,book,case,"agent",1,{})
        assert row["failure"] == "service_rejected"
        assert [v["outcome"] for v in row.get("events",[])] == ["upstream"]
        assert row["calls"] == 1 and row["usd"] is None and "unsafe" not in str(row)


def test_unavailable_batch_never_dispatches(monkeypatch, isolated, tmp_path):
    """TEST-521 / SC-521 · 缺授权或预检未完成，禁止直接启动付费位置。"""
    from knowledge.test import live_phase13_probe as probe
    monkeypatch.setattr(probe.guard,"ROOT",tmp_path)
    monkeypatch.setattr(probe.guard,"preflight",lambda model:("001.json",{"ready":False}))
    calls = []
    with client(monkeypatch,lambda _:httpx.Response(200,content=packet())) as (model,_):
        job = next(probe.scoring.counterfactuals())
        def one(book,data):
            calls.append(1)
            return probe.decision(model, book, "pairs",data,{})
        with pytest.raises(ValueError,match="preflight_failed"):
            probe.batch(model,"pairs",[job],one,{})
        assert not calls and not (tmp_path/"pairs").exists()


def _group():
    start = datetime.now(timezone.utc) - timedelta(seconds=.01)
    def event(i):
        return dict(start=(start+timedelta(milliseconds=i)).isoformat(),sent=True,status=200,
                    head_ms=.1,ms=.2,usage=BILL,outcome="ok")
    return dict(model="deepseek-flash",ready=True,
                checks=[dict(name=k,correct=True,events=[event(i)]) for i,(k,_,_) in enumerate(CHECKS)])


@pytest.mark.parametrize("mode",["quota","limit","restore","failed","source","stale"])
def test_batch_stops(monkeypatch, isolated, tmp_path, mode):
    """TEST-521 / SC-521 · 失败落首行，完整预检只能继续未派位置。两次恢复为上限。"""
    from knowledge.test import live_phase13_probe as probe
    monkeypatch.setattr(probe.guard,"ROOT",tmp_path)
    seconds=[0]
    class Clock(datetime):
        @classmethod
        def now(cls,tz=None):
            return datetime.now(tz)+timedelta(seconds=seconds[0])
    monkeypatch.setattr(probe.guard,"datetime",Clock)
    waited = []
    def cooldown(n):
        seconds[0] += n
        waited.append(n)
    monkeypatch.setattr(probe,"sleep",cooldown)
    groups=[]
    def check(_):
        group = _group()
        for i,row in enumerate(group["checks"]):
            event = row["events"][0]
            event["start"] = Clock.now(timezone.utc).isoformat()
            seconds[0] += .01
        if groups and mode=="failed":
            group["ready"]=False
        if groups and mode=="stale":
            group=groups[0]
        groups.append(group)
        return f"{len(groups):03}.json",group
    monkeypatch.setattr(probe.guard,"preflight",check)
    # 以模拟时钟显式分隔三次负载，Windows 时钟可能连续返回相同值。
    def send(req):
        return httpx.Response(402 if mode=="quota" else 200,
                              content=packet(usage=None if mode=="limit" or len(groups)==1 else BILL))
    names=[]
    with client(monkeypatch,send) as (model,http):
        def one(book,data):
            names.append(data)
            book.begin(1)
            attempt(http)
            return probe._end(dict(id=data,source_errors=int(mode=="source")),book,probe.now())
        meta=probe.batch(model,"pairs",list("ABCDEFGH"),one,{})
        with pytest.raises(ValueError,match="occupied"):
            probe.batch(model,"pairs",list("ABC"),one,{})
    rows = [json.loads(line) for line in (tmp_path/"pairs"/"rows.jsonl").read_bytes().splitlines()]
    expected = dict(quota=(1,"quota"),limit=(6,"recovery_limit"),restore=(8,None),
                    failed=(2,"recovery_failed"),source=(1,"invalid_proof"),stale=(2,"recovery_failed"))
    n,cause = expected[mode]
    assert meta["stop"]==cause and meta["complete"] is (mode=="restore")
    assert meta["sent"]==meta["positions"]==n and meta["expected"]==8
    assert names==list("ABCDEFGH"[:n])==[r["id"] for r in rows]
    assert rows[0]["usd"] is None
    assert waited == [60]*(0 if n==1 else 2 if n==6 else 1)


@pytest.mark.parametrize("bad", [None,1,0,"true",{},True,False])
def test_account_boolean(monkeypatch,isolated,bad):
    """TEST-521 / SC-521 · 仅接受布尔字段且不回传其他账户信息。"""
    from knowledge.evaluation.inference_run import available
    monkeypatch.setenv("DEEPSEEK_API_KEY","test-only")
    async def respond(_,req):
        assert str(req.url)=="https://api.deepseek.com/user/balance" and req.method=="GET"
        return httpx.Response(200,json=dict(is_available=bad,extra="SECRET"))
    monkeypatch.setattr(httpx.AsyncHTTPTransport,"handle_async_request",respond)
    assert available() is (bad if type(bad) is bool else None)


def test_digest_blocks_changed_batch(monkeypatch, isolated, tmp_path):
    """TEST-521 / SC-521 · 已冻结的评测即使修改行后重写清单，也不能被裁判消费。"""
    from knowledge.test import live_phase13_probe as probe
    from hashlib import sha256
    monkeypatch.setattr(probe.guard, "ROOT",tmp_path)
    output=tmp_path/"facts"
    output.mkdir()
    path=output/"rows.jsonl"
    original=b'{"id":"R01"}\n'
    path.write_bytes(original)
    digest=sha256(original).hexdigest()
    path.write_bytes(b'{"id":"R02"}\n')
    (output/"manifest.json").write_text(json.dumps(dict(complete=True,stage="facts",
               sha256=sha256(path.read_bytes()).hexdigest())),encoding="utf8")
    with pytest.raises(ValueError):
        probe.frozen("facts", digest, {})


def test_frozen_business_and_independent_judge(tmp_path,monkeypatch,isolated):
    """TEST-521 / SC-521 · 隔离跑满三版业务路径、清单、逐条计量及裁判取证边界。"""
    from types import SimpleNamespace
    from knowledge.test import live_phase13_probe as probe
    from knowledge.evaluation.inference_metrics import evaluate
    from knowledge.evaluation.inference_cases import load_cases
    protocol=probe.identity()
    monkeypatch.setattr(probe.guard,"ROOT",tmp_path)
    from knowledge.test.query.test_inference_report import _put
    group = _group()
    _put(tmp_path,"health/001.json",group,monkeypatch)
    monkeypatch.setattr(probe.guard,"preflight",lambda _:("001.json",group))
    cases=load_cases()
    index={case["question"]:case for case in cases}
    docs={(c["items"][i],cid):"合成"+c["phrases"][i] for c in cases for i,cid in enumerate(c["gold"])}
    with client(monkeypatch,lambda req:httpx.Response(200,content=packet())) as (model,http):
        def query(items,question,observer,progress,**options):
            progress("识别问题")
            c=index[question]
            clarify=c["expected"]=="clarify"
            sources=[]
            if not clarify:
                assert attempt(http)
                for i,name in enumerate(items):
                    values=[]
                    if c["gold"]:
                        key=c["gold"][i]
                        text=docs[name,key]
                        values=[(key,text)]
                        sources.append(dict(item=name,text=text,chunk_id=key,start=0,end=len(text),
                                            polarity=c["directions"][i]))
                    for tag in ("ranked","owned","visible","selected","approved","published"):
                        observer(tag,i+1,values)
            calls=int(not clarify)
            return dict(path="clarify" if clarify else "agentic",reason=c["expected"],sources=sources,
                        rounds=0,steps=[],retrieved=len(sources),checked=len(sources),
                        missing=[] if sources else items,usage=dict(reserved=calls,reported=calls,
                        prompt_tokens=20 if calls else None,completion_tokens=6 if calls else None))
        service=SimpleNamespace(agent_query=query)
        def one(book,job):
            return probe.measure(service,book,*job,docs)
        jobs=list(probe.cases.schedule(cases))
        meta=probe.batch(model,"facts",jobs,one,protocol)
        assert meta["complete"] and meta["sent"]==108
        monkeypatch.setitem(probe.guard.PINNED,"facts/manifest.json",
                            probe.fingerprint(tmp_path/"facts"/"manifest.json"))
        actual=probe.frozen("facts",meta["sha256"],protocol)
        result=evaluate(actual,[],[],[])
        assert result["comparable"] and not result["recommend"]
        assert all(x["correct"]==40 for x in result["quality"].values())
        assert sum(r["id"] in probe.scoring.TARGETS for r in actual)==48
        for row in actual:
            if row["id"] in probe.scoring.TARGETS:
                _, issue=probe.scoring.context(next(c for c in cases if c["id"]==row["id"]),docs,row)
                assert not issue
        with pytest.raises(ValueError,match="invalid_manifest"):
            probe.frozen("facts",meta["sha256"],{**protocol,"cases":"changed"})
        assert "合成" not in json.dumps(actual,ensure_ascii=False)


def test_no_paid_without_flag(isolated):
    """TEST-521 / SC-521 · 缺少许可参数甚至不能读账户。"""
    from types import SimpleNamespace
    from knowledge.test.live_phase13_probe import run
    with pytest.raises(ValueError,match="authorization_required"):
        run(SimpleNamespace(run_paid_live=False))


def test_input_seal_before_dispatch(tmp_path, monkeypatch, isolated):
    """TEST-521 / SC-521 · 不能通过删除清单条目或改写清单本身来缩减冻结范围。"""
    from knowledge.test import live_phase13_probe as probe
    data=json.loads((probe.guard.ROOT/"protocol.json").read_bytes())
    data.pop("services/live_agent.py")
    (tmp_path/"protocol.json").write_text(json.dumps(data),encoding="utf8")
    monkeypatch.setattr(probe.guard,"ROOT",tmp_path)
    with pytest.raises(ValueError,match="protocol"):
        probe.identity()


@pytest.mark.parametrize("change",["changed","unreadable","stable"])
def test_check_corpus_before_declaring_complete(tmp_path, monkeypatch, isolated, change):
    """TEST-521 / SC-521 · 同目录在批内变化、复读不可用时，完整行也不能直接计分。"""
    from types import SimpleNamespace
    from knowledge.test import live_phase13_probe as probe
    from knowledge.api import live_manual

    monkeypatch.setattr(probe.guard,"ROOT",tmp_path)
    monkeypatch.setattr(probe.guard,"available",lambda:True)
    monkeypatch.setattr(probe.guard,"preflight",lambda _:("001.json",_group()))
    monkeypatch.setattr(probe,"identity",lambda:{"protocol":"test"})
    seen=[]
    def read(*args):
        seen.append(1)
        if len(seen)==2:
            if change=="unreadable":
                raise OSError("sensitive")
            if change=="changed":
                return {"changed":True}
        return {"stable":True}

    def measured(service,book,case,method,repeat,docs):
        book.begin(12)
        return probe._end(dict(id=case["id"],method=method,repeat=repeat),book,probe.now())

    monkeypatch.setattr(probe,"read",read)
    monkeypatch.setattr(probe,"measure",measured)
    args=SimpleNamespace(run_paid_live=True,stage="dev",facts_sha256=None,config=None)
    with client(monkeypatch,lambda _:pytest.fail("no real dispatch")) as (model,_):
        service=SimpleNamespace(catalog=probe.cases.catalog(),client=model)
        monkeypatch.setattr(live_manual,"connect",lambda _:service)
        if change=="stable":
            probe.run(args)
        else:
            with pytest.raises((ValueError,OSError)):
                probe.run(args)
    meta=json.loads((tmp_path/"dev"/"manifest.json").read_bytes())
    assert len(seen)==2 and meta["positions"]==20 and meta["sent"]==0
    assert meta["complete"] is (change=="stable")
    if change!="stable":
        assert meta["stop"] in ("corpus_changed","corpus_unverified")
    assert "sensitive" not in json.dumps(meta)
    assert len((tmp_path/"dev"/"rows.jsonl").read_bytes().splitlines())==20


def test_book_nested_does_not_poison_next_measurement(monkeypatch,isolated):
    """TEST-521 / SC-521 · 同一账本误嵌套被拒后仍要正确解除绑定。"""
    with client(monkeypatch, lambda _: httpx.Response(200,content=packet())) as (model,http):
        with Book(model,1) as book:
            with pytest.raises(ValueError,match="already_metered"):
                with book:
                    pass
        assert http._transport.admit is http._transport.record is None
        with Book(model,1) as fresh:
            fresh.begin(1)
            assert attempt(http) and fresh.finish()[0]["sent"]


@pytest.mark.parametrize("issue",["missing_seal","health","ledger","schedule","valid"])
def test_judge_requires_independent_business_seal(tmp_path,monkeypatch,isolated,issue):
    """TEST-521 / SC-521 · 行摘要有效仍不能跳过预检、计量、独立清单或固定顺序。"""
    from knowledge.test import live_phase13_probe as probe
    from knowledge.test.query.test_inference_report import _put
    from knowledge.evaluation.live_benchmark import billing
    monkeypatch.setattr(probe.guard,"ROOT",tmp_path)
    group=_group()
    start=datetime.now(timezone.utc).isoformat()
    if issue=="health":
        group["checks"].pop()
    _put(tmp_path,"health/001.json",group,monkeypatch)
    rows=[]
    for c,m,n in probe.cases.schedule(probe.cases.load_cases()):
        rows.append(dict(id=c["id"],method=m,repeat=n,start=start,end=start,
                         events=[],**billing([])))
    if issue=="ledger":
        rows[0].update(input=300)
    if issue=="schedule":
        rows[0],rows[1]=rows[1],rows[0]
    digest=_put(tmp_path,"facts/rows.jsonl","".join(json.dumps(r)+"\n" for r in rows),monkeypatch,False)
    meta=dict(identity={},model="deepseek-flash",stage="facts",preflight=[dict(name="001.json",before=0)],
              start=start,end=start,limit=1440,expected=120,stop=None,complete=True,
              positions=120,sent=0,sha256=digest)
    _put(tmp_path,"facts/manifest.json",meta,monkeypatch,issue!="missing_seal")
    if issue=="valid":
        assert probe.frozen("facts",digest,{})==rows
    else:
        with pytest.raises(ValueError):
            probe.frozen("facts",digest,{})
