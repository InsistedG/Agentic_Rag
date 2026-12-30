# Phase 7.84 · 隔离验证本机嵌入式向量库的删除设置能否减少已观察到的标记残留

2026-12-27，Codex 依据[委托](delegation-2026-12-27.md)受托批准以下本地范围。用户未亲自验收。

[提案](../../openspec/changes/archive/2026-12-27-compare-temporary-vector-deletion/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-compare-temporary-vector-deletion/design.md) · [增量](../../openspec/changes/archive/2026-12-27-compare-temporary-vector-deletion/specs/temporary-vector-deletion/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-compare-temporary-vector-deletion/tasks.md)

PRD-001 B1，ADR-008、012，SPEC-124，SC/TEST-399 至 401，TASK-445 至 448。

以上版 7.83 为父，仅增加本机 codex/agentic-rag-vector-deletion-verified。两侧回归、插件和 OpenSpec 均需通过。依赖版本同 7.83，无新依赖。

仅在独立合成实验追加一对 SQLite 设置对照。沿用 7.83 固定版本、离线守卫、四维替身、临时目录与两个隔离域。两组均用内存历史，基线不改向量存储连接，实验组仅为本次新建的本地合成集合连接设置 PRAGMA secure_delete=ON。禁止对其它数据库、项目配置、SDK 源码和系统设置做任何更改，不清库或压缩文件，不启用真实写入。

通过只读 PRAGMA database_list 核对单一主库路径、新建目录和集合归属，拒绝额外附库、链接、错误命名、异路径、非 SQLite 客户端及活动事务。记录打开时的默认值、启用值和关闭前复核值，两次重新实例化均复核。仅在命令行显式指定对照时运行，既有两种历史的判据、命令与实验不变。保留所有原始检查，并额外检查合成标记在写入和更正后确实可由文件检测到，避免阴性结果来自探测失败。即使无残留也不作物理清除或生产准入证明。退回 7.83。
