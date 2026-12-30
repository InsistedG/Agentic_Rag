# Phase 7.48 · 手册表格与证据异议

2026-12-27，Codex 依据[本次委托](delegation-2026-12-27.md)受托复审批准。PRD-001 B1，ADR-006、007、010、012，SPEC-091。开发树 codex/agentic-rag，基点 5962915。核对 SC/TEST-293 至 296，TASK-306 至 310。

[提案](../../openspec/changes/archive/2026-12-27-preserve-manual-table-evidence/proposal.md) · [设计及回退](../../openspec/changes/archive/2026-12-27-preserve-manual-table-evidence/design.md) · [增量规格](../../openspec/changes/archive/2026-12-27-preserve-manual-table-evidence/specs/manual-table-evidence/spec.md) · [逐项任务](../../openspec/changes/archive/2026-12-27-preserve-manual-table-evidence/tasks.md)

## 边界

离线实测默认 1000/300/1，单行 USB 和 2 丢失。跨行型号列与两列接口组合可能合并首条有效数据。相邻 D1 和 D2 的标题及内容错绑。同条件注意行中的完整反句无法拦截单侧结论。批准修改 knowledge/processor/import_process/nodes/document_split_node.py 的表格与短段处理，knowledge/processor/query_process/agent/grading.py 仅修改异议入口。单独评估商品识别上下文变化，不把多型号整份资料写入单一型号。测试与模型探针均限 knowledge/test/query 下任务表所列文件。更新导入架构、交接、导航、评测与验收记录。不改页面、接口、旧样本、默认图、数据库和依赖。

## 预注册的本机验证

本机 BGE-M3 和 bge-reranker-large，CPU FP32，真实分块、编码、查询与重排，内存近邻检索，合成 ID 与归属，不运行商品识别模型。沿用旧 9 型号、每型号 5 片和 5 问。仅在独立副本替换以下位置，位置从 0 开始。A1[1] 为 USB-A 与 2，B2[1] 为 USB-C 与 2。D1[2] 注意行给出同模式肯定，D2[2] 注意行给出同模式否定，均与原片相反。D3[2] 仅列 HDMI 与 VGA 接口。D5[2] 为 60Hz 注意行。上述六个位置均由单行 HTML 表经真实切分获得。D1、D2、D3 预期 unknown，D5 conflict，接口对比 unknown。表格不能作为直接引文，不可仅凭冲突一侧给出确定判断。六行内容、单位、型号与位置须全部保留，逐项报告融合、重排与入选名次，不将未入选当作命中。旧 45 片单独验证，保留原五题与指标。验证不依赖命中率提升。两套目录回归、严格规格、模型实测及归档复核均需通过。

## 受托复审

独立交叉检查复现了游离单元、无表头型号行误配、章节分段号与真实标题重名、重叠句消除表格行首，以及图注或无标点引言导致的异议漏判。批准在同一 SC-293 至 295 范围内增加这些反例和最小修复。仅在分段重叠时保护表格行界，不改变长文本切分器、分段编号和公开字段。保留原冻结样本及全部判据。
