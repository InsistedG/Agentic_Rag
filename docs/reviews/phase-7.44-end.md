# Phase 7.44 · 本机模型到工作台交付验收

2026-12-27，Codex 按[受托启动范围](phase-7.44-start.md)验收 SPEC-087。新增探针仅在显式实验进程中启用。[逐题实测和复现](../evaluations/phase-7.44-delivery.md)列出每一项结论与替身范围。无业务部署、配置、页面或数据变更。

## 测试与故障

按[工程检查](../engineering/agent-checks.md)在 knowledge/test/query 下用 python -B -m pytest -q -p no:cacheprovider --tb=short --show-capture=no 选择对应测试。首次缺少模块不作有效 RED。

- TASK-286 · SC-277 / TEST-277。bge_replay.py 抽取同一份配置并允许显式查询，新增 bge_bindings.py 与 test_bge_bindings.py。旧组 24 项先通过。D3 拼接查询初次 1 失败、28 通过，支持后 29 通过。消费重复、漏取及错位 16 失败后 25 通过。追加清单和并发争抢 10 失败后 36 通过，与旧两组共 99 通过。
- TASK-287 · SC-278 / TEST-278。新增 bge_terminal.py 和 test_bge_terminal.py。先核对会话元数据差异，五题同步与 SSE 的业务终态一致。破坏传输 68 失败、6 通过，补全严格判据后 74 通过。裸 CR 拆帧另有 1 项漏检，修正后 75 通过，含相邻组共 230 通过。
- TASK-288 · SC-279 / TEST-279。新增 bge_delivery.py 和 test_bge_delivery.py。首次缺少选择结果，D3 首轮重排失败被后续成功遮盖，未触发拒绝。逐批核对后 16 通过。再模拟绕过真实重排和分数偏移，2 项均未被识别。增加真实输入、分数与排序前缀比对后 18 通过。部分被改动的回执会先被现有来源投影拒绝，未将已有保护算作新增修复。
- TASK-289 · SC-280 / TEST-280。bge_probe.py 新增显式开关和受限的标准库唤醒，新增 test_bge_delivery_probe.py。参数未支持、Windows socketpair 被拦截，2 失败、5 通过。修正后含旧组 49 通过。普通回环连接仍拒绝。旧命令真模型复验九查询、5/5 结论正确，18 项最终入选 ID 与双通道完全一致。

## TASK-290 受托验收

完整重放时，先前临时脚本只复制基线对象。自 7.43 本地分支存在后，候选重用原库已有对象，脱离原库时 fsck 报缺失。临时验证器补齐基线和候选两棵树的全部对象后，在独立库正向应用、反向还原、重新应用、fsck 和指纹核对通过。未改项目索引或既有脚本。重放树 efb3c51fb31f59f7a70f44b465e36f3c682e24a2 含 816 份文件，后续只更新验收文档和归档。

开发树与独立重放分别 6430 项基础通过（144.54 和 143.39 秒），426 项插件通过（47.32 和 43.21 秒），有重叠，不相加。无跳过。Starlette 与 langchain-community 的两条既有弃用警告保留。两套目录 OpenSpec 严格 56/56。七组 LOCAL_CHECKS 通过，release=false，holdout 和 semantic 为空。两侧 CPU 真模型实际接线各 10/10 一致。此处复核程序渲染和进程内事件，不能证明网络实时性。受托通过 7.44 本机实验，可同步规格。两个预览启动器 --check 通过。独立 Phase 4 页原址仍被浏览器已保存的权限拒绝，保留 TASK-065。
