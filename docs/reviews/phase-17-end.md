# Phase 17 · 新证据验证与故障处置验收

**2026-12-29 UTC · 受托通过评测工程和页面，否决候选采用。** 用户未亲测，没有独立第三方评审。[委托范围](delegation-2026-12-27.md) · [启动与锁定](phase-17-start.md) · [逐文件任务](../../openspec/changes/archive/2026-12-30-validate-field-review-on-fresh-evidence/tasks.md) · [设计](../../openspec/changes/archive/2026-12-30-validate-field-review-on-fresh-evidence/design.md) · [效果及故障证据](../evaluations/phase-17-live.md)

## 页面验收

[本机报告](http://127.0.0.1:18789/) 自 19:26 UTC 起约 30 小时，仅回环访问，进程关闭后仍可用[单文件离线页](../../knowledge/evaluation/reports/phase17/index.html)。数据来自合成问题和同目录手册，模型判断与故障为本次首批实测。仅打开报告不会调用模型或读取数据库。

| 操作 | 复验 |
|---|---|
| 真实问答，在第一轮看 U01 及批准记录，再切第二轮 | 三版通过 14、17、7 问及 11、13、4 问。第二轮有故障和未执行。U01 片语、原片及偏移可见 |
| 第二轮切换技术故障和未执行，再选择限制 | 分别包含 U16 至 18、U18 至 20。混合状态 U18 两组均可找到。空组合可清除筛选 |
| 合成原句、属性组、N14A、同组另一问、N16B | 可核实新旧同票下的电缆误拒和灯光种数误肯定。每问只有两次模型请求 |
| 展开费用、采用条件和回查 | 460 次回执，协议估算 0.04834644 美元。134 个候选、91 条发布引用，完整链路技术条件未满足 |

内置浏览器逐项走查成品 20 × 2 个真实问题视图、48 个合成视图。没有未定义文本、无效数字或控制台错误。1265 像素内容宽，390 × 844 与 320 × 640 可用，面板展开后整页无横向溢出。视口已复原，保留初始页。临时与正式页面 SHA-256 一致，为 `a922921d47e9503bcee623cdc6b6658d7996df92299b19aae8c3ef10c3c2749a`。

## 需求与技术证据

PRD-001 B1，ADR-003、006、007、009、010、012，SPEC-157。文件见任务表。测试为 knowledge/test/query/test_trial_ 加下表中段。编号与受托决定独立。下表失败为开发记录，不含真实服务故障。

| SC / TEST | TASK | 测试及方法 | RED、GREEN 与后续复验 |
|---|---|---|---|
| 553 | 623 | cases · test_new_trials_no_old_controls_or_reused_lines | 首轮 9 失败、23 通过。新题分组、对比和历史校验后 32 通过 |
| 554 | 624 | cases · test_new_business_set、test_each_arm_and_order | 5 失败、27 通过。核实位置、锚点唯一性及旧来源，合计 64 通过 |
| 555 | 625 | review · test_one_prompt_and_receipt_per_arm | 28 失败、24 通过，次序和共享复核修正后依次余 17、9 项，最后 52 通过 |
| 556 | 626 | graph · test_measure_does_not_expose_gold | 9 失败、11 通过后 20 通过。追加 7 项失败，修复后 27 通过。随后锁定原片和发布错位 |
| 557 | 627 | runner · test_no_ambient_authorization | 20 失败、23 通过，复核排他、次数与冷却保护，后续 55 通过 |
| 558 | 628 | metrics · test_before_any_dispatch | 3 失败、6 通过后 62 通过。跨批次重算和异常追加 8 失败、17 通过，合计 87 通过 |
| 559 | 629 | proof · test_unseen_docs_do_not_prove_original | 原片回查 2 失败、发布追踪 1 失败，关联 137 通过。技术中断 3 失败后 3 通过。发前专项 312 通过。真实派发按上限停止，已登记部分回查两次一致，保留完整性阻断 |
| 560 | 630 | delivery · test_no_implicit_failures_or_double_billing、test_filters_include_every_mixed_position | 旧报告缺合成批、协议不一致仍渲染，原件封存后二次确认读到旧题及缺分层。修复后 329 通过。浏览器发现混合状态筛选漏项，三版本 64 种排列中漏 18 种。原样测试先失败再通过，专项最终 330 通过 |

正文与导航同步。本次采用 test_trial_delivery.py 避开已有 TEST-252。页面以已封存首批复算，技术故障行没有业务属性时标记中断。无凭据、原始模型正文和业务持久化写入。未改实验所依赖的业务、历史评测、默认配置与依赖。

## 重现与限制

工作树 codex/agentic-rag，HEAD 596291512d501ca633f84f9c3893fff30e5e7056，保留未跟踪与既存修改。隔离 Python 3.12，关闭自动插件、dotenv、跟踪和密钥。按[上期插件和启动器命令](phase-16-end.md)原样复跑，456 和 441 通过。基础 16265 通过，440.14 秒。LOCAL_CHECKS 通过，release 为 false，holdout、semantic 为空。基础收集早于最后一项页面反例，最终专项 330 项包括该反例。各组重叠，不合计。原有 langchain-community、Starlette 两项弃用警告保留。

```powershell
$tests = 'cases','review','graph','runner','metrics','proof','delivery' | ForEach-Object { "knowledge/test/query/test_trial_$_.py" }
python -B -m pytest -p no:cacheprovider -q --tb=short --show-capture=no @tests
python -B -m knowledge.test.query.agent_acceptance
node --check knowledge/evaluation/trial_view.js
python -B -m knowledge.evaluation.trial_report
```

预检与两批 460 个请求均返回有效用量。合成候选 28/48、8/24，错误肯定 1、误拒 18、误判冲突 1。第二批 106 个位置完成业务判断，6 个出现服务异常，8 个未派发。按设计保留全部计划分母和失败。首批技术条件与采用门槛均未通过。模型响应正常不代表取证正常。原 VM 只读复查、问答实例恢复、真实混合检索单步和健康检查通过，尚未证明长期稳定。关闭报告进程即可回退，保留历史首批。无提交、推送、生产切换或迁移。按续授另立下一阶段，优先定位连续取证故障，保留验证失败基线。

本地日期为 12 月 30 日，归档目录按本机日期。正式 SPEC-157 的需求与八个场景逐字核对一致。归档前后严格校验均为 126/126，11 份关联文档的 817 个本地路径可达。157 份需求、560 个场景、630 项任务无重复编号，625 项已登记完成。暂存为空，git diff --check 通过。
