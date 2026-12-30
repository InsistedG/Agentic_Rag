# Phase 7.61 · 单轮宿主的工具权限

2026-12-27，Codex 依[委托](delegation-2026-12-27.md)与[启动单](phase-7.61-start.md)受托验收。原有通用计划校验允许三种检索工具。本机 BGE 的结果核对在检索完成之后才执行。旧测试中让 SDK 返回带未获授权任务的计划，依赖位置不同，拒绝前已进入 2、4 或 5 个工具执行入口。替身在违规工具到达底层之前拦截，未连接真实图数据库。

## 改动和故障验证

[服务装配](../../knowledge/services/agent_query_service.py)只接受服务端提供的不可变许可，未指定时仍遵循原有通用规则。空集禁止所有检索。[图](../../knowledge/processor/query_process/agent/graph.py)核对首轮和增量的全部任务，[工具](../../knowledge/processor/query_process/agent/tools.py)在使用预算及取得客户端前复核单步。HTTP 和模型响应都不能设置许可。保留排序后核验和原有终态。

在[离线环境](../engineering/agent-checks.md)运行以下文件。

```powershell
& $py -B -m pytest -q -p no:cacheprovider knowledge/test/query/test_host_action_scope.py knowledge/test/query/test_host_action_graph.py knowledge/test/query/test_host_action_delivery.py
```

|任务|反例及复核|
|---|---|
|TASK-351 · SC-328 / TEST-328|未设权限时，4 组应拒绝的任务进入真实节点。另有 22 组配置或单步测试因旧构造器不支持参数失败。实现后 26 通过。核对可变输入、目录外型号、错误轮次、布尔值、非受控渠道和拒绝后同键重试。|
|TASK-352 · SC-329 / TEST-329|仅验证单步时 14 失败、2 通过。违规动作在 retrieve 中失败，合法前置可能已经执行。整批预检后 16 通过，同时检查 Send 和 perform 均未调用。拒绝增量不会修改原有回执和剩余额度。通用三轮及有依赖的合法动作保留。|
|TASK-353 · SC-330 / TEST-330|首轮越权 12 失败、8 个合法对照通过。工作台装配限制后全部通过。再用服务端去掉 D3 第二轮许可，同步及 SSE 各核对一次。首轮四次取证和排名成功，第二轮未派发，没有正文或来源。交付共 22 通过。使用真实 ChatOpenAI SDK 及手写内存回包，无真实 LLM。|

## 本机体验

本机 Milvus Lite 五题分别以同步及 SSE 实测通过，每种传输 19 次混合检索、95 条命中、18 条最终引文。编码、装配、交付各 22.365、14.538、47.460 秒，见[独立命令](../engineering/agent-checks.md#用合成手册核对本机-milvus-lite)。模型和手册与上期相同。

确认归属和无在途连接后，使用启动器重启本机 BGE 工作台。旧进程临时状态清空。预热期间首次刷新连接被拒绝，启动检查通过后在同一原址打开新标签页。浏览器实测 D3 流式资料不足，3 条引文，展开七个阶段可见一次定向补查。D2 同步可行并有 4 条引用。D5 流式有 5 条引文，保留了相反的两条依据。页面已回到待核验。[打开页面](http://127.0.0.1:18770/front/chat.html)。该网页用内存检索和本机 BGE 重排，规划与 HyDE 文本仍为合成。Phase 4 原址浏览器验收仍单列待验。

## TASK-354 · 回归和保存

最初两边 8796 项基础和 426 项插件通过。增加两条补查拒绝对照，避免工作台的许可变量与解析函数同名，再重放全部测试。最终验前重放树 c661bc64d891cd4b98f2463992e7f65676b8546c，1000 文件、2133 处相对链接、330 个场景。开发及独立重放分别 8798 项（196.78、195 秒），插件分别 426 项（50.76、50.21 秒），组间有重叠，各两条既有弃用警告。OpenSpec 两侧 70/70。LOCAL_CHECKS 通过，release=false，holdout 与 semantic 仍为空。仅此本地范围受托通过。

本次本机分支 codex/agentic-rag-tool-scope-verified 以 7.60 核验提交 e5b8df6 为父。恢复步骤沿用[7.58 命令](phase-7.58-end.md)，阶段号换成 7.61，分支名如上。仅在空库恢复、逐文件核对、严格校验和专项复跑成功后新增引用。不推送。必要时回退[7.60](phase-7.60-end.md)并限定原模拟规划器。
