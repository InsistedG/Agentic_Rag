# 会话失效后的记录回收

2026-12-27 · SPEC-128 · [启动](../reviews/phase-7.88-start.md) · [会话目录](../../knowledge/api/query_access.py) · [应用装配](../../knowledge/api/session_workbench.py) · [测试](../../knowledge/test/query/test_catalog_session_expiry.py)

## 复现与修复

在独立应用中提交同一道合成设备题，读取设备状态，再把授权单调时钟和记忆墙钟一同推进 1800 秒。表格顺序依次为目标、回执和版本头。重复在开发和干净重放中检查修复后的行为。

|版本|首次设备剩余毫秒|失效前|失效后首次查询|查询后的记录|
|---|---:|---|---|---|
|7.87|3600000|1、3、1|404|1、3、1|
|7.88|1800000|1、3、1|404|0、0、0|

已确认设备自身的期限仍为一小时，待补条件五分钟。展示值同时受当前授权的剩余时间和目标自身上限约束。读取不延长授权，合法提交可续期。读取时墙钟回退也不突破上限。失效后即使另一个任务仍保有旧对象，也不能重新获得原授权。

## 回收边界

只有显式装配回调的目录工作台回收本应用的 SQLite 内存记录。目录解析时移除到期授权，每轮最多处理 32 个旧作用域。释放目录锁后尝试旧会话锁，执行按作用域回收。故障或锁忙时记录移到末尾继续占用容量，禁止同号重建。71 个到期会话分批复验，并注入故障、并发和强制同号。无持续请求时没有后台定时清理。1024 个席位耗尽会拒绝新会话。没有限制持续活跃会话的回执总量，也不证明物理介质擦除。未修改任务保留策略、原有工作台或 Mem0 写入策略。

## 可重复检查

按[离线环境](../engineering/agent-checks.md#选择解释器和检查范围)准备，将下段保存到工作树外临时文件，在根目录执行 `& $py -B -m pytest -q -s -p no:cacheprovider $临时测试文件`。使用 TestClient 和专属临时库。

```python
from knowledge.test.query.conftest import controls, isolated
from knowledge.test.query.test_catalog_session_http import lab, build, browser, send, focus, chain
from knowledge.api import query_access

def test_observe_expiry(lab, monkeypatch):
    tick=[10]
    monkeypatch.setattr(query_access,"monotonic",lambda:tick[0])
    app=build(lab)
    sessions=app.state.workbench_sessions
    memory=app.state.session_service._memory
    def counts():
        return tuple(memory.provider._db.execute("SELECT COUNT(*) FROM "+name).fetchone()[0]
                     for name in ("memory_values","memory_receipts","memory_heads"))
    with browser(app) as c:
        sid=send(c,chain("D2").question).json()["session_id"]
        before=counts()
        ttl=int(focus(c,sid).headers["X-Device-TTL-Ms"])
        tick[0]+=sessions.IDLE_SECONDS
        lab.now+=sessions.IDLE_SECONDS
        assert focus(c,sid).status_code==404 and len(sessions)==0
        print("IDLE_SECONDS",sessions.IDLE_SECONDS, "FOCUS_TTL_MS",ttl,"BEFORE",before,"AFTER",counts())
```
