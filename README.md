# Shopkeeper Brain · Agentic RAG

产品手册的导入与问答项目。当前版本使用 FastAPI 和 LangGraph，支持 PDF、Markdown 及包含 Markdown 的 ZIP。查询先确认商品，必要时并行检索向量、HyDE、知识图谱和 Web，汇合后经过 RRF、重排和回答生成。

本仓库保存向 Agentic RAG 演进前的工程基线。规划中的智能决策与记忆能力仍需单独审议。

## 开发入口

- 先读 [协作规则](AGENTS.md)、[项目状态](docs/STATUS.md) 和 [文档导航](docs/README.md)。
- [统一编号](docs/engineering/identifiers.md) 关联业务需求、架构决策、行为规格、场景、任务和测试。参见 [工程阶段的实际对照表](docs/reviews/phase-0.5.md)。
- [源码审计](docs/SHOPKEEPER_BRAIN_2.0_IMPLEMENTATION_PLAN.md) 记录当时的工作树现状、问题和备选升级路线。当前批准范围以交接记录与用户决定为准。

## 本地检查

项目使用 Python 3.12。请在独立环境中根据 [依赖清单](knowledge/requirements.txt) 准备依赖并安装 pytest。依赖清单没有完全锁定，部分模型与设备依赖需要按本机环境配置。以下命令在仓库根目录、已激活的 Python 环境中运行。

```powershell
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = "1"
python -B -m pytest -q -p no:cacheprovider knowledge/test/query
```

这些测试覆盖会话记忆工具及降级路径。实际服务需要模型接口、存储和独立数据环境。配置入口见 [导入配置](knowledge/processor/import_process/config.py) 与 [查询配置](knowledge/processor/query_process/config.py)。请通过本地环境变量提供访问参数，不要提交凭证、连接串、用户消息或导入原件。清库脚本有模块级副作用，不要导入或作为测试运行。

## GitHub 基线

[公开仓库](https://github.com/InsistedG/Agentic_Rag) 从独立初始提交开始。旧提交历史、本机设置、虚拟环境和临时数据不随仓库分发。历史报告中的基点指向当时的本地工作树。新开发从 GitHub 的 `main` 分支创建工作分支，避免把旧仓库历史合入公开分支。
