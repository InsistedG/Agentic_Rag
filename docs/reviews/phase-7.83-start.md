# Phase 7.83 · 实测 Mem0 删除后历史保留的来源

2026-12-27，Codex 依据[委托](delegation-2026-12-27.md)受托批准以下本地范围。用户未亲自验收。

[提案](../../openspec/changes/archive/2026-12-27-measure-isolated-mem0-history/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-measure-isolated-mem0-history/design.md) · [增量](../../openspec/changes/archive/2026-12-27-measure-isolated-mem0-history/specs/isolated-mem0-history/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-measure-isolated-mem0-history/tasks.md)

PRD-001 B1，ADR-008、012，SPEC-123，SC/TEST-396 至 398，TASK-441 至 444。

以上版 7.82 为父，仅生成本机 codex/agentic-rag-mem0-history-verified。按委托在隔离临时目录评估实际依赖，符合 ADR-008 的验证前置条件。受托验收只判实验是否可靠，Mem0 不作生产迁移。

仅增加独立实验和测试。真实 Mem0 OSS 2.2.1、Qdrant 客户端 1.20.1、Pydantic 2.13.3、NumPy 1.26.4 限官方 PyPI 二进制包，安装在工作树与原解释器之外的独立临时目录。每组只在新建临时目录中生成同一组三个独立作用域的虚构记录，更正和单条删除仅对本次创建的目标进行。保留同用户不同会话及异用户同会话两个对照。禁止使用已有数据库、清库、模型推理、遥测、读取密钥或向外发送样本。

先验证隔离和报告判据，再进行两次独立实测。两种配置都使用本机临时嵌入式向量库，固定四维替身嵌入和禁用模型客户端。History 分别使用独立文件和 SQLite :memory:，记录删除前后与重新实例化后的正式 API 结果，以及关闭后临时文件中能否直接找到目标随机合成标记。禁止读取非本次生成的路径，输出仅允许布尔量、计数和固定分类。即使重开后历史为空也不能推断介质擦除。任一存留、实验缺失或隔离失败都保持真实写入关闭。结果不修改运行配置，回退至 7.82。
