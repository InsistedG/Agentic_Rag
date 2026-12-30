"""SPEC-154 · 独立串行评测，所有联网测试均替换传输层。"""
from pathlib import Path
from types import SimpleNamespace
import json

import httpx
import pytest

from knowledge.test import live_phase14_probe as p
from knowledge.test.query.test_live_transport import client, packet


@pytest.fixture
def root(monkeypatch,tmp_path,isolated):
    path = tmp_path/"phase14"
    path.mkdir()
    monkeypatch.setattr(p,"ROOT",path)
    # 临时空目录与临时空登记一一对应，现场首批登记只用于独立只读测试。
    monkeypatch.setattr(p.pins,"PINNED",{})
    monkeypatch.setattr(p.guard,"available",lambda:True)
    return path


def respond(data):
    return httpx.Response(200,content=packet(json.dumps(data)))


@pytest.mark.parametrize("stage",["../","dev","judge","other","health","./facts",0,True,None])
def test_destination(root,stage):
    """TEST-534 / SC-534 · 只允许两种固定运行。"""
    with pytest.raises(ValueError):
        p.destination(stage)


def test_exclusive(root):
    """TEST-534 / SC-534 · 防并发、防重入，保留已有批次。"""
    assert p.LIMITS=={"pairs":64,"facts":1440}
    with p.lock():
        with pytest.raises((FileExistsError,ValueError)):
            with p.lock():
                pytest.fail("parallel dispatch")
    with p.lock():
        path=p.destination("pairs")
        path.mkdir()
        with pytest.raises(ValueError):
            p.destination("pairs")
        assert p.destination("facts")==root/"facts"


@pytest.mark.parametrize("invalid",[None,False,0,"true"])
def test_no_implicit_opt_in(root,invalid):
    """TEST-534 / SC-534 · 授权与可用性必须显式为真，不落请求。"""
    with pytest.raises(ValueError,match="authorization_required"):
        p.run(SimpleNamespace(run_paid_live=invalid,stage="pairs"))
    assert not list(root.iterdir())


@pytest.mark.parametrize("problem",["missing","quota","gap","extra","exhausted"])
def test_refusal(monkeypatch,root,problem):
    """TEST-534 / SC-534 · 预检独立预算和不连续文件。"""
    folder=root/"health"
    folder.mkdir()
    if problem in ("missing","quota"):
        monkeypatch.setattr(p.guard,"available",lambda:None if problem=="missing" else False)
    elif problem=="exhausted":
        for i in range(1,13):
            (folder/f"{i:03}.json").touch()
    else:
        (folder/("003.json" if problem=="gap" else "unknown")).touch()
    old=list(folder.iterdir())
    with pytest.raises(ValueError):
        p.preflight(None)
    assert list(folder.iterdir())==old


def test_keeps_failed_preflight(monkeypatch,root):
    """TEST-534 / SC-534 · 第一次预检不合格，不能进入批次，恢复后另存。"""
    answers=iter([{},*[r[2] for r in p.guard.CHECKS]])
    with client(monkeypatch,lambda _:respond(next(answers))) as (model,_):
        with pytest.raises(ValueError,match="preflight_failed"):
            p.batch(model,"pairs",list(range(64)),lambda *_:pytest.fail("request"),{},lambda:True)
        assert not (root/"pairs").exists()
        first=(root/"health/001.json").read_bytes()
        assert json.loads(first)["ready"] is False
        name,report=p.preflight(model)
        assert name=="002.json" and p.guard.valid(report)
        assert (root/"health/001.json").read_bytes()==first


@pytest.mark.parametrize("stage,n",[("pairs",0),("pairs",65),("pairs",63),("facts",119),("facts",121)])
def test_wrong_plan(monkeypatch,root,stage,n):
    """TEST-534 / SC-534 · 数量异常在预检前拒绝。"""
    monkeypatch.setattr(p.guard,"available",lambda:pytest.fail("unexpected"))
    with pytest.raises(ValueError,match="invalid_plan"):
        p.batch(None,stage,list(range(n)),None,{},lambda:True)


@pytest.mark.parametrize("fault,expected,count",[
    ("ok",None,64),("quota","quota",1),("source","invalid_proof",1),
    ("post","corpus_changed",64),("read","corpus_unverified",64),
    ("technical","recovery_failed",2),("rate_limit","recovery_failed",1)
])
def test_cutoff(monkeypatch,root,fault,expected,count):
    """TEST-534 / SC-534 · 首个故障、两次技术错误和尾部复读，永不补题。"""
    seen,waits,tail=[],[],[]
    answers=iter([r[2] for r in p.guard.CHECKS])
    monkeypatch.setattr(p,"sleep",lambda n:waits.append(n))
    def service(req):
        if not seen:
            return respond(next(answers))
        if fault in ("quota","rate_limit"):
            return httpx.Response(402 if fault=="quota" else 429)
        return respond({})
    def check():
        tail.append(True)
        if fault=="read":
            raise RuntimeError("redacted")
        return fault!="post"
    with client(monkeypatch,service) as (model,http):
        def execute(book,job):
            from knowledge.test.query.test_live_transport import attempt
            book.begin(1)
            seen.append(job)
            start=p.now()
            attempt(http)
            return p.prior._end(dict(id=job,failed=fault=="technical",source_errors=int(fault=="source")),book,start)
        meta=p.batch(model,"pairs",list(range(64)),execute,{},check)
    assert meta["stop"]==expected and meta["complete"]==(expected is None)
    assert meta["sent"]==meta["positions"]==count and seen==list(range(count))
    assert waits==([60] if expected=="recovery_failed" else [])
    assert tail==[True]
    path=root/"pairs/rows.jsonl"
    assert p.prior.fingerprint(path)==meta["sha256"]
    assert json.loads((root/"pairs/manifest.json").read_bytes())==meta
    with pytest.raises(ValueError):
        p.batch(None,"pairs",list(range(64)),None,{},check)


@pytest.mark.parametrize("method",["bound","scoped"])
def test_one_review(monkeypatch,root,method):
    """TEST-534 / SC-534 · 走真实 SDK 和单次复核，拒绝记录原文。"""
    sent=[]
    def serve(request):
        sent.append(1)
        return respond({"labels":[{"id":11,"effect":"block"}]})
    with client(monkeypatch,serve) as (model,_):
        job=dict(next(p.cases.counterfactuals()),question="能运行25秒吗？",lines=["运行时间上限为5秒。"],
                 expected="refutes",method=method)
        with p.guard.Book(model,1) as book:
            row=p.decision(model,book,job)
        assert row["calls"]==len(sent)==1 and row["ok"] and row["observed"]=="refutes"
        assert "运行" not in str(row) and bool(row["audit"])==(method=="bound")


@pytest.mark.parametrize("method",["bound","scoped","agent"])
def test_registration(monkeypatch,root,method):
    """TEST-534 / SC-534 · 业务逐槽，无金标传入服务，分派候选不碰旧入口。"""
    case=p.cases.load_cases()[-1]
    def ask(items,q,**options):
        assert items==case["items"] and q==case["question"]
        assert set(options)==({"observer","progress","audit"} if method=="bound" else
                             {"observer","progress","scoped","compact"})
        if method!="bound":
            assert options["scoped"]==(method=="scoped") and options["compact"] is False
        options["progress"]("route")
        return dict(path="clarify",sources=[],missing=[],retrieved=0,checked=0,steps=[],
                    usage=dict(reserved=0,reported=0,prompt_tokens=0,completion_tokens=0))
    def no(*a,**k):
        pytest.fail("wrong branch")
    monkeypatch.setattr(p,"query",lambda svc,*a,**kw:ask(*a,**kw) if method=="bound" else no())
    with client(monkeypatch,no) as (model,_):
        service=SimpleNamespace(agent_query=no if method=="bound" else ask)
        with p.guard.Book(model,1440) as book:
            row=p.measure(service,book,case,method,2,{})
        assert row["ok"] and row["limit_ok"] and row["calls"]==0 and row["trace"]==row["audit"]==[]
        assert row["absent"]==[] and row["repeat"]==2 and row["events"]==[]


@pytest.fixture
def protocol(root,monkeypatch):
    paths=["services/constraint_"+n+".py" for n in ("values","rules","review")]
    paths+=["evaluation/bound_cases.py","evaluation/bound_metrics.py","test/live_phase14_probe.py",
            "evaluation/data/live_manual_v5.json","evaluation/data/bound_pairs_v1.json"]
    def seal(data):
        file=root/"protocol.json"
        file.write_text(json.dumps(data),encoding="utf8")
        monkeypatch.setattr(p.pins,"PROTOCOL",p.prior.fingerprint(file))
    base=root.parent/"code"
    base.mkdir()
    monkeypatch.setattr(p,"BASE",base,raising=False)
    for path in paths:
        f=base/path
        f.parent.mkdir(exist_ok=True,parents=True)
        f.write_bytes(b"frozen\r\n")
    files={path:p.prior.fingerprint(base/path) for path in paths}
    seal(files)
    return base,files,seal


def test_frozen_identity(protocol):
    """TEST-534 / SC-534 · 冻结新旧两组和样本归属，不依赖未提交工作树的 HEAD。"""
    x=p.identity()
    assert x["protocol"]==p.pins.PROTOCOL and x["previous"]==p.prior.identity()["protocol"]
    assert x["cases"]==p.cases.SAMPLES and x["pairs"]==p.cases.CONTROL and x["exposed"]==p.cases.HISTORY
    assert x["owners"]==p.cases.previous.OWNERS and x["corpus"]==p.cases.previous.CORPUS


@pytest.mark.parametrize("damage",["missing","changed","extra","escape","different","protocol","bad"])
def test_refuse_new_input(root,protocol,damage):
    """TEST-534 / SC-534 · 清单不能带入任意路径或漏掉评测代码。"""
    base,files,seal=protocol
    first=next(iter(files))
    if damage=="missing":
        files.pop(first)
    if damage=="changed":
        (base/first).write_text("other")
    if damage=="extra":
        files["oops.py"]=files[first]
    if damage=="escape":
        files["../code/"+first]=files.pop(first)
    if damage=="different":
        files[first]="a"*64
    if damage=="bad":
        files=[]
    seal(files)
    if damage=="protocol":
        (root/"protocol.json").write_text("{}")
    with pytest.raises(ValueError):
        p.identity()


@pytest.mark.parametrize("damage",["pin","unknown","removed","changed","stray","link"])
def test_no_unsealed_run(root,monkeypatch,damage):
    """TEST-534 / SC-534 · 续不同批前复核已有预检和记录。"""
    (root/"health").mkdir()
    path=root/"health/001.json"
    path.write_text("{}")
    monkeypatch.setattr(p.pins,"PINNED",{"health/001.json":p.prior.fingerprint(path)})
    p.registered()
    if damage=="pin":
        p.pins.PINNED["health/001.json"]="0"*64
    if damage=="unknown":
        p.pins.PINNED.clear()
    if damage=="removed":
        path.unlink()
    if damage=="changed":
        path.write_text("[]")
    if damage=="stray":
        (root/"health/wrong").touch()
    if damage=="link":
        (root/"health/002.json").mkdir()
    with pytest.raises(ValueError):
        p.registered()


@pytest.mark.parametrize("stage",["pairs","facts"])
def test_run_with_mocked_service(monkeypatch,root,protocol,stage):
    """TEST-534 / SC-534 · 明确批准、前后只读和清单一致，按类型选择客户端。"""
    from knowledge.api import live_manual as api
    closed=[]
    checked=[]
    model=SimpleNamespace(root_client=SimpleNamespace(close=lambda:closed.append(True)))
    service=SimpleNamespace(client=model,catalog=p.cases.previous.catalog())
    monkeypatch.setattr(api,"connect",lambda path:service if stage=="facts" else pytest.fail("BGE"))
    monkeypatch.setattr(api,"deepseek",lambda:model if stage=="pairs" else pytest.fail("extra client"))
    monkeypatch.setattr(p,"read",lambda path,group:checked.append(len(group)) or {"a":"b"},raising=False)
    def batch(client,which,jobs,exe,meta,postcheck):
        assert client==model and which==stage and meta==p.identity()
        assert len(jobs)==(120 if stage=="facts" else 64) and postcheck() is True
        return dict(complete=True,positions=len(jobs),sha256="x",stop=None)
    monkeypatch.setattr(p,"batch",batch)
    p.run(SimpleNamespace(run_paid_live=True,stage=stage,config=Path("test-local")))
    assert checked==[20,20] and closed==[True]
