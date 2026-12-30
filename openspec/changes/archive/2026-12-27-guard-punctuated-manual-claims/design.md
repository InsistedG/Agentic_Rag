# 手册状态和问答段落的标点边界

## Context

在合成多轮入口，D2 的作废标题加上感叹号，或在同条件反向原句前加一句问话，原先被排除的资料会被当成可行，随后 D2 写入会话目标。影响 B1 的兼容性判断与后续重查。

## Goals / Non-Goals

基于 7.31 本机候选，按上述六例复测，要求两种模式各 6/6，错误确定结论和错误目标写入均为零。保留 SC-138 与 SC-195 至 198 的原有判据。无模型、提示词、默认图、依赖、真实资料、界面或上线门槛变化。未通过时保持候选关闭，仅回退本次标题与异议解析改动并保留反例。

## Decisions

在已有的明确作废、撤回及错误示例判据中识别中英文感叹号。在异议检查中识别问句之后的独立反向陈述，问句本身不能成为证据或异议。保持原片与坐标，不放宽直接作证的规则。

### TASK-244 识别带感叹号的作废声明

knowledge/processor/query_process/retrieval/evidence.py、knowledge/test/query/test_title_punctuation.py。明确禁用的标题不进入有效证据，同片不同顺序仍排除。未作废、作废记录、如何撤回以及单纯提问不误伤。

### TASK-245 问句之后的独立异议

knowledge/processor/query_process/agent/grading.py、knowledge/test/query/test_question_dissent.py。同条件反向陈述只阻断单侧结论，覆盖两种极性和选中或落选。问句本身、示例、已撤回或错模式不干扰。

### TASK-246 答案和会话回归

knowledge/test/query/test_punctuation_delivery.py、docs/evaluations/phase-7.32-comparison.md。同步和 SSE 均拒绝错误肯定或否定，保留独立商品依据，不泄露无效原片，不写入错误目标。正常对照仍可回答。

## Risks / Trade-offs

只扩展明确状态的排版，无效原片不得靠更换渠道复活。保留旧图投影。

不得把疑问当成肯定句或否定句。保留原有换行和相邻声明约束，不将整段放宽为直接证明。

先通过真实多轮宿主和替身客户端记录两种模式各六项对照，分别覆盖 D2 作废、D1 错误示例、A1 作废、D2 与 D1 问后相反陈述及单纯反向疑问。仅前三种禁用标题与两种问后异议应降级。
