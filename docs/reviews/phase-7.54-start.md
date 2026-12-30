# Phase 7.54 · 商品身份与写入确认

2026-12-27，Codex 依据[本次委托](delegation-2026-12-27.md)受托批准。关联 PRD-001 B1、ADR-006、011、012、SPEC-095、SC/TEST-309 至 312、TASK-326 至 330。

[提案](../../openspec/changes/archive/2026-12-27-guard-product-recognition/proposal.md) · [设计与回退](../../openspec/changes/archive/2026-12-27-guard-product-recognition/design.md) · [增量](../../openspec/changes/archive/2026-12-27-guard-product-recognition/specs/product-import-identity/spec.md) · [任务与文件](../../openspec/changes/archive/2026-12-27-guard-product-recognition/tasks.md)

## 范围

此前识别异常会让同名文件覆盖商品归属，商品向量失败或写入未确认也不会阻断。批准在原节点依次核对来源、模型响应和启用的商品集合。商品集合保留原字段类型、自动生成的字符串主键和可选配置。保留已接受的模型、提示、上下文窗口、图谱替换范围和默认查询图。不访问真实业务库、外部模型和用户资料。

## 判据

逐组先观察旧代码的失败，修复后同组复验。覆盖真实图与任务状态，核对系统异常不带出正文和底层错误。以本机 BGE 和 PyMilvus 编解码分别核对合成输入，不写库。完成开发及恢复目录两套基础与插件回归、规格和文件审计。识别准确率、远端写入、同商品版本并存和跨库原子性保留待验。失败时暂停导入并核对已有写入，可退回 [7.53](phase-7.53-end.md)。

## 受托复审

识别和图谱抽取都只读取 content。明确截断的回复仍可能含单行型号或可解析的实体 JSON，继续写入会造成错误归属或替换。受托批准扩展 SC-310 与 SC-312。将 agent/model.py 已有的纯文本终态校验等价提取到 knowledge/tools/model_response.py，保留原导入路径、预算和查询逻辑。商品名称外层文本最多 393212 字节，足够表示 65535 个 ASCII 字符全部写成 JSON Unicode 转义的情况。图谱沿用原有解析范围，显式未完成直接终止，不额外请求。已有无元数据的普通替身兼容，真实 LangChain 消息必须有完成标记。补测正常方括号后缀。模型提示、已有空答和传输失败重试上限不变。
