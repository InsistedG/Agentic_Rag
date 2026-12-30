# AGENTS.md

本仓库用中文协作，实施采用阶段审批、轻量 OpenSpec、严格 TDD 和双节点验收。用户决定需求取舍、架构边界、阶段启动与验收。主动提出更简单的方案、成本和反例，不能代替用户作出批准。

## 开始或恢复工作

1. 从仓库根目录读 [当前状态](docs/STATUS.md) 与 [文档导航](docs/README.md)，核对用户本次指令、已批准范围和待决事项。用 `git status --short --branch`、`git rev-parse HEAD` 核实副本、分支和已有改动。检查相关未跟踪文件，不把 HEAD 等同于工作树。
2. 读关联的 PRD、已接受 ADR、现行规格及活动变更的 proposal、specs、design、tasks。以实际入口和调用链核实现状。若任务仅为讨论或审计，保持只读，遵守用户给定的输出范围。
3. 先交代假设、歧义及权衡。多步工作先列简短计划和每步验证方式。批准信息缺失、互相冲突或关键前提变化时，先核实，暂停受影响的实施。接手时不得根据任务勾选、历史方案或工具提示推断授权。

## 两个审批节点

- **启动**。按 [启动模板](docs/reviews/start-template.md) 提交目标、非目标、相关 ADR、增量规格、设计、逐文件任务、验收和回退。取得用户明确批准后再实施。范围内可自主安排小任务、最小实现与验证。
- **变更**。改变批准范围、公共契约、数据归属、核心依赖、验收条件或已接受的架构决定时，列出差异和影响，先复审。已接受 ADR 通过新 ADR 替代。未经授权不执行数据迁移、破坏性操作、对外发布或提交。
- **验收**。依照[页面与技术验收分工](docs/engineering/acceptance.md)，用户只在页面试用功能。Codex 负责其余验收，覆盖边界、异常、并发、隔离、效果和回归，先亲自走查，再为用户打开干净的页面，提供可点击链接和少量样例。模拟数据与未测项必须明示。按 [验收模板](docs/reviews/end-template.md) 记录证据、失败、限制、偏差和风险，更新交接记录，停在待用户功能验收。用户退回后按意见修正再提交。用户明确通过后才同步正式规格、归档、复核链接并更新状态。启动下一阶段需要独立授权。

## 实施与验证

- 按 [统一编号规则](docs/engineering/identifiers.md) 关联 PRD、ADR、SPEC、SC、TASK 和 TEST。启动前核对编号唯一性与场景覆盖，验收时从测试证据反查需求。保留历史编号。
- 行为变化以批准的 OpenSpec 场景为依据。用最少改动满足要求，避免无关清理、推测性抽象和顺手重排。只清理本次产生的无用代码。保护用户未提交的修改，禁止全树重置或清理。
- 新行为与缺陷修复逐项执行 [RED → GREEN → REFACTOR](docs/engineering/tdd.md)。先观察有效失败，再最小实现，最后回归。禁止通过弱化断言、删除旧测试或修改评测数据来掩盖失败。纯重构先锁定现有行为。
- 模型、提示词、检索或排序效果变化同时执行 [评测与基准测试](docs/evaluations/README.md)。区分替身测试、真实集成、历史报告与当次评测。缺失证据标为待验证。
- 行为、决策和接手位置变化时同步更新相应文档。记录测试命令、预期和实际结果。工具校验只能检查部分结构，不能授予权限。

## 2.0 设计与现状的边界

从 [产品目标](docs/prd/PRD-001-agentic-rag-product-assistant.md)、[架构导读](docs/architecture/README.md)、[决策索引](docs/adr/README.md) 和 [迁移路线](docs/roadmap/agentic-rag-roadmap.md) 核对目标。已接受的原则不能证明代码已经实现。启动权限以 [当前状态](docs/STATUS.md) 指向的用户决定为准。变更检索和生成时，按 [证据标注](docs/evaluations/benchmark-design.md) 保持原题集不变，核对 ID 精度、实际入模来源和逐题有效分母。

## 当前源码入口

| 关注点 | 从这里核实 |
|---|---|
| HTTP 与前端 | [FastAPI 入口](knowledge/api/app.py) 注册 [导入](knowledge/api/import_file_router.py)、[查询、SSE 和历史](knowledge/api/query_router.py) 并挂载 [前端](knowledge/front/)。根目录 main.py 为示例。 |
| 导入 | [文件服务](knowledge/services/file_import_service.py) 从 ZIP 取 Markdown。[Import Graph](knowledge/processor/import_process/main_graph.py) 按 [导入状态](knowledge/processor/import_process/state.py) 分流 PDF 和 Markdown，经过 MinerU（PDF）、图像处理、分块、商品识别、BGE、Milvus 和知识图谱。图像节点使用 [COS](knowledge/processor/import_process/nodes/md_img_node.py)。 |
| 查询 | [Query Graph](knowledge/processor/query_process/main_graph.py) 根据 [查询状态](knowledge/processor/query_process/state.py) 判断有无现成答案。有答案直接输出，否则并行执行向量、HyDE、图谱和 Web 检索，汇合后经 RRF、重排再输出。 |
| 历史与评测 | [对话记忆](knowledge/tools/chat_memory_utils.py)、[Mongo 历史](knowledge/tools/mongo_history_utils.py)、[评测入口](knowledge/evaluation/retrieval_evaluator.py)。技术提案中的功能需逐项核实。 |

## 执行环境与安全

- 使用 Python 3.12+，业务代码在 `knowledge/`，沿用中文注释及日志。获准提交时使用简洁中文提交信息。仅按需修改依赖。
- 节点遵循所在图的 [导入基类](knowledge/processor/import_process/base.py) 或 [查询基类](knowledge/processor/query_process/base.py)，在 `process(state)` 中处理状态，由基类包装调用。保留节点可单独自测的约定，自测入口放在 `if __name__ == "__main__"` 保护下。
- 在 Windows PowerShell 仓库根目录运行 [离线查询回归](docs/engineering/tdd.md)。图、节点示例、评测和服务可能访问外部资源或写入持久化数据，先核实隔离环境和影响。
- 配置由本地环境提供，不输出、复制或提交 `.env`、密钥、用户消息和带凭证的连接串。禁止将 `knowledge/scripts/clean_all_data.py` 作为自检或导入目标，该脚本在模块级执行清理。
- 原部署说明使用虚拟机上的 Docker Compose 管理 Milvus、etcd、MinIO、Attu 和 Neo4j。区分 Milvus 的对象存储与业务图片的 COS 上传。服务版本、位置和可用性以实际环境为准。
