# 目录会话的同步与事件流交付

2026-12-27 · SPEC-127 · [启动](../reviews/phase-7.87-start.md) · [独立应用工厂](../../knowledge/api/session_workbench.py) · [接口测试](../../knowledge/test/query/test_catalog_session_http.py)

## 范围与顺序

只用 TestClient 访问独立的 FastAPI 实例。保留原默认站点与单轮工作台。每个应用独享会话表和 SQLite 内存库，应用结束时关闭。服务端装配现有 AgentQueryService，沿用目录、规划器、检索范围、版本和核验策略。示例使用 [7.86 的合成目录](phase-7.86-catalog-session.md)、真实分块和候选图，规划、检索及重排均为替身。

|操作|要求|
|---|---|
|首次 POST /query|同源，不提供会话号。由应用签发专用身份，返回 session_id 和 generation。|
|GET /history/{sid}/focus|仅返回本应用当前身份的目标与代次。版本使用 X-Device-Version，有目标时附 X-Device-TTL-Ms。没有普通历史接口。|
|继续 POST /query|使用 session_id、If-Match 代次及最新的 X-Device-Version。旧版本或重复头在发起检索前被拒绝。|
|GET /stream/{task_id}|仅当提交时选择流式。一次订阅，核验完成后返回唯一终态。旧目标改动、过期或存储异常时不返回旧正文与原片。|
|查看引用命中|服务端开启 show_origins 且请求带唯一的 `Prefer: include="citation-origins"`。正文由核验后的草稿渲染，详细的渠道投影只在最终响应中交付。|

## 复验

两份工作目录分别运行 8 道合成题的同步和事件流提交，单侧 16 次。每侧 8/8 对的回答及详细来源相同。每种传输下 60 Hz 四题均可行，75 Hz 的 D1 不可行、D2 可行、D3 缺证、D5 冲突。每种传输共 32 处引文，按题内去重后 31 片。D5 的同片反证仍可辨认。另各两组混合链路依次追问、补充、换频、复查、换回、遗忘和再次复查。没有历史库读写。

延后订阅时将同一会话更正、遗忘、到期，或注入错误时钟、存储异常、回执缺失、回执字段错误和实例关闭。失效时终态统一为 failed，去除正文及来源。核验期间替换队列时，旧请求不再发终态，保留新队列。对“改为 60Hz？”的澄清在原目标到期前一秒仍可见，到期时不可见。同步返回同样复核当前版本。

## 追加的同版本并发

在开发和独立重放中各执行 12 组。两条同时提交的更正共用原版本，分别变更刷新率或扩展坞。每组恰好一条成功，另一条为 409。查询后读取的目标与获胜者一致。成功更正仅有四次首轮向量检索。没有预设哪一方获胜，也不能由次数推断真实吞吐上限。

按[离线环境](../engineering/agent-checks.md#选择解释器和检查范围)准备，将下段保存到工作树外临时目录的 `test_synthetic_session.py`，在工作树根目录运行 `& $py -B -m pytest -q -p no:cacheprovider $临时测试文件`。

```python
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import pytest
from knowledge.test.query.conftest import isolated, controls
from knowledge.test.query.test_catalog_session_http import lab, build, browser, send, focus, consume, chain

@pytest.mark.parametrize("stream", [True,False])
@pytest.mark.parametrize("n", range(6))
def test_same_version(lab, stream, n):
    with browser(build(lab)) as c:
        sid=send(c,chain("D1").question).json()["session_id"]
        version=focus(c,sid).headers["X-Device-Version"]
        gate=Barrier(2)
        def race(text):
            gate.wait(timeout=5)
            return text,send(c,text,sid,stream=stream,version=version)
        with ThreadPoolExecutor(2) as pool:
            rows=list(pool.map(race,["改成60Hz","更正为D2"]))
        assert sorted(r.status_code for _,r in rows)==[200,409]
        (question, response), = [(q,r) for q,r in rows if r.status_code==200]
        accepted=response.json()
        result=consume(c,accepted["task_id"])[-1][1] if stream else accepted
        assert result["outcome"]=="yes" and len(result["citation_origins"])==4
        target=focus(c,sid).json()["target"]
        expected=("D1","1080p 60Hz") if question=="改成60Hz" else ("D2","1080p 75Hz")
        assert (target["item"],target["mode"])==expected
        assert lab.books.calls["embedding"]==8
        assert not lab.controls.docs
```

## 未验证项

没有启动对外服务、变更原页面或绑定生产数据。没有测真实网络中断、跨进程状态或自动恢复。应用内会话空闲到期会拒绝继续使用。会话目录的过期与 SQLite 旧事件清理周期不同，不能据此承诺物理清除或长期服务内存上限。未验证真实模型与业务保留集。
