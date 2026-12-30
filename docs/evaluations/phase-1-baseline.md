# Phase 1 · 隔离基线与候选对照

2026-12-26，执行者 Codex，用户批准 v1.1。Change 为 establish-reliable-rag-baseline。基线为 codex/agentic-rag 的 `596291512d501ca633f84f9c3893fff30e5e7056`，业务代码无差异，另有审批文档。Windows、Python 3.12.8、pytest 9.0.3、LangGraph 1.2.2、FastAPI 0.136.1、PyMongo 4.17.0。RAGAS 0.4.3 已安装，未调用真实裁判。

## 冻结清单 · SC-010 / TEST-010、SC-039 / TEST-039

- 原 [mixed](../../knowledge/evaluation/data/testset_mixed.json) SHA-256 `5c8a209659d015f0387dfa6d61489947eeea70e1bc2b55c135389276c975d23b`。原提示词 SHA-256 `ade44e8730c41d1f171d872b170138eb5e2829dc93782b8fa72053f4ca09650a`。25 题金标仅检查无损传递，无获准真实索引映射。
- 固定 [夹具](../../knowledge/test/query/conftest.py) 和 [特征测试](../../knowledge/test/query/test_query_baseline.py)，实际编译图、融合、重排降级、格式化和 API，四路固定返回、确定性模型、记忆与写入替身。禁外联，Windows 事件循环只允许标准库内部 socketpair。以输出提示词中标记计数为两侧共同观察口径，非真实效果。未启用外部追踪。单进程，逐题一次，无随机模型、付费或网络。实际向量与 HyDE 上限原代码均 10，RRF 源码默认 k=60、KG/Web=0.7，上下文 12000 字符。
- 判据依 [启动单](../reviews/phase-1-start.md)。非目标字段、分支、事件、消息数量不退化，目标修复需逐例解释。无真实模型、服务、知识库、GPU 或价格条件，Token、真实耗时分位、吞吐、费用和 B1 结论均待验证。
- 仓库根使用启动单中解释器与离线参数。原有测试 10 passed in 7.70s。追加 `knowledge/test/query/test_query_baseline.py -s` 运行 2 passed in 8.45s。首次隔离器误拦 Windows 内部 socketpair，限定白名单后重跑。环境问题不计 RED。

| 基线样本 | 动作与来源 | 实际入模 A / W 次数 | 调用与响应 |
|---|---|---|---|
| 缺型号 | 确认 → 输出，追问 | 0 / 0 | 零检索与正文生成，助手记录一次 |
| 明确 D | 向量片 41，重复网页 W，HyDE 与 KG 空 | 1 / 2 | 四路各一次，模型一次，助手一次，返回 ok |
| HTTP D | 同步和流式成功 | 同一夹具 | 同步含 message、session_id、status、answer、error。流式含 message、session_id、task_id，队列含 progress、node_log、delta 和唯一 final |

## TASK-022 · 配对回放结果

2026-12-26 在同一台 Windows 主机运行。候选提示文件 SHA-256 为 `956defaaa08ea1704c4aea169030d4ec44f4c0a72193e065c54f00b2d603c980`。商品提取提示增加主体、配件和承接追问的约束。提取与对齐使用固定响应，此实验无法判断新提示的语义效果。

**结论**　25/25 对均有相同业务动作、调用次数和确定性回答。每题两侧各有一条合成本地切片 A 入模。合成网页 W 从每题两次变为一次，符合 SC-019 至 SC-021。缺少型号的直接追问样例也核对了原路径，四个检索节点均未执行。缺失真实召回映射、模型、评判和成本数据，真实质量与性能待验证。

### 试验边界

- 只读使用 mixed 的 25 个原始输入，按原文件顺序编号。固定商品 D。Vector 返回片 41，HyDE 与 KG 正常空。Web **直接替换节点实现**，向两图各送入两份相同的网页，未启用真实 Web。重排模型固定不可用，生成器固定返回 ok。对照以模型调用边界实际提示中的标记次数为准。该组不用于判断商品识别或召回正确率。
- 旧图从上述起始提交在 Python 进程内加载查询包，候选图来自工作树。使用相同解释器、夹具、题序、时钟与统计方式，单进程串行逐题各一次。基线与候选各执行 2 个测试，分别为 2 passed in 9.06s 和 2 passed in 8.71s，退出码均为 0。旧图、候选图都使用真实 LangGraph 拓扑。历史、模型、存储、四路及网络边界由夹具隔离。
- 下表每行共同记录为两侧均 answer，两侧四路各一次，生成一次，助手消息一次。图错误、超时、付费请求和实际持久化写入均为 0。SC-032 合并了原用户消息的插入与二次更新，持久化替身现在只收一次用户写入。查询服务的正式默认策略仍会跳过未获许可的 Web。分支超时、失败和澄清另见[验收逐项记录](../reviews/phase-1-end.md)。
- 每题的真实 Token、费用、首段耗时、完整命中率和 Recall@10 均未知。三项真实 RAGAS 均未启动，各侧有效 0/25，共同有效 0/25。固定裁判矩阵另测有效数 25/25 和 5/25 的均值均为 0.8，0/25 时均值缺失。这些数字仅验证评分程序。
- 时钟为 `perf_counter`，计量同步图调用边界，毫秒。最近秩 p50 / p95 旧图 3.318 / 3.707，候选 4.068 / 4.739。本次候选 p50 增加约 0.750 ms。包含线程调度与状态处理，单次小样本无法归因或外推线上延迟。旧图既有的控制台输出由测试捕获后丢弃。

| 题序 | 旧图 A / W | 候选 A / W | 旧图 ms | 候选 ms |
|---|---|---|---|---|
| 1 | 1 / 2 | 1 / 1 | 4.646 | 5.346 |
| 2 | 1 / 2 | 1 / 1 | 3.417 | 4.332 |
| 3 | 1 / 2 | 1 / 1 | 3.280 | 4.153 |
| 4 | 1 / 2 | 1 / 1 | 3.401 | 3.967 |
| 5 | 1 / 2 | 1 / 1 | 3.257 | 4.351 |
| 6 | 1 / 2 | 1 / 1 | 3.301 | 3.904 |
| 7 | 1 / 2 | 1 / 1 | 3.484 | 4.038 |
| 8 | 1 / 2 | 1 / 1 | 3.180 | 4.149 |
| 9 | 1 / 2 | 1 / 1 | 3.122 | 4.068 |
| 10 | 1 / 2 | 1 / 1 | 3.380 | 3.897 |
| 11 | 1 / 2 | 1 / 1 | 3.581 | 4.127 |
| 12 | 1 / 2 | 1 / 1 | 3.389 | 3.926 |
| 13 | 1 / 2 | 1 / 1 | 3.307 | 4.107 |
| 14 | 1 / 2 | 1 / 1 | 3.144 | 3.914 |
| 15 | 1 / 2 | 1 / 1 | 3.325 | 4.075 |
| 16 | 1 / 2 | 1 / 1 | 3.433 | 3.995 |
| 17 | 1 / 2 | 1 / 1 | 3.157 | 4.739 |
| 18 | 1 / 2 | 1 / 1 | 3.062 | 3.926 |
| 19 | 1 / 2 | 1 / 1 | 3.326 | 4.069 |
| 20 | 1 / 2 | 1 / 1 | 3.318 | 4.043 |
| 21 | 1 / 2 | 1 / 1 | 3.142 | 4.241 |
| 22 | 1 / 2 | 1 / 1 | 3.707 | 3.863 |
| 23 | 1 / 2 | 1 / 1 | 3.304 | 4.162 |
| 24 | 1 / 2 | 1 / 1 | 3.317 | 3.892 |
| 25 | 1 / 2 | 1 / 1 | 3.423 | 4.062 |

### 复现

在仓库根使用 [启动单](../reviews/phase-1-start.md) 的 Python 3.12 环境和下方命令。只读取既定提交的查询包，不切换分支。输出只包含序号、A 和 W 次数及耗时。重复时按实际时间报告，避免把首次固定响应结果解释为质量评测。

```powershell
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'
$env:PYTHON_DOTENV_DISABLED='1'
$env:LANGSMITH_TRACING='false'
$env:LANGCHAIN_TRACING_V2='false'
$env:HF_HUB_OFFLINE='1'
$observer = @'
import importlib.abc, importlib.util, pathlib, subprocess, sys, pytest

class OriginalGraph(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.startswith("knowledge.processor.query_process."):
            file = pathlib.Path(fullname.replace(".", "/") + ".py")
            if file.is_file():
                return importlib.util.spec_from_file_location(fullname, file, loader=self)

    def exec_module(self, module):
        file = pathlib.Path(module.__file__).relative_to(pathlib.Path.cwd()).as_posix()
        rev = "596291512d501ca633f84f9c3893fff30e5e7056"
        source = subprocess.check_output(["git", "show", rev + ":" + file])
        exec(compile(source, file, "exec"), module.__dict__)

if sys.argv[1] == "base":
    sys.meta_path.insert(0, OriginalGraph())
raise SystemExit(pytest.main(["-q", "-p", "no:cacheprovider", "--show-capture=no", "--tb=short",
                              "knowledge/test/query/test_query_baseline.py", "-k", "paired_replay or paths"]))
'@
foreach ($side in 'base','candidate') {
    $observer | & $py -B - $side
    if ($LASTEXITCODE -ne 0) { throw "回放失败 $side" }
}
```

### 依赖可达性单列

用户随后允许检查并开启 VMware 中间件。Windows 宿主机确认 shopkeeper 虚拟机和 VMware Tools 已在运行，未重启。Milvus 健康端点返回 200 / OK。MinIO 的 live、ready 和控制台、Attu、Neo4j HTTP 均返回 200。Bolt 端口可连，MongoDB 管理命令 ping 返回 1。etcd 没有映射至宿主机，未取得来宾进程清单，未独立检查。以上探针未用于回放，未查询业务记录、写入、变更 schema 或清理数据。未验证实际版本、认证、映射、跨库删除和模型质量。

## TASK-022 · 退回修正后的配对复验

2026-12-26 复用上方的复现命令、原图提交、候选工作树和冻结题集。原图和修复版各执行 2 项测试，分别耗时 9.19 秒和 8.81 秒，均退出 0。选择器仅运行 paths 和 paired_replay，两侧各排除 1 项 HTTP 测试。候选 HTTP 测试已包含在本次全量回归中。

25/25 对均通过。每题四路各调用一次，生成、助手记录各一次，固定回答一致。下表 A / W 为实际入模合成片段次数，耗时按图调用计。最近秩 p50 / p95 分别为原图 3.279 / 3.585 ms，修复版 4.197 / 4.793 ms。旧图与修复版均为单次离线测量，无法据此推断线上时延。真实裁判各指标均为 0/25 有效，付费调用为 0，真实 Token 和费用未测。故障注入单列在验收单第六节。

<details>
<summary>展开查看此次配对复验的逐题记录</summary>

| 题序 | 原图 A / W | 修复版 A / W | 原图 ms | 修复版 ms |
|---|---|---|---|---|
| 1 | 1 / 2 | 1 / 1 | 4.782 | 4.793 |
| 2 | 1 / 2 | 1 / 1 | 3.553 | 4.225 |
| 3 | 1 / 2 | 1 / 1 | 3.504 | 4.241 |
| 4 | 1 / 2 | 1 / 1 | 3.291 | 4.841 |
| 5 | 1 / 2 | 1 / 1 | 3.141 | 4.513 |
| 6 | 1 / 2 | 1 / 1 | 3.235 | 4.198 |
| 7 | 1 / 2 | 1 / 1 | 3.312 | 4.122 |
| 8 | 1 / 2 | 1 / 1 | 3.037 | 4.085 |
| 9 | 1 / 2 | 1 / 1 | 3.133 | 4.118 |
| 10 | 1 / 2 | 1 / 1 | 3.585 | 3.984 |
| 11 | 1 / 2 | 1 / 1 | 3.302 | 4.153 |
| 12 | 1 / 2 | 1 / 1 | 3.151 | 3.806 |
| 13 | 1 / 2 | 1 / 1 | 3.293 | 4.408 |
| 14 | 1 / 2 | 1 / 1 | 3.216 | 4.110 |
| 15 | 1 / 2 | 1 / 1 | 3.190 | 4.290 |
| 16 | 1 / 2 | 1 / 1 | 3.279 | 4.375 |
| 17 | 1 / 2 | 1 / 1 | 3.160 | 4.787 |
| 18 | 1 / 2 | 1 / 1 | 3.130 | 3.976 |
| 19 | 1 / 2 | 1 / 1 | 3.304 | 4.130 |
| 20 | 1 / 2 | 1 / 1 | 3.338 | 3.840 |
| 21 | 1 / 2 | 1 / 1 | 3.068 | 4.138 |
| 22 | 1 / 2 | 1 / 1 | 3.504 | 3.980 |
| 23 | 1 / 2 | 1 / 1 | 3.220 | 4.197 |
| 24 | 1 / 2 | 1 / 1 | 3.210 | 4.300 |
| 25 | 1 / 2 | 1 / 1 | 3.283 | 4.323 |

</details>
