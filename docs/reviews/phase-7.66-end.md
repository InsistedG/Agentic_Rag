# Phase 7.66 · 超出召回上限的同型号干扰实验

2026-12-27，Codex 按[委托](delegation-2026-12-27.md)验收[启动单](phase-7.66-start.md)规定的实验。PRD-001 B1、ADR-005、006、007、012，SPEC-106。[逐题报告](../evaluations/phase-7.66-distractors.md) · [实机复验](../engineering/agent-checks.md#同型号干扰下的配对实验)。

## 测试记录

```powershell
& $py -B -m pytest -q -p no:cacheprovider --tb=short knowledge/test/query/test_bge_distractors.py
```

|任务|从失败到复验|
|---|---|
|TASK-373 · SC-345 / TEST-345|未进入编码分支、重复 JSON 字段未拒绝，修复后 2 通过。新增清单校验后连同 12 项边界共 14 通过。对照[预编码](../../knowledge/test/query/bge_probe.py)与[冻结语料](../../knowledge/test/query/bge_distractors.py)。|
|TASK-374 · SC-346 / TEST-346|[临时库](../../knowledge/test/query/bge_milvus_store.py)与[回放](../../knowledge/test/query/bge_replay.py)原先不支持扩展写入或透传真实查询，初跑 8 项失败即停。[命中核对](../../knowledge/test/query/bge_milvus_index.py)与逐行回执接通后共 29 通过。另注入融合顺序倒置和编码错误归属，均先失败再修复。|
|TASK-375 · SC-347 / TEST-347|分母与命令初跑 14 失败。首次测漏召的夹具误用 D3 干扰替代 D5，正确被来源检查拒绝。修正为 D5 本型号第十条干扰后 13 项计分通过，异型号拒绝用例保留。配对与命令 3 失败后接通[命令](../../knowledge/test/query/bge_milvus_probe.py)，另测数据库打开、写入、关闭故障均先失败，补齐失败报告。最终[新增专项](../../knowledge/test/query/test_bge_distractors.py)共 50 通过。|

## TASK-376 · 受托结论

实机两轮、两组报告均完整。**计量实验通过，扩展手册质量未通过。** 原库九题正确，干扰库七题正确，D1、D5 退回资料不足。原有用户页面和默认图未接入本实验。关闭 --distractors 即回退。保留失败对照以便下一阶段修复。7.65 对照版本 `d45d4c5883238524a095105848f44d9996fd37be` 从独立空仓恢复后 1922 项通过。

[组合验收](../engineering/agent-checks.md#组合验收)开发和独立重放分别 9349 通过（241.15、239.89 秒），插件各 426 通过（46.57、45.53 秒），每组两条既有警告，组间重叠。OpenSpec 双侧 75/75。验前树 `a175b91f270b62743782be9c44914ac5700b13f9`，7 个实现及测试文件与重放一致。LOCAL_CHECKS 通过，release=false、holdout=null、semantic=null。归档测量能力、同步规格，允许本机独立版本留存，不推送。Phase 4 原址和业务生产准入不变。
