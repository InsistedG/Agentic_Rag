# Phase 7.105 · 真实商品手册问答验收

2026-12-28，Codex 按[本次委托](delegation-2026-12-27.md)及[启动记录](phase-7.105-start.md)执行技术与页面验收。用户指定 DeepSeek 官方模型、已有 BGE 及 VMware 服务。未将受托走查记为用户亲测。PRD-001 B1、ADR-004、005、006、009、010、012、SPEC-145。

## 可体验范围

[打开本机页面](http://127.0.0.1:18781/front/chat.html) · [启动、真实对照、限制和回退](../evaluations/phase-7.105-live.md)。本机服务按当前前台进程存活，未注册后台服务。隐藏后台启动请求被自动策略拒绝，改用用户可停止的前台脚本。原入口不变，未提交、推送或迁移。此服务每次提交至多两次付费模型请求。

## 场景证据

按[离线环境](../engineering/agent-checks.md)运行 `python -B -m pytest -q -p no:cacheprovider knowledge/test/query/test_live_manual.py`。真实调用另用已有模型环境，测试不要求在仓库保存凭据。

| 任务和场景 | 证据 |
|---|---|
| TASK-532 · SC-465 / TEST-465 | [规划与目录检查](../../knowledge/services/live_manual_service.py)和[专项](../../knowledge/test/query/test_live_manual.py)。首次导入失败不算有效红灯，建立空接口后 16 项失败。固定目标及检索范围后 16 通过。 |
| TASK-533 · SC-466 / TEST-466 | 服务入口尚缺时 9 项失败、16 项通过。接入检索、重排、图归属检查和原文选择后 25 项通过。后部原文未进入上下文 1 项失败、图片混排 2 项失败、列表符导致重复 1 项失败，逐项修正后原样通过。另验证模型异常、图超时、重排坏分、归属不符和空证据。 |
| TASK-534 · SC-467 / TEST-467 | [宿主](../../knowledge/api/live_manual.py)、[页面](../../knowledge/front/live_manual.html)、[脚本](../../start-deepseek-preview.ps1)。先观察空路由 404、未进入查询及缺少模型实现。补齐后通过。错误来源、伪造 Host、敏感输入、超长问题、额外字段和并发重复请求均未进入第二次模型调用。浏览器最后四题通过，重新读取 6 个原片编号，全部与手册关键原文及图节点商品一致。 |
| TASK-535 · SC-465 至 467 | 专项 37 通过。恢复和观测插件回归 426 通过，46.70 秒。严格校验 114/114，规划材料 4/4。阶段记录同步到[进度](../STATUS.md)与[导航](../README.md)。 |

## 受托决定

在独立工作树 codex/agentic-rag、HEAD 596291512 上按[组合验收命令](../engineering/agent-checks.md)执行 `python -B -m knowledge.test.query.agent_acceptance`。三次基础回归分别通过 12205、12211、12212 项。最后一版 275.21 秒，LOCAL_CHECKS 通过，release=false，holdout 和 semantic 仍为空。基础和插件各有两条既有弃用警告，分别与 langchain-community 和 Starlette 的 AnyIO 接口有关。专项、插件与基础范围有交集，不相加。Git 空白检查通过，暂存区为空。

受托通过 TASK-532 至 535 的本机真实手册只读集成，批准同步 SPEC-145 与归档 connect-deepseek-vm-manuals。结论只适用于本阶段的工作树及服务。没有修改受保护的默认服务、原工作树或远端分支。

[正式规格](../../openspec/specs/live-manual-query/spec.md) · [归档任务](../../openspec/changes/archive/2026-12-28-connect-deepseek-vm-manuals/tasks.md)。归档工具提示提案 Why 字数不足 50，属于非阻断提示，保留原提案。归档后补全正式规格 Purpose，并比对需求及三个场景。

## 限制

目录仅支持受控的真实商品前缀。页面提供可追溯的抽取式答案，模型不直接撰写未核验的正文。原文可能含手册原有的标点和排版噪声。四题用于集成检查，没有独立语义评分、线上负载或成本承诺。缺少图映射会降低召回。MongoDB 与 MinIO 只完成只读通信检查。没有启用业务历史写入、生产查询切换、长期记忆写入或对外服务。Phase 4 独立页及 Phase 7.104 的验收记录仍独立保留。
