# 目录多轮核验与单轮配对

2026-12-27 · SPEC-126 · [启动和增量复审](../reviews/phase-7.86-start.md) · [会话候选](../../knowledge/services/session_query_service.py) · [专项测试](../../knowledge/test/query/test_catalog_session_query.py)

## 实际调用

现有 [AgentQueryService](../../knowledge/services/agent_query_service.py) 继续以单轮方式响应。服务端可以将已初始化的单轮实例传给 SessionQueryService。每个实例独占一个进程内 SQLite 存储，来源事件按服务器登记任务生成。显式会话实例经 ToolRun 核对授权，使用单轮服务的目录、工具范围、手册版本、规划器和核验设置。Dialog 只保留待补项或有合格回执的设备条件。每次复查重新进入 DecisionService 和候选图。

本阶段只验证内部同步调用。服务端先按 `owner=会话服务实例` 登记任务，进入 processing 后，用 `is_stream=False` 和登记的会话作用域请求一次。来源投影由服务端显式选择。调用方处理任务终态和释放，宿主结束时关闭会话服务。没有暴露 HTTP 入口，不接受外部身份、记忆提供者或持久化路径。原页面仍使用[独立多轮示例](phase-7.81-session-manual.md)。

## 八题首轮对照

固定 H1、S1（VGA）、S2（HDMI）、1080p 和四款扩展坞，分别查 60 Hz 与 75 Hz。开发树和独立重放均使用原 35 片合成手册、相同的 SamplePlanner 和外部检索、重排替身，执行真实授权、路由、图、上下文、核验、来源及会话流程。每侧每题分别走一次原单轮和显式会话服务，各 8 次，共 16 次。全量回归中的其它用例不计入分母。

|扩展坞|60 Hz 结论及引文数|75 Hz 结论及引文数|75 Hz 处理|
|---|---|---|---|
|D1|可行，4|不可行，4|保留有反证的已确认接法|
|D2|可行，4|可行，4|保留完整接法|
|D3|可行，4|缺证，3|不写入|
|D5|可行，4|冲突，5|不写入，两句相反引文来自同片|

每侧 8/8 对结论、完整回答和来源一致。每条路径共 32 处引文，按题内原片去重再求和为 31。四组再按 60 Hz 首问、复查、改为 75 Hz 的顺序执行，每组三次各启动 4 项首轮向量检索。三轮的引用键互不重叠，D3、D5 在末轮不能沿用旧配置。单轮服务中的“再查一下”仍需重新提供条件。

## 不同型号的独立检查

再用 PC-1、HUB、MON_L 与 MON_R，设定 1440p 165Hz。原测试只给这些型号提供目录，无手册时应明确未知。额外实验提供四句合成手册，分别验证全支持、主机否决、扩展坞否决、VGA 屏否决和 HDMI 屏否决，每种各用四种补答。开发与独立重放各 20 组通过。每侧 4 组支持、16 组否决。每组先追问，再补答、复查和遗忘。两次有效查询各有四处引用，来源键不跨轮沿用。每侧共 160 次首轮向量检索。

使用[离线环境](../engineering/agent-checks.md#选择解释器和检查范围)，把下段保存到工作树外临时目录的 `test_synthetic_session.py`，从工作树根目录执行 `& $py -B -m pytest -q -p no:cacheprovider $临时测试文件`。外部客户端都由夹具替换，未连接真实业务服务。

```python
from knowledge.test.query.conftest import controls, isolated
from knowledge.test.query.test_catalog_session_query import ask, focus, lab, host, OTHER
import pytest

@pytest.mark.parametrize("short", ["HUB", "我选 HUB", "型号是 hub", "就 HUB 吧"])
@pytest.mark.parametrize("neg", [None, "PC-1", "HUB", "MON_L", "MON_R"])
def test_custom(lab, host, short, neg):
    lookup = dict(zip(OTHER, ("双路输出", "HDMI 与 VGA 同时输出", "VGA 输入", "HDMI 输入")))
    def manuals(name, channel):
        verb = "不支持" if name == neg else "支持"
        return [f"{name} 在 1440p 165Hz 下{verb} {lookup[name]}。"]
    lab.books.catalog = manuals
    a = ask(lab, host, "请问，pc-1 经扩展坞同时接 mon_r（HDMI）与 mon_l（VGA），1440p@165Hz 能用吗？")
    assert a.outcome.code == "clarify" and a.memory == "written" and not a.outcome.attempts
    b = ask(lab, host, short)
    c = ask(lab, host, "再查一下")
    assert b.inherited and c.inherited and b.memory == "written" and c.memory == "unchanged"
    for row in (b,c):
        assert row.outcome.code == ("no" if neg else "yes")
        assert len(row.outcome.citations) == 4 and {m.item for m in row.outcome.citation_origins} == set(OTHER)
        assert row.outcome.attempts == 4
    assert {x.key for x in b.outcome.citations}.isdisjoint(x.key for x in c.outcome.citations)
    assert focus(lab, host).target.item == "HUB" and lab.books.calls["embedding"] == 8
    assert ask(lab, host, "忘记设备").outcome.code == "forgotten"
    assert focus(lab, host).target is None and not host._runs
```

## 边界

模型生成、向量检索和重排效果未评测。配对一致性只能说明更换宿主后保留了已冻结的合成结果。八题属于开发样例，没有业务保留集和人工语义评分。没有通过生产、外部写入、跨进程恢复或新接口的验收。
