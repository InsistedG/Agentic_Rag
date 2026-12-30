# Phase 7.73 · 验证真实 Markdown 切片经本机混合检索与重排后的双频证据

2026-12-27，Codex 依据[委托](delegation-2026-12-27.md)受托批准以下本地范围。用户未亲自验收。

[提案](../../openspec/changes/archive/2026-12-27-measure-markdown-mode-evidence/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-measure-markdown-mode-evidence/design.md) · [增量](../../openspec/changes/archive/2026-12-27-measure-markdown-mode-evidence/specs/markdown-mode-experiment/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-measure-markdown-mode-evidence/tasks.md)

PRD-001 B1、ADR-006、007、012，SPEC-113，SC/TEST-366 至 368，TASK-401 至 404。

以上版 7.72 为父，仅生成本机 codex/agentic-rag-markdown-probe-verified，不推送。

仅在独立命令 --markdown 运行。七个合成型号 H1、D1、D2、D3、D5、S1、S2 各五份短 Markdown，经真实切片器生成 35 片。第二片以同型号一级手册标题开头，先列 1080p 60Hz，再列 75Hz。D3 仅列 60Hz，D5 同一片含两条 75Hz 相反证据。其余四片分别描述线缆、电源、售后和包装。型号与十进制片号由合成目录指定。冻结双频实验除接口对比外的八题。固定问题和首轮目标，不涉及上传、识别型号、补查、页面或默认服务。只用本机 CPU 权重和一次性 Lite，保持原有模型实验与页面独立。

同一题只检索与重排一次，按同一证据池和排序比较 read_mode_paragraphs 关闭和开启。14 个不同查询目标，32 次有效检索，每次 5 条回执，160 条命中。关闭应全部缺证无引文。开启后 75Hz 的 D1、D2、D3、D5 依次为不可行、可行、缺证、冲突，60Hz 四题均可行。必须逐题核对 32 条必要引文出现位置、极性、片号、选中来源、绝对起止和整片摘要。运行错误、漏证、多引和错判均留在八题内并返回失败。失败则保留报告、阻止放量。开发与独立重放逐题对照，资源不足不并发加载权重。退回 7.72 即可回退。
