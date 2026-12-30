# Phase 7.64 · 变更刷新率后重新取证

2026-12-27，由 Codex 按[本次委托](delegation-2026-12-27.md)完成[启动单](phase-7.64-start.md)规定的独立实验。对应 PRD-001 B1、ADR-005、006、007、010、012 与 SPEC-104。详见[冻结条件与逐题实测](../evaluations/phase-7.64-modes.md)。

## 缺陷与复验

按[离线环境](../engineering/agent-checks.md)执行以下四组专项。保留原始五题、旧断言与手册。重排替身和错误注入只用于可控反例。

```powershell
& $py -B -m pytest -q -p no:cacheprovider --tb=short knowledge/test/query/test_bge_modes.py knowledge/test/query/test_bge_mode_index.py knowledge/test/query/test_bge_mode_runtime.py knowledge/test/query/test_bge_mode_delivery.py
```

|任务|验证与证据|
|---|---|
|TASK-364 · SC-338 / TEST-338|先验证旧目录缺四题，再测终态 41 失败、9 通过。新增[目录](../../knowledge/test/query/bge_modes.py)，扩展[终态](../../knowledge/test/query/bge_terminal.py)核对七个原片号、正文、轮次和来源，补齐参数互斥。50 通过。|
|TASK-365 · SC-339 / TEST-339|原有十个文本不足以区分新增条件。初次 11 失败，随后 10 个反例发现顺序漂移、重复字段与等值向量重放。核对[预编码](../../knowledge/test/query/bge_probe.py)、[一次性绑定](../../knowledge/test/query/bge_live_index.py)和[Lite 请求](../../knowledge/test/query/bge_milvus_index.py)。44 通过。|
|TASK-366 · SC-340 / TEST-340|[独立宿主](../../knowledge/test/query/bge_live_preview.py)原本仅支持 75Hz。开放目录后整批错频仍触发 4 次评分。改为按原问与任务编号[独立复核目标](../../knowledge/test/query/bge_live_runtime.py)。再把取向量的文本换为另一频率，4 个反例仍能交付肯定，故在取向量前再核对。31 通过。|
|TASK-367 · SC-341 / TEST-341|[独立命令](../../knowledge/test/query/bge_milvus_probe.py)最初参数约束 9 失败，命令与分支选择 5 失败、1 通过。接通实验入口后原探针只覆盖五题。实现两组九题和同会话三题，增加错频交换、漏记、最后一轮错误、换会话、终态拒绝和保留分母。21 通过。|

## TASK-368 · 受托验收

独立实验通过。146 项新增专项，九题及同会话交替在开发和重放中均满足[冻结判据](../evaluations/phase-7.64-modes.md)。双目录[组合验收](../engineering/agent-checks.md#组合验收)以验前树 `b107aa9c4bac75ef171878205c65813a07fc399b` 对照，1042 文件、341 场景，检查 12 份实现和测试相同。开发与重放基础分别 9289 通过（253.81、251.80 秒），插件各 426 通过（49.00、47.77 秒），组间有重叠，各两条既有弃用警告。OpenSpec 双侧 73/73。LOCAL_CHECKS 通过，release=false、holdout=null、semantic=null。

未新增浏览器页面，现有 [18771 工作台](http://127.0.0.1:18771/front/chat.html)仍按 7.63 运行。7.63 版本 `0e0cf74371f3a6c729acfb2f008f5101d67d1291` 已单独保存在本机，空仓恢复后 1766 项通过。未更改业务数据。通过后按受托流程同步规格并保存本机核验分支，保留开发树与暂存区，不推送。禁用 --modes 即可回退。Phase 4 原址限制、实际生产资料、独立保留集与外部环境依旧单列。
