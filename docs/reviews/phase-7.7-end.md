# Phase 7.7 · 离线环境复现与模型按需加载验收

[启动记录](phase-7.7-start.md) · [委托](delegation-2026-12-27.md) · [复验环境](../engineering/agent-checks.md) · [逐项命令](../../openspec/changes/archive/2026-12-27-isolate-offline-dependencies/tasks.md)

本阶段仅运行本地隔离验证。业务模型、商品手册、向量与图谱客户端均采用合成替身。以下各组存在重叠。

|任务|规格|场景与测试|选择器|失败和原样复验|
|---|---|---|---|---|
|TASK-136|SPEC-052|SC-161 / TEST-161|test_offline_models|先观察 4 项缺包失败，扩展后 10 项失败。调整导入与敏感日志后 10 项通过，含构造器和异常重试。与检索及历史诊断合跑 311 项通过。|
|TASK-137|SPEC-052|SC-162 / TEST-162|test_offline_setup|独立清单不存在时 3 项失败。补齐后 3 项通过。5 段 PowerShell 均通过语法解析，实际执行第一段示例 11 项、基础与插件段。未执行安装段。|

## TASK-138 受托验收

- 使用 [工程命令](../engineering/agent-checks.md) 指定 Python 3.12.8、Node 24.14.1。组合回归 2527 passed（54.35 秒），插件 366 passed（40.70 秒）。在另一测试进程通过 sys.meta_path 阻止 FlagEmbedding、pymilvus.model、torch 和 transformers 导入，执行同一 agent_acceptance.main()，2527 passed（47.09 秒），结束时这四个包均不在该进程的 sys.modules。以上组各有一条已有 langchain-community 弃用警告，零失败、零跳过，LOCAL_CHECKS 为真，release 为假。
- 在原解释器以 -I 隔离，插件进程以 -s -P 和两个独立 PYTHONPATH 目录复查。按 importlib.metadata、packaging.Requirement 从三份清单展开 Requires-Dist，检查 Python 和版本范围、环境标记、extras。基础 27 个直接分发，114 个总分发、208 条有效依赖。插件合并后 33 个直接分发，120 个总分发、217 条有效依赖。均无缺失或版本冲突。按这 114 个分发的 RECORD 路径过滤导入和元数据，阻断网络，主应用 16 条路由、两个预览模块及 55 个查询测试文件可载入。另在同样限制下独立执行观测组的 RAGAS 0.4.3 ID 探针，11 个样例中 9 个有效，19 次评分，零网络访问，未测语义。
- **已有大环境整体检查未通过**。python -I -B -m pip check 返回 1。opencv-python 与 opencv-python-headless 4.13.0.92、tifffile 2026.4.11 要求 NumPy 2 以上，现为 1.26.4。torchaudio 2.5.1+cu121 要求同版本 torch，现为 2.6.0+cu124。四个要求方均不在离线闭包内，不修改原环境。未全新安装、未执行图片或音频处理、未验证 BGE 权重和真实 GPU。解释器级健康、跨机安装不在验收结论中。
- 按[消融口径](../evaluations/phase-7-summary.md)单独复跑记忆与业务配对 2 项。三档 11/12、12/12、12/12，B1 7/8、8/8、8/8，工具 29/36/36，原片 22/23/23。无记忆 34/45，会话及两个只读投影各 45/45，用户组原会话口径 40/45，授权口径 45/45，均无污染。
- 确认本机两个合成页均空闲、在用进程归属和创建时间匹配。05:15 通过启动器冷启动及 --check。浏览器实测 D4 补查一轮后否决并显示 4 条原片，D2 暂停、刷新、恢复后交付 4 条原片。两个页面已重置。另复现多轮页询问 A1 和 B 系列后补 B2 未承接上文，留待专项修复。模型回复带拒绝元数据时的控制独立复审。

2026-12-27，Codex 依据本次委托通过以上本机增量，同意归档并同步 SPEC-052。默认图、发布条件、生产质量和 Phase 4 独立页面均不在本次结论内。可按[启动记录](phase-7.7-start.md)回退。
