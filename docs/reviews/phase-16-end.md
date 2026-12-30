# Phase 16 · 手册属性充分性与复核条件验收

**技术和页面由 Codex 受托验收。** 2026-12-29 UTC，用户未亲测，无独立第三方复审。[委托](delegation-2026-12-27.md) · [启动和锁定](phase-16-start.md) · [逐文件任务](../../openspec/changes/archive/2026-12-29-verify-manual-answer-fields/tasks.md) · [设计与准入条件](../../openspec/changes/archive/2026-12-29-verify-manual-answer-fields/design.md) · [逐问证据](../evaluations/phase-16-replay.md)。

## 功能验收

[规则诊断](http://127.0.0.1:18788/) 只在本机提供，从 18:31 UTC 前后起最多约 30 小时，进程或电脑关闭后可直接打开[离线文件](../../knowledge/evaluation/reports/phase16/index.html)。真实记录取自 Phase 15 的合成题，Phase 16 只回放。无模型、VM、真实用户、记忆或线上服务访问。

| 操作 | 结果 |
|---|---|
| 默认定位 K20B，查看配对问法 | 盘符从错误肯定改为拒答，A 问改查前提，仍正确反驳 |
| 切换结果和类型，检查空结果和 4 条改善 | 重点 5、仅改对 4、未解决 1、一直正确 43、全部 48。每类 8 问，事实类未解决为 0，有可操作的提示 |
| K01A 切换五种标签并还原，K21A 选择第二句、无关及反证，再恢复 | 模拟改变判断，历史分数不变。恢复后 K01A 仍拒答，K21A 双方冲突恢复。展开 8 项判据与摘要 |

内置浏览器内容宽 1265，另测 390×844 和 320×640，无页面横向溢出。复原视口，控制台无警告或错误。预览与成品逐字节相同，SHA-256 `655820de02f204d9816569109464f2b1be22e00dbacfcc271eac21d86bfe4db3`。临时预览已停，正式本机页已打开。Phase 14、15、16 报告离线复建一致。

## 技术证据

PRD-001 B1，已接受 ADR-003、006、007、009、010、012。SPEC-156。新文件和路径见任务表，测试位置为 `knowledge/test/query/test_field_<中段>.py`。未改旧业务文件、已见题、评测原件、默认 Agent、API、配置或依赖。同步项目与文档导航、交接、审批、评测和规格。

| SC / TEST | TASK | 中段与代表测试 | 失败记录及实施 |
|---|---|---|---|
| 546 | 616 | facts · test_answer_requires_the_requested_attribute | 最初 65 失败、13 通过。补默认与必须两项后 67 失败。实现后处理余下 1 项，80 通过。混合属性再现 29 失败，交叉矩阵和例外 5 失败，后续新增多字段与配件 17 失败，逐次修复 |
| 547 | 617 | action · test_same_physical_dial | 初测 94 失败、260 通过，精确单位、角色与额外承诺修后 354 通过 |
| 548 | 618 | action · test_press_branch_matches_only_identical_predicate | 新增全称、键名和分支后 401 失败、524 通过，收窄同谓词条件后 925 通过 |
| 549 | 619 | review · test_missing_value_suppresses_same_slot_only | 10 失败、67 通过，补充分槽和原始反证检查后 77 通过 |
| 550 | 620 | agent · test_verified_sources_reach_publication | 11 失败、13 通过。真实图与模拟依赖覆盖双商品、取消、隐私、错号、异常和记忆隔离。余 4 项暴露双款问法和扫描术语，追加 41 项中 27 失败。修复后四组合计 1286，再补多字段 38 项，冻结前 1324 通过 |
| 551 | 621 | replay · test_one_position_per_prompt_no_network | 旧评分器得到 144 行，所需为同票 48 个位置。先限定输入和保护条件，41 通过，锁定回放器后 66 通过，重算一致 |
| 552 | 622 | report · test_each_sandbox_result_comes_from_both_reviewers | 旧页 7 失败、13 通过。实现后 20 通过，重核 560 种双版本模拟、摘要、输入替换、转义、CSP 及排他写入 |

测试设计时复核了两条语义。接好 USB 后开始充电可以支持接口，另加充电结束后接口可用的反例。工具在抽屉而电源在背面可以回答电源位置，另加仅说指定位置的反例。保留旧测试与外部记录。26 项历史判据交叉对照一致，226 项单句检查与真实复核输出一致。移除仅供测试使用的辅助包装后复验，冻结后未改业务文件。

## 复验命令

codex/agentic-rag，HEAD 596291512d501ca633f84f9c3893fff30e5e7056。隔离 Python 3.12，禁用自动加载插件、dotenv、远端追踪及模型凭据。各组有交叠。

```powershell
$cases = (Get-ChildItem knowledge/test/query/test_field_*.py).FullName
python -B -m pytest -p no:cacheprovider -q --tb=short --show-capture=no @cases
python -B -m knowledge.test.query.agent_acceptance
$launchers = (Get-ChildItem knowledge/test/query/test_*launcher*.py).FullName
python -B -m pytest -q -p no:cacheprovider --tb=short --show-capture=no @launchers
```

专项 1410 通过。基础 15936 通过，393.25 秒，LOCAL_CHECKS 通过，release 为 false，holdout 和 semantic 为空。原有 langchain-community、Starlette 弃用提示保留。启动器 10 文件 441 通过，恢复及观测插件 456 通过，设置 RECOVERY_SQLITE_TEST=1。

以原临时可选依赖 phase9、otel、sqlite 目录配置 PYTHONPATH 后，运行下列测试。

```powershell
$plugins = (Get-ChildItem knowledge/test/query/test_recovery*.py).FullName
python -B -m pytest -q -s -p no:cacheprovider @plugins knowledge/test/recovery knowledge/test/observability knowledge/test/query/test_agent_telemetry.py knowledge/test/query/test_agent_load.py knowledge/test/query/test_quality_gates.py knowledge/test/query/test_effect_delivery.py knowledge/test/query/test_checkpoint_expiry.py knowledge/test/query/test_store_expiry.py
```

## 受托决定

**工程、开发回放和本机页面通过，允许独立评测，不启用候选。** 同票 47/48、整对 23/24、错误肯定为零、误拒 1、零退步，无新增外部请求。明确保留 K01A 模型和数值分歧。主要局限是已见材料、规则覆盖和开放属性，不能外推至真实问答。关闭新增实验页、停用内部候选即可回退，无业务数据迁移、提交、推送或对外发布。未改变旧任务和待验收条件，下一阶段独立复审。
