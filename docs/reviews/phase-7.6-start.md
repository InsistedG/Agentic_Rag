# Phase 7.6 · 在多轮页查看补查与核验过程

[本次委托](delegation-2026-12-27.md) · [产品目标](../prd/PRD-001-agentic-rag-product-assistant.md) · [提案](../../openspec/changes/archive/2026-12-27-show-decision-progress/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-show-decision-progress/design.md) · [增量](../../openspec/changes/archive/2026-12-27-show-decision-progress/specs/decision-receipts/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-show-decision-progress/tasks.md)

2026-12-27，codex/agentic-rag 既有 5962915 工作树差异上单独复核。D4 的定向补查可能在一瞬间结束，现有页面随即抹掉进度。用户难以区分首次命中、补查后否决、补查后仍缺证和资料冲突。页面也缺少这些样例的可发现入口。

使用多轮宿主真实终态中的已完成阶段，在核验过的答案旁保留可展开的补查、核验和原片条数。提供可编辑的 D4、D3、D5 双屏示例，发送由用户主动触发。限 18765 本机合成多轮模板和回归测试。保留现有七项引导和两个快捷发送入口。不得改变模型、答案、检索、排序、公共接口、SSE 事件或存储。禁止记录用户内容、推理过程或未公开的任务字段。

依据 ADR-007、ADR-009、ADR-010、ADR-012。先用真实同步与 SSE 回执核对已完成阶段。界面只认本轮已核验的成功终态白名单，补查必须同时出现定向补查与相应复核阶段，实际渲染的原片按出现次数统计。没有足够信息时只呈现既有结论。禁止用步骤数充当工具次数。样例按钮只预填并聚焦，用户已有草稿不被覆盖，沿用忙碌或未确认锁定。窄屏、键盘、长引用、重置与报错均需可用。

|任务|规格及场景|验证|涉及文件|验收条件|
|---|---|---|---|---|
|TASK-133|SPEC-051 / SC-159|TEST-159|test/query/memory_lab.html、test/query/test_decision_receipt.py|test_receipt。仅核验终态展示明细，白名单投影并限制轮次，核对真实同步与 SSE 结果。缺字段、错序、异常和非事实路径无错误标注|
|TASK-134|SPEC-051 / SC-160|TEST-160|test/query/memory_lab.html、test/query/test_decision_examples.py|test_example。三种接法可编辑，不直接派发、不改设备。保留已有草稿和既有禁用条件，初始页面和手机布局可见|

TASK-135。运行两份新增用例、既有模板脚本、全量离线与独立插件组，确认冻结控制器基线。核对本机页面的同步和流式体验，在窄屏和桌面检查流程，验证脚本无错误。检查 OpenSpec、链接、编号与 Git 范围后受托归档。

候选页面可回退到上一版模板。无新增网络请求。已完成阶段只反映内部控制器是否经过对应节点，不能推断工具次数、计费或真实模型效果。

## 受托启动

2026-12-27，Codex 依据本次授权通过本地 3 项，开始时任务 0/3，材料 4/4，严格校验 20/20。编号承接 SPEC-050、SC/TEST-158、TASK-132。新增范围另行复核。
