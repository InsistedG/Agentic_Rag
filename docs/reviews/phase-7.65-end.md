# Phase 7.65 · 受控手写设备问题

2026-12-27，Codex 按[委托](delegation-2026-12-27.md)受托验收[启动范围](phase-7.65-start.md)。关联 PRD-001 B1、ADR-003、004、005、010、012 和 SPEC-105。[逐题结果与边界](../evaluations/phase-7.65-questions.md) · [实机复验命令](../engineering/agent-checks.md#在本机手写设备条件)。

## 缺陷与验证

```powershell
& $py -B -m pytest -q -p no:cacheprovider --tb=short knowledge/test/query/test_qwen_questions.py knowledge/test/query/test_qwen_ask_page.py knowledge/test/query/test_qwen_host.py knowledge/test/query/test_qwen_page.py
```

|任务|结果|
|---|---|
|TASK-369 · SC-342 / TEST-342|[识别测试](../../knowledge/test/query/test_qwen_questions.py)原 3 项均因预检返回 404 失败。接入[同源预检](../../knowledge/test/query/qwen_questions.py)后通过。10 种改写、5 道原问、200 字边界和 32 个拒绝例均符合预期。另验分块、编码、重复头和错误来源。|
|TASK-370 · SC-343 / TEST-343|[实际页面脚本](../../knowledge/test/query/test_qwen_ask_page.py)先因页面不存在被阻断。接入[宿主](../../knowledge/test/query/bge_live_preview.py)后页面契约通过，旧脚本仍试图绑定五个单选控件而失败。增加[识别、编辑失效、确认与调用](../../knowledge/test/query/qwen_page.py)后 4 项通过。旧模板和旧页未改。|
|TASK-371 · SC-344 / TEST-344|沿用已有严格交付测试，新增两种传输的特征回归。直接传变体仍拒绝。每种传输替身规划 5 次、检索和评分各 19 次，规划消息通过原始指纹核验。上述四文件合计 107 项通过。复核 18771 进程、只监听回环、空闲后原址重启，旧临时会话失效。实机 10 次核验与浏览器走查通过。|

## TASK-372 · 受托结论

本地范围通过。验前树 `1f169dfb52351025c0296efec587a9fd83d30df5`，5 个代码和测试文件与重放一致。[组合验收](../engineering/agent-checks.md#组合验收)开发与重放分别 9299 通过（221.33、219.88 秒），插件各 426 通过（46.97、45.77 秒），各有两条既有弃用警告，组间有重叠。OpenSpec 双侧 74/74。LOCAL_CHECKS 通过，release=false、holdout=null、semantic=null。7.64 对照版 `2ae877624adfef73a6a12cbfa32965954e06fcff` 保留，可在其独立恢复目录配置本机路径、重启原宿主回退。

同意归档该变更、同步规格并新增本地核验分支。未推送，不代表用户亲测或生产条件满足。默认查询仍用原图，未改真实业务服务。TASK-065、真实业务集、MongoDB 与 Mem0 准入仍独立跟踪。
