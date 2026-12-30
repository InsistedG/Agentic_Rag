# Phase 7.26 · 本机 Git 基线恢复验收

2026-12-27，Codex 依据[委托](delegation-2026-12-27.md)和[核验范围](phase-7.26-start.md)执行。纯交付核验，沿用 SPEC-002、003。没有新增业务契约、修改测试断言或重写正式规格。

## 恢复路径与结果

- SC-006。独立分支 codex/agentic-rag 基点 596291512d501ca633f84f9c3893fff30e5e7056。37 个已跟踪改动，开始时另有 488 个未跟踪文件。按 NUL 分隔的 Git 路径清单检查目录、后缀、重解析路径、UTF-8 及常见凭据格式。只保留项目文本、启动器与三套新的合成数据，不带工作环境、Git 历史、本地运行文件或任何配置密钥。4 份既有文档含本机路径，不能公开分发。两处末尾多余空行已按启动单整理，原有断言和设计正文相同。
- SC-007。使用独立的 GIT_INDEX_FILE 和 GIT_OBJECT_DIRECTORY，以原对象库为只读来源，把两个受控清单写入临时索引。git diff --cached --binary --full-index 直接输出补丁。另建无远程的临时空仓库，按基线读取并检出文件。首次只检出文件未刷新索引时间，严格检查报告 does not match index。改用 checkout-index -u 与 update-index --refresh，保持原检查条件。git apply --index --check --whitespace=error-all、实际应用、反向可应用检查及 write-tree 一致性均通过。原索引仍空，HEAD 不变。
- SC-004、SC-006。用于跑测试的快照树 15b4ccf28e3c250cbdf900205be8596c08bdb812，621 个文件。原始 JSON 逐字节一致，其余按 Git 换行规则比对。无 knowledge/temp_data 或 knowledge/.venv，取消源树 PYTHONPATH，核实 agent 导入位置来自复验目录。按[离线命令](../engineering/agent-checks.md)及 Phase 7.21 扩展组运行，基础 4727 通过，109.47 秒。插件 426 通过，39.81 秒。两组重叠，各两条既有弃用警告。LOCAL_CHECKS 七组全部通过，release=false。OpenSpec 39/39，仅 Phase 4 未归档。实际工作树两个启动器的 --check 均通过。
- SC-008。受托通过本次本机恢复核验。最终包的补丁、文件指纹和树编号见包内 manifest.json，包含本单与收尾文档。每次补丁生成均使用相同基线，复核补丁可正反向应用及变更文件边界。包外无人为修改环境或数据的操作。

## 范围

本机 ZIP 含使用说明、增量补丁及清单，需同一 Git 基线。仅供本机恢复，依赖环境需另备。未提交、推送或部署。SC-006 的文档整理无需新增 OpenSpec。Phase 4 独立浏览器权限、真实保留集与生产质量仍单列。
