# Shopkeeper Brain · Agentic RAG

**[Phase 23 · 真实新商品盲测](knowledge/evaluation/reports/phase23/index.html)**　12 份官方手册、100 题三版两轮，600 个位置完成。默认 72.5%，强对照 87.0%，新候选 86.5%。两位挑战者未通过全部预设门槛，保留当前默认。可切换 P035、P051、P052 核对规划失败、等价证据漏判与重量限制。[结果和费用](docs/evaluations/phase-23-blind.md) · [受托验收](docs/reviews/phase-23-end.md)。

**[Phase 22 · 限定反证对照](knowledge/evaluation/reports/phase22/index.html)**　切换设置页与条件，查看何时可用带限定的原句、何时必须拒答。另可查看 U06 缺失初选方向下的四种假设。当前已暂停，默认问答未切换。[整体进度](docs/STATUS.md) · [逐项评测](docs/evaluations/phase-22-qualified.md)。

**[Phase 21 · 长片补证前后](knowledge/evaluation/reports/phase21/index.html)**　查看 U09 的分问证据怎样补回，也可切换到 U08 检查排名后移。两轮真实只读检索完成，默认问答未切换。[逐项评测](docs/evaluations/phase-21-passages.md) · [受托验收](docs/reviews/phase-21-end.md)。

**[Phase 17 · 新原句与同目录新事实](knowledge/evaluation/reports/phase17/index.html)**　真实问答第一轮 14、17、7 问通过，第二轮出现 6 个故障、8 个未执行。合成原句 44、27、28 问通过，保留默认。[评测](docs/evaluations/phase-17-live.md) · [受托验收](docs/reviews/phase-17-end.md)。

**[Phase 16 · 证据能回答问题吗？](knowledge/evaluation/reports/phase16/index.html)**　用已见合成题的相同模型判断复核，43/48 → 47/48，零新增调用。可对照原文、改票或切换初选反证。默认不变。[回放记录](docs/evaluations/phase-16-replay.md) · [受托验收](docs/reviews/phase-16-end.md) · [现行规格](openspec/specs/manual-answer-fields/spec.md)。

**[Phase 15 手册复核对照](knowledge/evaluation/reports/phase15/index.html)**　点击 K20B，可查看相同原句怎样被三版复核器判成不同结果。48 个合成问法实测候选通过 43，仍有 1 次错误肯定。保留默认问答。[实测说明](docs/evaluations/phase-15-live.md) · [受托验收](docs/reviews/phase-15-end.md)。

**[Phase 14 约束推理实验室](knowledge/evaluation/reports/phase14/index.html)**　试试把 10A 档的测量时间从 30 秒调到 31 秒，或切换到未指定档位。合成实验离线运行。真实手册 20 题两轮，默认、Phase 13、Phase 14 各通过 24、30、20 题次。保留默认 Agent。[逐题分析](docs/evaluations/phase-14-live.md) · [受托验收](docs/reviews/phase-14-end.md)。

**[Phase 13 验收报告](knowledge/evaluation/reports/phase13/index.html)**　同一批 20 道手册问题各测两轮。默认 Agent、Phase 12、Phase 13 分别通过 26/40、34/40、36/40。新候选两轮均漏判 WLAN 型号范围和万用表测量时限，保留默认 Agent。可离线打开报告，从「决策评测」进入 R03 查看原片和判断过程。[实测说明](docs/evaluations/phase-13-live.md) · [受托验收](docs/reviews/phase-13-end.md) · [项目交接](docs/STATUS.md)。

**按常见写法试一次**　把「H1 通过 D2 同时连接 S1 和 S2，1080p@75Hz 可行吗？」填进[设备核验](http://127.0.0.1:18770/front/chat.html)。也可在[多轮页](http://127.0.0.1:18765/front/chat.html)先用「扩展坞」代替 D2，随后回复「D1」，再发「更正为 D2」。

双击 [start-bge-preview.cmd](start-bge-preview.cmd) 启动本机重排，首次等待模型预热。只需检查当前服务时，可在项目根目录运行 `./start-bge-preview.cmd --check`。

**[本机 BGE 工作台](http://127.0.0.1:18770/front/chat.html)**　选 D1、D2、D3、D5 分别查看不可行、可行、资料不足和冲突。仅支持 1080p 75Hz。合成手册，BGE-M3 启动时预编码，每次提交实时检索与重排。规划和 HyDE 仍用模拟结果。[实测与限制](docs/reviews/phase-7.55-end.md)。

**本机可用版本**　[核验记录与恢复步骤](docs/reviews/phase-7.58-end.md)对应本地分支 `codex/agentic-rag-display-verified`。开发目录为 `codex/agentic-rag` 独立工作树，保留相对于 GitHub 基线 `5962915` 的未提交差异。单独检出基线缺少本轮候选和启动器。使用本地分支或完整恢复包，先核对[工作树与版本](docs/STATUS.md)。

项目使用 FastAPI 和 LangGraph，支持导入 PDF、Markdown 及包含 Markdown 的 ZIP。默认查询先确认商品，必要时进入向量、HyDE、知识图谱和 Web 四个分支，汇合后经过 RRF、重排和回答生成。[Web 分支](knowledge/processor/query_process/nodes/web_search_mcp.py)默认跳过外发。只有原问与改写后的问题去除首尾空白后相同，且精确命中服务端公开清单，才允许外发。

独立的 Agentic RAG 候选只用向量、HyDE 和知识图谱。它按任务规划检索、核验必要条件，按证据缺口补查和有限重规划。多轮页可以记住已确认的设备，再查时重新检索。常规预览使用合成客户端，本机 BGE 页单独加载权重。另已实测本机 BGE 编码与重排，见[工作台交付](docs/evaluations/phase-7.44-delivery.md)和[手册表格实验](docs/evaluations/phase-7.48-tables.md)。外部 LLM、真实商品保留集与生产接入仍待验证。

## 在 Windows 上试用

[手册对照实验](http://127.0.0.1:18769/front/compare.html)展示五道合成问题的本机 BGE 实测回放。试选 D2，展开两份回答，查看反向说明如何影响补查和引用。独立启动方法见[对照页验收](docs/reviews/phase-7.52-end.md)。

按[离线环境说明](docs/engineering/agent-checks.md)准备 Python 3.12。双击 [start-workbench-preview.cmd](start-workbench-preview.cmd) 打开单轮工作台。准备好恢复插件后，双击 [start-agent-preview.cmd](start-agent-preview.cmd) 打开多轮与恢复两页。预览只监听本机，使用虚构设备和合成手册。服务有效期为 24 小时，过期后可再启动。请勿输入个人信息。

- [单轮设备核验](http://127.0.0.1:18767/front/chat.html)　输入“A1 和 B2 接口有什么区别？”核对来源。选择 H1 / D2 / S5 / S6、1080p、75 Hz，可查看两次补查与重新规划。每次核验独立执行。
- [多轮咨询](http://127.0.0.1:18765/front/chat.html)　点“咨询双屏接法”，先发“D2？”再发“D2”。也可以试填 D4、D3 或 D5，主动发送后在结论下展开“核验过程”。三种样例分别展示补查后否决、资料不足和反证冲突。
- [任务恢复](http://127.0.0.1:18766/front/chat.html)　选择 D1 或 D2，勾选交付前暂停，启动后刷新，再恢复或取消。只恢复已经核验的交付，进程重启后旧身份可能失效。

## 开发入口

[导入演示](http://127.0.0.1:18768/front/import.html)使用独立进程。可同时试用完成、失败和失联三种情况。无实际上传，启动方式见[导入验收](docs/reviews/phase-7.47-end.md)。

[当前运行架构与三分钟复验](docs/architecture/local-agent-runtime.md)按真实调用关系区分默认图、三个咨询与恢复宿主及两个独立演示页。

- 先读 [协作规则](AGENTS.md)、[项目状态](docs/STATUS.md) 和 [文档导航](docs/README.md)。
- [统一编号](docs/engineering/identifiers.md) 关联业务需求、架构决策、行为规格、场景、任务和测试。参见 [工程阶段的实际对照表](docs/reviews/phase-0.5.md)。
- [源码审计](docs/SHOPKEEPER_BRAIN_2.0_IMPLEMENTATION_PLAN.md) 记录当时的工作树现状、问题和备选升级路线。当前批准范围以交接记录与用户决定为准。

## 本地检查

查询回归使用[离线直接依赖](knowledge/test/query/requirements.txt)。运行方法、版本边界和插件检查见[工程命令](docs/engineering/agent-checks.md)。仅在已准备的独立环境中运行以下命令，成功也不会开放生产发布。

```powershell
& .\start-workbench-preview.cmd --check
& .\start-agent-preview.cmd --check
```

第一条检查单轮页，第二条检查多轮与恢复页。服务未启动时先使用 `--no-open`。完整查询回归另用工程命令中的组合验收。

实际导入和业务服务另需[项目依赖](knowledge/requirements.txt)、模型接口、存储和独立数据环境。真实 BGE 编码与重排还需对应的模型包、权重和设备环境。配置入口见 [导入配置](knowledge/processor/import_process/config.py) 与 [查询配置](knowledge/processor/query_process/config.py)。请通过本地环境变量提供访问参数，不要提交凭证、连接串、用户消息或导入原件。清库脚本有模块级副作用，不要导入或作为测试运行。

## GitHub 基线

[公开仓库](https://github.com/InsistedG/Agentic_Rag) 从独立初始提交开始。旧提交历史、本机设置、虚拟环境和临时数据不随仓库分发。历史报告中的基点指向当时的本地工作树。公开仓库的新开发从 `main` 分支创建工作分支，避免把旧仓库历史合入公开分支。继续本轮候选开发时，先核对上方的本机交接说明，保留工作树中的未提交和未跟踪文件。
