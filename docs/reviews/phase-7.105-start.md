# Phase 7.105 · DeepSeek 与虚拟机手册只读问答

2026-12-28。用户指定 DeepSeek 官方 API、deepseek-flash、本地 BGE 和 VMware 服务。按[现有委托](delegation-2026-12-27.md)受托启动，本次允许官方付费推理及虚拟机只读检索，范围仅限用户选定的产品手册问答。保留 Phase 7.104 未归档状态，本次不依赖接口冲突改动。PRD-001 B1，ADR-004、005、006、009、010、012。

[提案](../../openspec/changes/archive/2026-12-28-connect-deepseek-vm-manuals/proposal.md) · [设计](../../openspec/changes/archive/2026-12-28-connect-deepseek-vm-manuals/design.md) · [增量](../../openspec/changes/archive/2026-12-28-connect-deepseek-vm-manuals/specs/live-manual-query/spec.md) · [任务](../../openspec/changes/archive/2026-12-28-connect-deepseek-vm-manuals/tasks.md)

预计每次有效提问至多两次模型调用，限一至两个受支持商品，向模型提供问题、所选型号和有限的相关产品手册片段。禁止发送历史、密钥、连接串、图数据及完整资料库。只读校验 Neo4j 片号和商品归属，MongoDB 与 MinIO 仅检查服务，不写历史或对象，不建索引。验收包含离线替身与真实调用分开统计，覆盖单品 HDMI、双品对照、无依据提问、错归属、不可用模型及浏览器。恢复方法为关闭独立服务，默认应用不切换。不得据此宣布生产放量、完整语义正确率或正式记忆准入。
