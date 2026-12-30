# Phase 7.20 · 独立 MongoDB 副本集检查点实测

[本次委托](delegation-2026-12-27.md) · [产品目标](../prd/PRD-001-agentic-rag-product-assistant.md) · [提案](../../openspec/changes/archive/2026-12-27-measure-local-mongo-checkpoints/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-measure-local-mongo-checkpoints/design.md) · [增量](../../openspec/changes/archive/2026-12-27-measure-local-mongo-checkpoints/specs/local-mongo-probe/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-measure-local-mongo-checkpoints/tasks.md)

2026-12-27，codex/agentic-rag 既有 5962915 工作树差异上单独复核。Phase 6 的 MongoDB 探针只验证内存集合，不能判断真实唯一索引、TTL 延迟、分批写入与任务租约事务。单机 SQLite 的验收不能作为 MongoDB 准入依据。

为 ADR-011 提供可复跑的单机 MongoDB 副本集隔离实验，实际检查官方 Saver 的暂停接续、归属边界、TTL、唯一索引与跨集合原子性，记录不满足的准入条件。禁止指定现有连接、服务、端口或数据库。不触碰 VMware、生产集合、用户资料、原部署与默认依赖。不迁移、不替换 SQLite，不将验证结果当成生产适配通过。

依据 ADR-011、ADR-012。只在显式运行实验脚本时使用已核实的官方 Windows Community 8.0.40 二进制和 Phase 6 隔离解释器。子进程使用独立新临时目录、随机回环端口与副本集名，校验进程、数据库目录、启动选项和唯一成员后才进行合成操作。仅在本次隔离实例测量真实 Saver，正反例均进入报告。仅停止本次启动的进程并回收其新建临时目录。

|任务|规格及场景|验证|涉及文件|验收条件|
|---|---|---|---|---|
|TASK-201|SPEC-065 / SC-213|TEST-213|knowledge/test/recovery/mongo_lab.py、test/query/test_mongo_lab_guard.py|test_mongo_lab_guard。默认检查零数据库访问。二进制、子进程或回环归属不明即拒绝，不连接现有环境。只允许固定程序及新建目录，实验不依赖项目私有配置|
|TASK-202|SPEC-065 / SC-214|TEST-214|knowledge/test/recovery/mongo_cases.py、docs/evaluations/phase-6-recovery.md、test/query/test_mongo_measurement.py|test_mongo_measurement。实测报告区分原生能力与额外事务控制，失败事实或不完整证据不得批准切换。使用合成标记，实测官方包与服务版本并保留复验步骤|

TASK-203。先做离线红绿，再用全新临时进程运行固定版本实验，重开复测，检查进程退出与自有目录清理、离线回归和既有插件。

按官方元数据校验发行包 SHA-256。实验绑定回环随机端口，只接受本机程序路径，不接收 URI 或外部端口。实验结果可能否决迁移。回退只需不调用实验脚本，原服务不受影响。

## 受托启动

2026-12-27，Codex 依据本次授权通过本地 3 项，开始时任务 0/3，材料 4/4，严格校验 34/34。编号承接 SPEC-064、SC/TEST-212、TASK-200。新增范围另行复核。
