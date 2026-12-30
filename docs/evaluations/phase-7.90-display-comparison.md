# 同一条件下两套接法能否各自成立

2026-12-27 · SPEC-130 · [启动和复审](../reviews/phase-7.90-start.md) · [比较服务](../../knowledge/services/display_comparison_service.py) · [独立测试](../../knowledge/test/query/test_display_comparison.py)

## 输入与结论

服务接收服务端已登记且仍在处理中的同步任务。示例输入如下。

> 对比：H1 通过 D1 同时连接 S1 和 S2，1080p 75Hz 可行吗？；H1 通过 D2 同时连接 S1 和 S2，1080p 75Hz 可行吗？

目录将两问分别解析为四个明确角色。主机、屏幕、端口、并用条件或模式不一致时返回澄清。同一款重复输入、残缺组合和第三个问题也不执行检索。用显式完整输入避免根据旧结论猜测替代方案。保留用户指定顺序，不自动推荐。该输入仅用于内部同步候选，未改变聊天框和默认查询协议。

|1080p 目标|D1|D2|D3|D5|
|---|---|---|---|---|
|60 Hz|可行|可行|可行|可行|
|75 Hz|不可行|可行|缺并用依据|同片两句冲突|

同一条授权任务只可领取一次。先检查两侧条件，再将 12 个工具额度等分，每侧最多一次定向补查。共用一个模型调用与上下文预算账本、撤销事件和绝对期限。两次独立执行的运行标识、计划、证据和原句不共用。两个图顺序执行，各图内部仍按 DAG 并行。成本是主机和显示器也需要各查两次，且不能把第一侧节省的次数转给第二侧。

## 统计口径

四款扩展坞中的任一款与其它三款配对，两种频率，逐一换序，共 24 组、48 项分支结果。与原单轮同题对照再次执行的调用不计入下表。同一手册片号在两次核验中的归属独立。

|每份工作目录|数量|
|---|---:|
|可行 / 不可行 / 缺证 / 冲突|30 / 6 / 6 / 6|
|工具尝试 / 定向补查轮次|198 / 6|
|原文引用 / 按侧去重来源|192 / 186|

每个频率和型号在不同配对中出现六次。逐项核对结论、正文、详细命中、工具尝试数及补查轮次，换序没有改变结果。五组非演示接法另以 PC-1、HUB、BASE 和两台 MON 显示器独立注入反证，验证共同设备故障与单个扩展坞不支持的差异。使用真实候选图，模型、召回和重排均为模拟。

## 故障与修复

- 同一任务六路并发领取只放行一路。另对额度划拨发起六路竞争，全部子额度之和为 12。已消耗工具或绑定模型的运行不可重新划拨。两侧共用撤销与超时。
- 两套均可行时，仅看结论无法检测答复错侧。替换整份返回、正文、引文、来源、原片键、目标或执行次数会破坏比较。现由各自的单次决策实例记录原始意图与已核验结果的弱引用，汇总只接收本次对象。回收测试确认弱引用不保留正文。仅适用于同进程内的不可变对象，不跨进程使用。
- D3 的首轮可成功命中文本但缺少 75 Hz 条件。随后 HyDE 超时，旧比较错误交付了缺证。现在任何已执行尝试发生错误都不能取得完整比较凭据，三种搭配各换序一遍都无部分正文。正常执行完仍缺资料时保留缺证。单轮原契约未改变。
- 第二侧规划器故障、授权变更或拒绝访问不发布第一侧。没有增加外部请求、设备记忆写入和公开路由。

## 独立对照脚本

按[工程检查](../engineering/agent-checks.md#选择解释器和检查范围)准备，将下段写到工作树外独立测试文件，在仓库根目录运行 `& $py -B -m pytest -q -s -p no:cacheprovider $临时测试文件`。

```python
from itertools import permutations
from collections import Counter
from knowledge.test.query.conftest import controls, isolated
from knowledge.test.query.test_catalog_session_query import lab, request
from knowledge.test.query.test_display_comparison import comparison, compare, pair

def test_summary(lab,comparison):
    seen={}
    totals=Counter()
    for hz in [60,75]:
        for a,b in permutations(["D1","D2","D3","D5"],2):
            group=compare(lab,comparison,pair(a,b,f"1080p {hz}Hz"))
            assert group.status=="compared" and len(group.rows)==2
            for row in group.rows:
                r=row.outcome
                totals[r.code]+=1
                totals.update(attempts=r.attempts,rounds=r.rounds,citations=len(r.citations),
                              origins=len(r.citation_origins))
                key=(hz,row.items[1])
                projected=(r.code,r.text,r.citation_origins,r.attempts,r.rounds)
                assert seen.setdefault(key,projected)==projected
    assert len(seen)==8
    assert totals==Counter(yes=30,no=6,unknown=6,conflict=6,attempts=198,rounds=6,
                           citations=192,origins=186)
    print(totals)
```

这组对照是合成回归，没有增加独立标注保留集。未测真实模型、真实混合检索质量、业务成本或生产吞吐。

## 再换一组设备和分辨率

为排除预览目录中的固定型号造成的偶然吻合，使用 PC-1 和两台 MON 显示器，设定 1440p、165 Hz。HUB 和 BASE 各自取可行、不可行、缺证和冲突四种情况，交叉组合后再交换顺序。两份代码各对照 32 组、64 个分支，四类结论各 16 个。按分支复核应有来源，缺证的型号没有片号。沿用上面的工作树外运行方式。

```python
from itertools import product
from collections import Counter
from knowledge.test.query.conftest import controls,isolated
from knowledge.test.query.test_catalog_session_query import lab,request
from knowledge.test.query.test_display_comparison import compare
from knowledge.processor.query_process.agent.catalog import B1Catalog
from knowledge.services.display_comparison_service import DisplayComparisonService
from knowledge.test.query.test_agent_query_service import _build

def test_pair_generalization(lab):
    layouts=(("PC-1","HUB","MON_L","MON_R"),("PC-1","BASE","MON_L","MON_R"))
    attrs={"PC-1":"双路输出","HUB":"HDMI 与 VGA 同时输出","BASE":"HDMI 与 VGA 同时输出",
           "MON_L":"VGA 输入","MON_R":"HDMI 输入"}
    query=_build(catalog=B1Catalog(layouts=layouts))
    service=DisplayComparisonService(query)
    outcomes={"yes":[True],"no":[False],"conflict":[True,False],"unknown":[]}
    counter=Counter()
    for x,y in product(outcomes,repeat=2):
        mapping={"HUB":x,"BASE":y}
        def books(name,channel):
            return [f"{name} 在 1440p 165Hz 下{'不' if not ok else ''}支持 {attrs[name]}。"
                    for ok in outcomes[mapping.get(name,"yes")]] or [f"{name} 配有 HDMI 接口。"]
        lab.books.catalog=books
        for a,b in (("HUB","BASE"),("BASE","HUB")):
            q="对比："+"；".join(f"PC-1 经 {d} 同时接 MON_R（HDMI）与 MON_L（VGA），1440p 165Hz 能用吗？" for d in (a,b))
            res=compare(lab,service,q)
            assert res.status=="compared"
            assert [r.outcome.code for r in res.rows]==[mapping[a],mapping[b]]
            counter.update(r.outcome.code for r in res.rows)
            for row in res.rows:
                assert {o.item for o in row.outcome.citation_origins}==set(row.items)-({row.items[1]} if row.outcome.code=="unknown" else set())
    print(counter)
    assert counter==Counter({name:16 for name in outcomes})
```
