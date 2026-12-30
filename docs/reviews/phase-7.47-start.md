# Phase 7.47 · 导入进度与失败提示

2026-12-27，Codex 按[本次委托](delegation-2026-12-27.md)单独受托复审批准。PRD-001，ADR-006、010、012，SPEC-090。开发树 codex/agentic-rag 基点 5962915，上一验收树 7c8212a。TASK-301 至 305、SC/TEST-289 至 292 未与既有编号重复。

[提案](../../openspec/changes/archive/2026-12-27-stabilize-import-task-status/proposal.md) · [设计、边界与回退](../../openspec/changes/archive/2026-12-27-stabilize-import-task-status/design.md) · [规格](../../openspec/changes/archive/2026-12-27-stabilize-import-task-status/specs/import-task-status/spec.md) · [任务与测试](../../openspec/changes/archive/2026-12-27-stabilize-import-task-status/tasks.md)

## 已观察与批准边界

后台卡在已写入 failed 的位置时可读到一个运行项和空错误，随后出现原始异常。原页两次请求反序返回，100% 倒退至约 21%，仍显示已完成。失败也可能继续显示正在处理。批准缩小公开错误为固定提示，采用「导入失败，请先核对入库情况，避免重复导入」作为安全文案。旧 API 名称和字段、查询授权、图定义与存储操作不动。

逐项先观察有效失败。修改范围为 knowledge/processor/import_process/base.py、knowledge/services/file_import_service.py、knowledge/services/task_service.py 和 knowledge/front/import.html。测试及合成预览仅限任务表中的 knowledge/test/query 文件。更新导入架构、工程导航、交接、阶段记录和 OpenSpec。验收要求 MD、ZIP、PDF、先前进度、异常、并发、两类任务隔离、受控网络异常、终态停止与真实浏览器合成回放。预览独立使用 127.0.0.1:18768，只读本地模板，无网络上传、外发与数据库连接。两套目录基础和插件测试、严格规格、交付重放均需通过。
