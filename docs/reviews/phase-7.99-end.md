# Phase 7.99 · 双屏会话实验室

2026-12-27，Codex 按[委托](delegation-2026-12-27.md)代验[启动范围](phase-7.99-start.md)。PRD-001 B1，ADR-004、005、007、008、010、012，SPEC-139。用户未亲测。

## TDD 与本机验证

|任务|实施及验证|
|---|---|
|TASK-508 · SC-447 / TEST-447|[会话专项](../../knowledge/test/query/test_b1_lab_preview.py)最初缺模块，随后以原手册服务核对。首版[宿主](../../knowledge/test/query/b1_lab_preview.py)测试中有 12 项因旧构造器没有 D6、D7、D8 报错，不作为行为失败。改由完整请求提问，原断言保留。对上版恢复仓的原手册服务重新验证 22 项均失败，新服务 22 项均通过。|
|TASK-509 · SC-448 / TEST-448|[页面专项](../../knowledge/test/query/test_b1_lab_page.py)先发现缺少页面路由和渲染模块，挂载原模板后仍 4 失败、4 通过。采用[独立渲染](../../knowledge/test/query/b1_lab_page.py)后连同会话 30 项通过。确认提示、原片渠道和真实步骤、锚点拒绝、过期撤回和手写内容保留。|
|TASK-510 · SC-449 / TEST-449|[启动专项](../../knowledge/test/query/test_b1_lab_launcher.py)16 失败、14 通过。更新[启动器](../../knowledge/test/query/preview_launcher.py)和[归属检查](../../knowledge/test/query/preview_owner.py)，含已有启动与端口测试共 170 项通过。实机先检查为未启动，启动后重复调用均为 PID 66348，仅监听本机。|

[实测记录](../evaluations/phase-7.99-b1-lab.md)及[启动命令](../engineering/agent-checks.md#双屏会话实验室)。两侧另作 20 个独立会话的交错对照和同版本写入竞争。内置浏览器已代验 D1 换频、D6 异议、D7 超时、D8 空结果与重查、确认忘记和 D2 核验。检查 4 档窄屏后恢复，留在初始状态。旧 18770 已过预告运行期，实测未监听，未启动大模型。其他七个旧启动器检查均通过。

## TASK-511 · 受托结论

上版 7.98 核验点 `646a0a807` 空仓专项 6574 通过。验前树 `e877757c1d03ba808617ed6bc60f9d1ae3951ea0` 共 1435 份文件，四份实现和三份专项两侧逐字节一致。开发树和重放仓各通过基础 11812 项（271.74、268.49 秒）、插件 426 项（45.04、43.58 秒）、OpenSpec 108/108。基础执行 `python -B -m knowledge.test.query.agent_acceptance`，另启用 SQLite 及 OpenTelemetry 复验，各有两条弃用警告。分组有重叠。两侧 LOCAL_CHECKS 通过，release=false，holdout 和 semantic 仍为空。

受托通过独立本机合成会话。沿用原页面模板，指定锚点变化会拒绝装配。回退时不选新参数，已有实验室进程按时退出。无真实资料、外部模型、生产切换或推送。本阶段未解除 Phase 4 页面待验，也不代表 Mem0、生产恢复和真实语义评测通过。
