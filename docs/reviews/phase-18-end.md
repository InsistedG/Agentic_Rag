# Phase 18 · 本地推理故障隔离与真实取证恢复验收

**2026-12-29 UTC · 受托通过本机可选模式，默认保持原入口。** 依据[本次委托](delegation-2026-12-27.md)和[启动与冻结前复审](phase-18-start.md)，Codex 执行技术和浏览器验收。无用户亲测或独立第三方审查。[逐文件任务](../../openspec/changes/archive/2026-12-30-isolate-local-bge-recovery/tasks.md) · [设计与回退](../../openspec/changes/archive/2026-12-30-isolate-local-bge-recovery/design.md) · [实测及复算](../evaluations/phase-18-recovery.md)

## 现场与边界

[智能手册问答](http://127.0.0.1:18781/front/chat.html) 已恢复原默认模式。查询需本机服务、VMware 和本地模型。普通真实提问会按用量调用 DeepSeek。本次只浏览，不提交问题、写长期偏好或创建可恢复任务。

- 先核对本次持有的本机进程、父进程、启动时刻、回环地址、健康和无在途连接后暂停该实例。Windows 终止后短暂残留监听，复查进程与端口消失、显存释放后才运行实验。没有关闭用户其他服务或更改驱动。
- 实测后用隔离包装器、只读 connect 及进程内 ASGI 客户端核对页面、健康和商品列表均为 200，目录 30 款，退出已解绑。再用原入口、原设备和任务目录启动，VM_READY、BGE_READY、TEST_RETRIEVAL ok、MEM0_READY、RECOVERY_READY 均通过。恢复接口可用，服务空闲。
- 内置浏览器选 B3-242H 与 B3-243H，检查查询方式、勾选规划后暂停、切原文基线后暂停控件隐藏。两款不重复，查询列表 30 款。刷新回到智能查询、B3-241H、只查一款、0/300、等待提问。错误日志 0。已打开干净页面。未验证真实付费回答和用户重启机器后的可用性。Phase 4 原址权限遗留仍单独记录。

## 严格 TDD 与场景

PRD-001 B1，ADR-005、006、007、009、010、011、012，SPEC-158。各专项首次以普通管道、单实例、原工具或已存在的检索测量逻辑为对照。新组件不存在时用隔离进程里的等接口对照加载测试，未将这些对照接入业务。下列数字按本期最终收集口径。

| 任务 | 场景与验证 | RED、修复与复验 |
|---|---|---|
| TASK-631 | SC-561 / TEST-561 | 普通 JSON 管道 61 失败、3 通过。批量、字段、稀疏索引、维度、错号、重复键、非法字符及非有限数校验后 64 通过 |
| TASK-632 | SC-562 / TEST-562 | 18 失败。环境白名单、离线加载、双模型热身和单调编号后 18 通过。真实解释器 python-dotenv 1.2.2 支持禁用自动加载 |
| TASK-633 | SC-563 / TEST-563 | 普通同步管道 21 失败，并发对照在 9 个序号后阻塞，结束自有测试进程释放。另见 Windows 启动器 PID 不同和提前退出时管道 EINVAL 两项真实失败。真实系统管道、受限收发和句柄核验后 23 通过 |
| TASK-634 | SC-564 / TEST-564 | 单进程直通 11 失败、3 通过。有限恢复、并发合并、过期代拒收、关闭中断后 14 通过。633、634 合计 37 项另连续复跑 6 次，均通过 |
| TASK-635 | SC-565 / TEST-565 | 旧分支和无绑定包装 11 失败、1 通过。隔离启动、默认单例、Mem0、工具池截止、并发和解绑 12 通过，PowerShell 语法 0 错误 |
| TASK-636 | SC-566 / TEST-566 | 旧测量适配 26 失败。一次按商品、一轮最多两次向量查询，检查排序和可见原句后 26 通过。追加 6 项归属用例，接口形状错误不算 RED，适配后原实现将正确过滤判成故障。改为双快照交集校验后 32 通过 |
| TASK-637 | SC-567 / TEST-567 | 简单汇总 79 失败、3 通过，追加执行器 8 失败。冻结、限次、故障和篡改复算共 90 通过。实机首批 127 正常、1 个预期技术故障、6 恢复成功，重建 28.167 秒。两个数据快照一致，18 题重复取证摘要稳定，生成调用为零 |

从 TEST-561 至 TEST-567 的代表性 pytest 节点如下，根为 `knowledge/test/query/`。各文件内的边界和参数化场景一并执行。

- TEST-561　`test_bge_protocol.py::test_invalid_request_rejected_both_ways`
- TEST-562　`test_bge_worker.py::test_worker_has_no_service_secrets_or_network_settings`
- TEST-563　`test_bge_process.py::test_exit_before_next_call_is_sanitized_and_reaped`
- TEST-564　`test_bge_recovery.py::test_concurrent_failures_share_one_recovery`
- TEST-565　`test_bge_integration.py::test_scope_does_not_rebind_original_models`
- TEST-566　`test_bge_health.py::test_known_missing_graph_rows_are_filtered_exactly`
- TEST-567　`test_bge_reliability.py::test_read_only_runner_and_cleanup`

## 复现与变更

codex/agentic-rag，HEAD 596291512d501ca633f84f9c3893fff30e5e7056。新增协议、工作进程、进程持有和恢复控制四个工具，独立启动包装、取证探针、复算器、七个专项文件、首轮三份证据和审批文档。在原有 embedding_utils、reranker_utils 与 start-deepseek-preview.ps1 上只增显式分流。保留已有工作树改动，无文件删除、暂存、提交、推送、部署或迁移。Phase 13 至 17 的首批协议与记录仍通过原校验。

隔离 Python 3.12 环境，禁用自动加载、dotenv、密钥、远端追踪和模型下载。与[既有插件及启动器回归](phase-16-end.md)相同。所有组有重叠，不累加。

```powershell
$tests = 'protocol','worker','process','recovery','integration','health','reliability' | ForEach-Object { "knowledge/test/query/test_bge_$_.py" }
python -B -m pytest -p no:cacheprovider -q --tb=short --show-capture=no @tests
python -B -m knowledge.test.query.agent_acceptance
```

专项 253 通过，9.75 秒。可选恢复及观测 456 通过，70.80 秒。启动器 441 通过，12.63 秒。基础 16520 通过，502.46 秒，LOCAL_CHECKS 通过，release 关闭，holdout 与 semantic 为空。给七个代表性测试补充函数编号后，原样复跑专项 253 通过，9.93 秒。原有 Starlette 和 langchain-community 弃用提示保留。

## 结论和回退

只批准显式本机隔离及取证复验。工作进程退出不能覆盖 CUDA 驱动崩溃、整机、整站或数据库故障。共享显卡、单通道排队、预热空档和长期运行仍有限制。运行期间旧请求不重发，重新预热完成后仅接受新请求。仍需真实问答质量和独立验收。回退移除启动开关，保持旧入口。

正式规格 [SPEC-158](../../openspec/specs/local-bge-recovery/spec.md) 与归档增量的需求和 7 个场景已逐字比对。按本地日期 2026-12-30 归档。前后 OpenSpec 严格检查各 127/127，11 份文档 785 个链接可达，637 个任务、158 个需求和 567 个场景无重复编号，暂存空，git diff --check 通过。
