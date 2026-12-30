"""SPEC-149 可恢复真实手册。仅替换外部服务，真实 LangGraph 和独立任务库。"""
import json
import os
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from knowledge.processor.query_process.recovery import store
from knowledge.processor.query_process.memory.device_memory import StaleVersion
from knowledge.test.query.conftest import isolated
from knowledge.test.query.test_live_agent import setup, A, B, BODY, ORIGIN, profile, make_search, OWNER

pytestmark = pytest.mark.skipif(os.environ.get("RECOVERY_SQLITE_TEST") != "1", reason="独立插件组")


def create(tmp_path, **opts):
    from knowledge.processor.query_process.recovery import live_store
    return live_store.LiveStore(tmp_path / "jobs.db", **opts)


def test_capacity_owner_expiry(tmp_path):
    """TEST-483 / SC-483 · 绑定、容量、过期、旧租约和取消。"""
    now = [101]
    jobs = create(tmp_path, ttl=130, clock=lambda: now[0], capacity=2)
    key = "a"*64
    rid = jobs.reserve(key, BODY)
    other = jobs.reserve(key, BODY)
    assert rid != other
    with pytest.raises(store.Conflict):
        jobs.reserve(key, BODY)
    with pytest.raises(store.Missing):
        jobs.view("b"*64, rid)
    lock = jobs.claim(key, rid)
    assert lock.thread_id != rid and jobs.view(key, rid)["status"] == "running"
    with pytest.raises(store.Conflict):
        jobs.claim(key, rid)
    now[0] += 60
    assert jobs.view(key, rid)["status"] == "interrupted"
    jobs.claim(key, rid)
    with pytest.raises(store.Conflict):
        jobs.begin(lock, 0)
    assert jobs.stop(key, rid)["status"] == "cancelled"
    assert jobs.stop(key, rid)["status"] == "cancelled"
    raw = (tmp_path / "jobs.db").read_bytes()
    assert BODY["question"].encode() not in raw and key.encode() not in raw
    now[0] += 70
    assert jobs.purge() == 2
    with pytest.raises(store.Missing):
        jobs.view(key, rid)
    jobs.reserve(key, BODY)


def stage(calls):
    def execute(name, body):
        calls.append(name)
        if name == "verify":
            return dict(items=body["items"], result=dict(answer="已核验", sources=[]))
        return {**body, name: "test stage"}
    return execute


@pytest.mark.parametrize("pause", [1, 2, 3])
def test_checkpoint_graph(tmp_path, pause):
    """TEST-484 / SC-484 · 任一阶段暂停、重开，检查点无正文、断点之前零重复。"""
    from knowledge.processor.query_process.recovery import live_graph as graph
    calls, key = [], "a"*64
    jobs = create(tmp_path)
    rid = jobs.reserve(key, BODY)
    graph.advance(jobs, key, jobs.claim(key, rid), stage(calls), pause_after=pause)
    assert jobs.view(key, rid)["status"] == "paused" and len(calls) == pause
    assert "data" not in jobs.view(key, rid)
    jobs = create(tmp_path)
    graph.advance(jobs, key, jobs.claim(key, rid), stage(calls))
    assert jobs.view(key, rid)["data"]["answer"] == "已核验"
    assert calls == list(graph.STAGES)
    with pytest.raises(store.Conflict):
        jobs.claim(key, rid)
    with sqlite3.connect(jobs.path) as db:
        assert db.execute("SELECT count(*) FROM checkpoints").fetchone()[0] == 6
    assert b"test stage" not in jobs.path.read_bytes() and b"HDMI" not in jobs.path.read_bytes()


@pytest.mark.parametrize("fault", ["absent", "running", "payload"])
def test_fail_closed(tmp_path, fault):
    """TEST-484 / SC-484 · 进度缺失、派发结果不确定或密文损坏，不得重跑。"""
    from knowledge.processor.query_process.recovery import live_graph as graph
    key, calls = "c"*64, []
    jobs = create(tmp_path)
    rid = jobs.reserve(key, BODY)
    graph.advance(jobs, key, jobs.claim(key, rid), stage(calls), pause_after=1)
    lease = jobs.claim(key, rid)
    if fault == "running":
        jobs.begin(lease, 1)
    else:
        with sqlite3.connect(jobs.path) as db:
            db.execute("DELETE FROM checkpoints" if fault == "absent" else "UPDATE runs SET digest='bad'")
    with pytest.raises((ValueError, RuntimeError)):
        graph.advance(jobs, key, lease, stage(calls))
    assert calls == ["plan"]


def test_plan_and_retrieve(isolated, monkeypatch, tmp_path):
    """TEST-485 / SC-485 · 真实图分阶段，取证不会重调规划，分支计划不变。"""
    from knowledge.services.live_steps import LiveSteps
    from knowledge.processor.query_process.recovery.live_graph import advance
    service, client, lab = setup(monkeypatch)
    jobs, key = create(tmp_path), "e"*64
    rid = jobs.reserve(key, dict(items=[A,B], question="对比两款 HDMI 接法"))
    advance(jobs, key, jobs.claim(key, rid), LiveSteps(service), pause_after=1)
    assert not lab.calls["embedding"] and len(client.sent) == 1
    advance(jobs, key, jobs.claim(key, rid), LiveSteps(service), pause_after=2)
    assert lab.calls["embedding"] == 2 and len(client.sent) == 1
    service.catalog = (A,)
    with pytest.raises(ValueError):
        advance(jobs, key, jobs.claim(key, rid), LiveSteps(service))
    assert lab.calls["embedding"] == 2 and len(client.sent) == 1


@pytest.mark.parametrize("case", ["increment", "missing", "owner", "fast", "direct"])
def test_live_verify(tmp_path, isolated, monkeypatch, case):
    """TEST-486 / SC-486 · 补查、已丢失归属和缺证都经过真实发布器。"""
    from knowledge.services.live_steps import LiveSteps
    from knowledge.processor.query_process.recovery.live_graph import advance
    service, client, lab = setup(monkeypatch)
    if case == "increment":
        lab.catalog = lambda n, t: [n + " 商品安全须知。"] + (
            [n + " 通过 HDMI 连接计算机。"] if (n,t) in ((A,"hyde"), (B,"kg")) else [])
    if case == "missing":
        service.confirm = lambda _: set()
    jobs, key = create(tmp_path), "d"*64
    q = dict(fast="有哪些接口？", direct="你好").get(case, BODY["question"])
    rid = jobs.reserve(key, dict(items=[A,B] if case == "increment" else [A], question=q))
    advance(jobs, key, jobs.claim(key, rid), LiveSteps(service), pause_after=3)
    previous = lab.calls["embedding"]
    if case == "owner":
        service.confirm = lambda _: set()
        with pytest.raises(ValueError, match="owner"):
            advance(jobs, key, jobs.claim(key, rid), LiveSteps(service))
        assert "data" not in jobs.view(key, rid)
        return
    advance(jobs, key, jobs.claim(key, rid), LiveSteps(service))
    out = jobs.view(key, rid)["data"]
    assert lab.calls["embedding"] == previous
    assert out["usage"]["reserved"] <= 12
    if case == "increment":
        assert out["rounds"] == 2 and len(out["sources"]) == 2
        assert previous == 2 and lab.calls["hyde"] == 2 and lab.calls["kg_model"] == 1
    elif case == "missing":
        assert out["missing"] == [A] and not out["eligible"] and not out["sources"]
    else:
        assert out["path"] == case and previous == int(case == "fast")


def manager(tmp_path, monkeypatch, profile):
    from knowledge.services.live_runs import LiveManager
    p, mem, _ = profile
    make_search(mem)
    p.change(OWNER, 0, "enable")
    svc, client, lab = setup(monkeypatch)
    return LiveManager(svc, create(tmp_path), "b"*64, p, OWNER), client, lab


PERSONAL = dict(items=[A], question="我偏好 HDMI，如何接线？", version=1)


def test_effect_once(tmp_path, isolated, monkeypatch, profile):
    """TEST-487 / SC-487 · 提交成功但回执丢失，读取不补写，显式补偿不重复。"""
    mgr, client, lab = manager(tmp_path, monkeypatch, profile)
    rid = mgr.reserve(PERSONAL)
    with monkeypatch.context() as m:
        m.setattr(mgr.jobs, "acknowledge", lambda *a, **kw: 1/0)
        assert mgr.work(rid)["status"] == "completed"
    saved = mgr.profile.read(OWNER)
    assert saved["version"] == 2 and len(saved["facts"]) == 1
    assert mgr.snapshot(rid)["effect"] == "pending"
    assert mgr.compensate(rid)["effect"] == "applied"
    assert mgr.compensate(rid)["effect"] == "applied"
    assert mgr.profile.read(OWNER) == saved and lab.calls["embedding"] == 1
    mgr.profile.change(OWNER, 2, "disable")
    with pytest.raises((StaleVersion,PermissionError)):
        mgr.snapshot(rid)


def test_stale_pause(tmp_path, isolated, monkeypatch, profile):
    """TEST-487 / SC-487 · 暂停后修改偏好，不能继续按旧值派发。"""
    mgr, client, lab = manager(tmp_path, monkeypatch, profile)
    rid = mgr.reserve(PERSONAL)
    mgr.work(rid, pause_after=1)
    mgr.profile.change(OWNER, 1, "edit", {"port":"VGA"})
    assert mgr.work(rid)["status"] == "failed"
    assert not lab.calls["embedding"] and mgr.profile.read(OWNER)["version"] == 2


def test_cancel_race(tmp_path, isolated, monkeypatch, profile):
    """TEST-487 / SC-487 · 最后一次模型返回时取消，终态不被完成覆盖。"""
    mgr, client, lab = manager(tmp_path, monkeypatch, profile)
    rid = mgr.reserve(PERSONAL)
    original = client.invoke
    def cancel(messages):
        if '"review"' in messages[-1].content:
            mgr.cancel(rid)
        return original(messages)
    client.invoke = cancel
    assert mgr.work(rid)["status"] == "cancelled" and mgr.cancel(rid)["status"] == "cancelled"
    assert mgr.profile.read(OWNER)["version"] == 1 and not profile[1].data


def browser(app):
    from fastapi.testclient import TestClient
    return TestClient(app, base_url=ORIGIN["Origin"], headers=ORIGIN)


def read_events(api, path):
    r = api.get(path + "/events")
    assert r.status_code == 200
    parts = [json.loads(s[6:]) for s in r.text.splitlines() if s.startswith("data: ")]
    assert len(parts) >= 1 and all(p["status"]=="running" and "data" not in p for p in parts[:-1])
    assert len(set(x["revision"] for x in parts)) == len(parts)
    return parts[-1]


@pytest.mark.parametrize("personal", [False, True])
def test_api(isolated, tmp_path, monkeypatch, profile, personal):
    """TEST-488 / SC-488 · 同源和身份、刷新不派发、合法继续一次、完成不可撤销。"""
    from knowledge.api.live_manual import create_app
    p, mem, _ = profile
    make_search(mem)
    svc, client, lab = setup(monkeypatch)
    app = create_app(svc, devices=p.devices, run_store=create(tmp_path))
    root = "/api/profile/runs" if personal else "/api/runs"
    with browser(app) as a, browser(app) as b:
        if personal:
            for c in (a,b):
                c.get("/api/profile")
                c.post("/api/profile", json={"action":"enable","version":0}).raise_for_status()
        assert a.get(root).status_code == b.get(root).status_code == 200
        assert a.post(root,json=BODY,headers={"Origin":"https://example.invalid"}).status_code == 403
        assert a.post(root+"?debug=1",json=BODY).status_code == 403
        assert a.post(root,json={**BODY,"owner":"x"}).status_code == 400
        path = root + "/" + a.post(root,json=PERSONAL if personal else BODY).json()["run_id"]
        assert b.get(path+"/events").status_code == 404
        assert b.post(path+"/cancel").status_code == 404
        assert a.post(path+"/plan").status_code == 202
        assert read_events(a,path)["status"] == "paused"
        assert read_events(a,path)["status"] == "paused" and len(client.sent)==1
        assert a.post(path+"/continue").status_code == 202
        out = read_events(a,path)
        assert out["status"] == "completed" and out["data"]["sources"]
        if personal:
            assert out["effect"]=="applied" and a.get("/api/profile").json()["version"]==2
        assert a.post(path+"/continue").status_code == 409
        assert a.post(path+"/cancel").json() == out == read_events(a,path)
        assert lab.calls["embedding"] == 1


def test_busy_cancel(isolated, tmp_path, monkeypatch):
    """TEST-488 / SC-488 · 流式业务锁不能阻塞取消。"""
    from threading import Event
    from knowledge.api.live_manual import create_app
    svc, client, lab = setup(monkeypatch)
    entered, release = Event(), Event()
    def wait(keys):
        entered.set()
        release.wait(4)
        return set(keys)
    svc.confirm = wait
    with browser(create_app(svc, run_store=create(tmp_path))) as api:
        api.get("/api/runs")
        path = "/api/runs/" + api.post("/api/runs",json=BODY).json()["run_id"]
        api.post(path+"/continue").raise_for_status()
        try:
            assert entered.wait(3)
            assert api.post("/api/agent",json=BODY).status_code==429
            assert api.post(path+"/cancel").json()["status"]=="cancelled"
        finally:
            release.set()
        assert read_events(api,path)["status"]=="cancelled"


def test_health_no_private(isolated, tmp_path, monkeypatch):
    """TEST-489 / SC-489 · 旧入口与持久图都能诊断，敏感异常不回显，恢复后能再查。"""
    from knowledge.api.live_manual import create_app
    from knowledge.tools import embedding_utils
    svc, client, lab = setup(monkeypatch)
    with browser(create_app(svc, run_store=create(tmp_path))) as api:
        api.get("/api/runs")
        def fail(*args):
            raise RuntimeError("DO_NOT_ECHO")
        with monkeypatch.context() as m:
            m.setattr(embedding_utils, "generate_hybrid_embeddings", fail)
            path = "/api/runs/" + api.post("/api/runs",json=BODY).json()["run_id"]
            api.post(path+"/continue").raise_for_status()
            failure = read_events(api,path)
            assert failure["status"] == "failed" and "data" not in failure
            assert '"code": 503' in api.post("/api/agent",json=BODY).text
        stats = api.get("/api/health")
        assert stats.status_code == 200 and stats.json()["faults"]["encoding"] == 2
        assert all(s not in str(failure)+stats.text for s in ("DO_NOT_ECHO", "HDMI", A, "RuntimeError"))
        assert '"type": "result"' in api.post("/api/agent",json=BODY).text
    with browser(create_app(svc)) as api:
        assert api.get("/api/health").json()["recovery"] is False
        assert api.get("/api/runs").status_code == 404


def test_run_page():
    """TEST-490 / SC-490 · 浏览器只跟踪当前任务，拒绝串号、倒退、未完成带正文和断尾。"""
    import subprocess
    page = (Path(__file__).resolve().parents[2]/"front/live_manual.html").read_text("utf8")
    assert all(x in page for x in ("可恢复查询","规划后暂停","继续执行","取消任务","重新连接","sessionStorage"))
    code = page.split("async function readRun(",1)[1].split("\n}",1)[0]
    script = r"""
    const assert=require('node:assert/strict');
    const wire=(...events)=>events.map(e=>"data: "+JSON.stringify(e)+"\n\n").join("");
    const check=s=>readRun(new Response(s),'id',()=>{});
    (async()=>{
      const run={run_id:"id",revision:1,status:"running",step:0};
      const end={...run,revision:3,status:"completed",data:{answer:"资料"}};
      assert.deepEqual(await check(wire(run,end)),end);
      for(const s of [wire(run),wire({...end,run_id:"other"}),wire(run,end,end),
         wire({...run,data:{}},end),wire(run,{...end,revision:0}),wire(end).slice(0,-1)]){
         await assert.rejects(check(s));
      }
    })();
    """
    subprocess.run(["node","-"], input="async function readRun("+code+"\n}\n"+script,
                   text=True,encoding="utf8",timeout=10,check=True)


@pytest.mark.parametrize("crash", ["between", "inflight", "cancel"])
def test_crash(tmp_path, crash):
    """TEST-491 / SC-491 · 独立进程真实退出，在途不盲重放，已完成阶段不重跑。"""
    import subprocess
    import sys
    code = """
import sys,os
from pathlib import Path
from knowledge.processor.query_process.recovery.live_store import LiveStore
from knowledge.processor.query_process.recovery.live_graph import advance
root=Path(sys.argv[1])
key='f'*64
jobs=LiveStore(root/'jobs.db',clock=lambda:100)
rid=jobs.reserve(key,{'items':['A'],'question':'test'})
(root/'rid').write_text(rid)
lease=jobs.claim(key,rid)
def op(name, body):
    if name=='retrieve':
        if sys.argv[2]=='cancel':jobs.stop(key,rid)
        os._exit(45)
    return body
def crash(lease, step):
    if step==1:os._exit(45)
    begin(lease,step)
if sys.argv[2]=='between':
    begin=jobs.begin
    jobs.begin=crash
advance(jobs,key,lease,op)
"""
    result = subprocess.run([sys.executable,"-B","-c",code,str(tmp_path),crash],timeout=35)
    assert result.returncode==45
    from knowledge.processor.query_process.recovery.live_graph import advance
    jobs,key,calls = create(tmp_path,clock=lambda:161),"f"*64,[]
    rid = (tmp_path/"rid").read_text()
    if crash=="between":
        advance(jobs,key,jobs.claim(key,rid),stage(calls))
        assert calls == ["retrieve","grade","verify"]
    elif crash=="cancel":
        assert jobs.view(key,rid)["status"]=="cancelled"
    else:
        with pytest.raises(store.Conflict):
            advance(jobs,key,jobs.claim(key,rid),stage(calls))
        assert not calls


def test_reload_preferences_after_busy():
    """TEST-490 / SC-490 · 刷新时工作槽繁忙，终态后恢复两类偏好，不更换商品或重发。"""
    import re
    import subprocess
    page = (Path(__file__).resolve().parents[2]/"front/live_manual.html").read_text("utf8")
    scripts = "\n".join(re.findall(r"<script>(.*?)</script>", page, re.S))
    harness = r"""
    const assert=require("node:assert/strict"), nodes={}, id="r_"+"1".repeat(32);
    function node(){return {value:'',hidden:false,disabled:false,elements:[],checked:false,
      add(){},replaceChildren(){},append(){},prepend(){},querySelectorAll:()=>[],
      firstElementChild:{cloneNode(){return this}}}}
    const document={getElementById:id=>nodes[id]??=node(),querySelectorAll:()=>[],createElement:node};
    const Option=class {};
    const sessionStorage={getItem:()=>JSON.stringify({id,base:'/api/runs'}),removeItem(){}};
    let working=true, posts=0;
    const fetch=async(url,opts)=>{
      if(opts?.method==='POST')posts++;
      if(url==='/api/products')return Response.json(['A','B']);
      if(url==='/api/health')return Response.json({recovery:true});
      if(url==='/api/runs/'+id+'/events'){
        working=false;
        const end={run_id:id,status:'completed',revision:7,items:['A'],
          data:{sources:[],missing:['A'],usage:{},retrieved:0,checked:0}};
        return new Response("data: "+JSON.stringify(end)+"\n\n");
      }
      if(working)return new Response('',{status:429});
      if(url==='/api/manual-devices')return Response.json({items:['B'],version:2,expires:1900000000});
      if(url==='/api/profile')return Response.json({version:3,enabled:true,facts:[]});
      throw Error('unexpected request');
    };
    """
    verify = r"""
    setImmediate(()=>{
      assert.equal(posts,0);
      assert.equal(nodes.first.value,'A');
      assert.equal(nodes.meta.textContent,'任务完成 · 0 条原文');
      assert.equal(nodes.remember.disabled,false);
      assert.match(nodes.saved.textContent,/已记住 B/);
      assert.equal(profileView.version,3);
      assert.equal(nodes.profileNote.textContent,'');
      assert.equal(nodes.submit.disabled,false);
    });
    """
    subprocess.run(["node","-"], input=harness + scripts + verify,
                   text=True,encoding="utf8",timeout=10,check=True)


def test_profile_expires_during_delivery(tmp_path, isolated, monkeypatch, profile):
    """TEST-487 / SC-487 · 写入 Mem0 期间任务到期，旧任务不得提交偏好指针或收据。"""
    mgr, client, lab = manager(tmp_path, monkeypatch, profile)
    now = [100]
    mgr.jobs.clock = lambda: now[0]
    rid = mgr.reserve(PERSONAL)
    p, mem, _ = profile
    put = mem.put
    def slow_write(*args):
        put(*args)
        now[0] += mgr.jobs.ttl
    monkeypatch.setattr(mem, "put", slow_write)
    with pytest.raises(store.Missing):
        mgr.work(rid)
    assert p.read(OWNER)["version"] == 1 and not mem.data
    assert p.receipt(OWNER, rid) is None


def test_unavailable_preference_after_pause(tmp_path, isolated, monkeypatch, profile):
    """TEST-487 / SC-487 · 暂停后偏好内容无法复核，禁止携带旧偏好继续。"""
    mgr, client, lab = manager(tmp_path, monkeypatch, profile)
    p, mem, _ = profile
    p.change(OWNER, 1, "edit", {"port":"HDMI"})
    rid = mgr.reserve(dict(PERSONAL, version=2, question="按我的接口偏好怎么连接电脑？"))
    assert mgr.work(rid, pause_after=1)["status"] == "paused"
    mem.fail = "get"
    assert mgr.work(rid)["status"] == "failed"
    assert not lab.calls["embedding"] and len(client.sent) == 1


def test_store_fault_isolated(isolated, tmp_path, monkeypatch):
    """TEST-489 / SC-489 · 任务库等待和异常不占用事件循环，故障分类可查，普通查询可用。"""
    import asyncio
    from knowledge.api.live_manual import create_app
    svc, client, lab = setup(monkeypatch)
    jobs = create(tmp_path)
    observed = []
    def offline(*args):
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            observed.append("worker")
        else:
            observed.append("server")
        raise sqlite3.OperationalError("PRIVATE_STORAGE_DETAIL")

    with browser(create_app(svc, run_store=jobs)) as api:
        api.get("/api/runs").raise_for_status()
        path = "/api/runs/" + api.post("/api/runs", json=BODY).json()["run_id"]
        with monkeypatch.context() as m:
            m.setattr(jobs, "claim", offline)
            r = api.post(path+"/continue")
            assert r.status_code == 503
            health = api.get("/api/health")
            assert not health.json()["busy"] and "PRIVATE_STORAGE_DETAIL" not in r.text+health.text
            assert observed == ["worker"]
            assert health.json()["faults"]["storage"] == 1
        assert read_events(api, path)["status"] == "queued" and not client.sent
        assert '"type": "result"' in api.post("/api/agent", json=BODY).text
        assert api.post(path+"/continue").status_code == 202
        assert read_events(api, path)["status"] == "completed"


def test_first_checkpoint_with_concurrent_reader(tmp_path):
    """TEST-484 / SC-484 · 第一条任务已有快照读者，Saver 不应再争抢切换日志模式。"""
    from contextlib import closing
    from knowledge.processor.query_process.recovery.live_graph import advance
    jobs = create(tmp_path, clock=lambda: 100)
    key, calls = "7"*64, []
    rid = jobs.reserve(key, BODY)
    lease = jobs.claim(key, rid)
    with closing(sqlite3.connect(jobs.path)) as reader:
        reader.execute("BEGIN")
        assert reader.execute("SELECT status FROM runs").fetchone()[0] == "running"
        advance(jobs, key, lease, stage(calls), pause_after=1)
    assert calls == ["plan"] and jobs.view(key, rid)["status"] == "paused"


def test_saver_setup_during_snapshot(tmp_path, monkeypatch):
    """TEST-484 / SC-484 · 首次 setup 恰逢订阅取得任务事务。"""
    from contextlib import closing
    from langgraph.checkpoint.sqlite import SqliteSaver
    from knowledge.processor.query_process.recovery.live_graph import advance
    jobs = create(tmp_path)
    key, calls = "8"*64, []
    rid = jobs.reserve(key, BODY)
    original = SqliteSaver.setup
    def concurrent_setup(saver):
        if saver.is_setup:
            return original(saver)
        with closing(sqlite3.connect(jobs.path)) as reader:
            reader.execute("BEGIN")
            reader.execute("SELECT revision FROM runs").fetchone()
            # 模拟持有只读快照。预置 WAL 下建表不需要阻断读取。
            return original(saver)
    monkeypatch.setattr(SqliteSaver, "setup", concurrent_setup)
    advance(jobs, key, jobs.claim(key, rid), stage(calls), pause_after=1)
    assert calls == ["plan"] and jobs.view(key, rid)["status"] == "paused"
