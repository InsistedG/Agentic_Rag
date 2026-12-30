# Phase 7.12 · 多轮页的自然答复与按需试填

[本次委托](delegation-2026-12-27.md) · [产品目标](../prd/PRD-001-agentic-rag-product-assistant.md) · [提案](../../openspec/changes/archive/2026-12-27-accept-natural-b1-replies/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-accept-natural-b1-replies/design.md) · [增量](../../openspec/changes/archive/2026-12-27-accept-natural-b1-replies/specs/natural-b1-replies/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-accept-natural-b1-replies/tasks.md)

2026-12-27，codex/agentic-rag 既有 5962915 工作树差异上单独复核。多轮页提出型号或刷新率追问后，答「选 B2」或「刷新率是 75Hz」会失去原问题。开头加「请问」的双屏问句即使追问也没有保存待补条件。缺扩展坞时输入 B2 或 75Hz 还会错误显示沿用条件。

在本机多轮页接住明确且单一的自然答复，让待补条件可见且便于试填，错位、不完整或带疑问的回复不得擅自确认设备。不改生产或其他预览入口、不扩充目录、不自动默认型号或参数、不新增外部服务、不将草稿或候选设备写入浏览器存储。

依据 ADR-003、ADR-007、ADR-008、ADR-009、ADR-010、ADR-012。开关仅复用多轮页现有 followups 与会话目录。首问完整匹配受支持的接法后规范化，答复按当前缺项分别识别，恢复明确原条件后重新求证。试探不触发取证且不续期，错位沿用既有撤回策略。页面试填由已校验的当前目标产生，永不自动提交。

|任务|规格及场景|验证|涉及文件|验收条件|
|---|---|---|---|---|
|TASK-161|SPEC-057 / SC-181|TEST-181|processor/query_process/memory/dialog.py、test/query/test_spoken_fill.py|test_spoken_fill。「选 B2」「是 B2」「就 B1 吧」「刷新率是 75Hz」「75 赫兹」「分辨率为 1080p」「选 D2」重查且原有约束保留。问号只澄清，错位不标为沿用，候选目录之外、混用与拆分不生效|
|TASK-162|SPEC-057 / SC-182|TEST-182|test/query/memory_samples.py、test/query/test_spoken_question.py|test_spoken_question。只在本机多轮入口接受完整匹配，保留每个设备和目标条件，不将错误型号、额外限定或非法数值规范化为有效请求|
|TASK-163|SPEC-057 / SC-183|TEST-183|test/query/memory_lab.html、test/query/test_fill_controls.py|test_fill_controls。仅在可信待补目标下显示对应试填按钮和输入提示，清晰区分选项与示例。保护已有草稿，无自动提交、无残留、无附加存储，兼容窄屏|
|TASK-164|SPEC-057 / SC-184|TEST-184|test/query/memory_preview.py、test/query/test_spoken_delivery.py|test_spoken_delivery。核对实际结论、引文、记忆状态与过期阻断，不扩大既有访问范围|

TASK-165。严格 TDD 和三组回归，冷启动两页并实际验收补充、试填、提问、刷新与恢复，完成编号链接复核。

仅测试合成目录和离线客户。输入中额外限制应重新提问。试填参数不是设备实际能力或推荐值。回退时可移除试填并恢复原完整问句和短值入口。 memory_preview.py 仅在复现交付缺陷时修改。

## 受托启动

2026-12-27，Codex 依据本次授权通过本地 5 项，开始时任务 0/5，材料 4/4，严格校验 26/26。编号承接 SPEC-056、SC/TEST-180、TASK-160。新增范围另行复核。

## 补审

实测 1080p7 5Hz 会被错误拼成 1080p75Hz。旧检查把模式中的 p 当成型号前缀，误放过刷新率首位后的空白。补审受控 B1 共用的数值保护，仅拒绝原来被错误拼合的数值和 Hz 单位，保留 S2 后接模式、数字与单位间隔和现有入口的合法输入，默认固定查询图不变。

|任务|规格及场景|验证|涉及文件|验收条件|
|---|---|---|---|---|
|TASK-166|SPEC-057 / SC-185|TEST-185|processor/query_process/agent/routing.py、test/query/test_b1_mode_boundary.py|test_b1_mode_boundary。单轮解析、候选服务校验、多轮补全均拒绝破碎数值与单位，保留合法间隔与完整三位刷新率|

补审由 Codex 依据同次委托独立通过，先复验上述场景再做最终全套验收。回退可按文件停用补充能力，保留原入口和已有保护。

## 补审

浏览器验证发现缺扩展坞时填 75Hz 虽已撤销旧条件，提示却跳到单品 A1，用户不清楚怎么继续。对本机多轮页里错位的单个型号或参数，说明原待补项和重发方式，无额外取证、无保留。SC-185 同时覆盖拆开的中文「赫 兹」，已复现错误的 yes 和错误暂存刷新率。

|任务|规格及场景|验证|涉及文件|验收条件|
|---|---|---|---|---|
|TASK-167|SPEC-057 / SC-186|TEST-186|processor/query_process/memory/dialog.py、test/query/test_fill_mismatch.py|test_fill_mismatch。不沿用旧条件，不以泛化单品例子误导，提示原待补项和重发完整问题，正常换题与问候不受影响|

补审由 Codex 依据同次委托独立通过，先复验上述场景再做最终全套验收。回退可按文件停用补充能力，保留原入口和已有保护。
