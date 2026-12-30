# Agent 候选离线检查

从仓库根目录使用 Windows PowerShell，Python 3.12 和 Node.js。已验证版本为 Python 3.12.8、Node.js 24.14.1、OpenSpec 2.4.1。测试依赖见[基础清单](../../knowledge/test/query/requirements.txt)，用于合成客户端、FastAPI、LangGraph、PyMilvus 响应类型与 RAGAS ID 指标。清单固定直接依赖和已知的 PyArrow 二进制兼容版本，传递依赖和其他平台仍需在目标环境复验。

## 双屏会话实验室

[打开本机页面](http://127.0.0.1:18780/front/chat.html)。启动后运行八小时。到期后从包含本变更的工作树根目录执行第一条命令。第二条只检查，第三条按需启动但不打开浏览器。

```powershell
.\start-agent-preview.cmd --b1-lab
.\start-agent-preview.cmd --b1-lab --check
.\start-agent-preview.cmd --b1-lab --no-open
```

沿用[会话解释器选择](#在同一会话切换双频手册)，使用本机合成资料。无需 VMware 或模型文件。现有已匹配实例可复用。启动器核对进程和页面，无法判定 Python 修改是否已加载。进程与页面不匹配时不会接管。服务到期后结束，刷新页面开始新会话。

1. 默认 D1、75 Hz，点「开始核验」，查看扩展坞原片的图谱来源和 S1 的 HyDE 来源。点「改为 60 Hz」并再次提交，对比同一接法。
2. 换 D6 查看缺少可靠依据时还保留哪些原片。该模拟手册包含适用于所有显示模式的相反说明。
3. 分别选 D7 和 D8 并提交。额外的 HyDE 在 D7 模拟超时，在 D8 正常返回空结果。两者均有独立可用原片。检查「当前设备」，D8 可以点「再查一下」重新取证。
4. 点「忘记设备」只会填入问题。点「开始核验」并确认后，当前会话不再沿用设备。

型号旁的说明是预设试验条件。原片、结果、步骤和保存状态来自实际服务。详见[合成取证和边界](../evaluations/phase-7.99-b1-lab.md)。

## 双屏扩展坞对比

打开[本机对比页](http://127.0.0.1:18778/front/chat.html)。页面运行八小时。到期后从本工作树根目录运行第一条命令。第二条只检查服务，第三条在需要时启动但不打开浏览器。

```powershell
.\start-agent-preview.cmd --paired-display
.\start-agent-preview.cmd --paired-display --check
.\start-agent-preview.cmd --paired-display --no-open
```

沿用[手册会话的解释器选择](#在同一会话切换双频手册)，端口及启动锁独立。命令只复用来自本工作树、进程参数和页面均匹配的实例。修改宿主 Python 后要核实进程身份再重启，单看页面内容无法识别后端版本。

1. 方案 A 选 D1，方案 B 选 D2，75 Hz，点「开始对比」。主机、两台显示器均有依据，D1 的并用限制让整套接法不可行。
2. 把刷新率改为 60 Hz。确认旧片号消失，重新提交，两套均可行。
3. 选 D3 和 D5，切回 75 Hz，提交。检查缺证和冲突的差异。交换 A、B 后再次提交，查看原片是否跟随对应型号。

只支持合成手册和两档刷新率。规划、检索和重排用替身。一次只展示两套同时核验完的结果，不保存续问设备。改变条件会撤回显示，服务端可能仍在处理上次只读查询。[实测和边界](../evaluations/phase-7.91-paired-preview.md)。

## 双屏目录会话

打开[目录会话体验页](http://127.0.0.1:18777/front/chat.html)。独立服务运行八小时。服务到期后从本工作树根目录运行第一条命令。后两条分别只检查、启动或复用但不打开浏览器。

```powershell
.\start-agent-preview.cmd --catalog-session
.\start-agent-preview.cmd --catalog-session --check
.\start-agent-preview.cmd --catalog-session --no-open
```

使用与[双频手册会话](#在同一会话切换双频手册)相同的本机隔离解释器选择规则，独立锁和端口。命令不传递模型路径、代理、外部凭据。遇到其它进程占用或页面不匹配时停止，不接管该端口。

1. 用默认的 D1、75 Hz 点击「开始核验」。展开扩展坞原片。点击当前设备下的「改为 60 Hz」后再提交，对比同片中的两条依据。
2. 选择 75 Hz 和 D5 后提交，检查同片冲突。试 D3 的 75 Hz，查看缺少哪项依据。此时没有可沿用的设备。
3. 点击「暂不填型号」，提交后从当前设备下补 D2，再提交。点击「忘记设备」只会填入指令，提交并确认后才撤回设备。手写内容会保留，想换成预填示例可先「清空输入」。

新启动的目录会话每个会话最多受理 128 次提交。最后一轮仍可读取。下一次有效提交会提示会话已失效，撤下原设备和答案，保留本轮输入。补齐接法后再点「开始核验」即可重新开始。打开页面和查看当前设备不计次。改动前启动的进程保持原行为。[边界与实测](../evaluations/phase-7.92-turn-budget.md)。

只用合成资料，规划、检索和重排为替身。当前页只保留本轮结果和内存会话。刷新后重新开始，空闲 30 分钟后授权失效，待补条件最多保留五分钟。失败时检查当前设备后决定是否另行提交。[实测记录](../evaluations/phase-7.89-session-preview.md)。

## 选择解释器和检查范围

有现成独立环境时，可先把 `$env:RAG_CHECK_PYTHON` 设为对应 python.exe 的绝对路径。未指定时使用工作树内的 knowledge/.venv。此变量只影响下方 PowerShell，不会改动启动器或系统配置。新机器请先完成下节安装，再执行测试。

```powershell
$ErrorActionPreference = 'Stop'
$py = if ($env:RAG_CHECK_PYTHON) { $env:RAG_CHECK_PYTHON } else {
    Join-Path (Get-Location).Path 'knowledge\.venv\Scripts\python.exe'
}
if (-not (Test-Path -LiteralPath $py -PathType Leaf)) { throw '请先准备测试解释器' }
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
$env:PYTHON_DOTENV_DISABLED = '1'
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:LANGSMITH_TRACING = 'false'
$env:LANGCHAIN_TRACING_V2 = 'false'
$env:LANGCHAIN_TRACING = 'false'
$env:HF_HUB_OFFLINE = '1'
$env:HF_HUB_DISABLE_TELEMETRY = '1'
$env:RAGAS_DO_NOT_TRACK = 'true'
$env:PYTHONIOENCODING = 'utf-8'
$env:OPENSPEC_TELEMETRY = '0'
$env:DO_NOT_TRACK = '1'
function Invoke-AgentCheck {
    param([string]$Target='knowledge/test/query', [string]$Filter='')
    $selection = @()
    if ($Filter) { $selection = @('-k', $Filter) }
    $temp = Join-Path $env:TEMP ('rag-accept-' + [Guid]::NewGuid().ToString('N'))
    & $py -B -m pytest -q -p no:cacheprovider --tb=short --show-capture=no --basetemp $temp $Target @selection
    Write-Output "pytest exit = $LASTEXITCODE"
}
Invoke-AgentCheck knowledge/test/query/test_decision_receipt.py test_receipt
if ($LASTEXITCODE) { throw 'receipt checks failed' }
```

`Invoke-AgentCheck` 不带参数时只收集 knowledge/test/query。不要在项目根无选择收集。OpenSpec 校验独立于 Python，按[导航中的 CLI 步骤](../README.md)配置可执行命令，再运行 `& $os validate --all --strict --no-interactive`。

## 新环境准备

以下安装步骤可能访问包源，离线环境使用预先准备的可信 wheel 目录并为 pip 指定 `--no-index --find-links`。只在**新的空环境**执行。已有解释器或插件目录时先确认其来源及版本，不覆盖或清空。双击启动依赖 Windows 的 `py -3.12`，脚本与启动器还要用到 psutil。

```powershell
$ErrorActionPreference = 'Stop'
if (Test-Path -LiteralPath 'knowledge\.venv') { throw '请复用既有环境或选择新的目录' }
py -3.12 -m venv knowledge\.venv
if ($LASTEXITCODE) { throw 'venv creation failed' }
$py = Join-Path (Get-Location).Path 'knowledge\.venv\Scripts\python.exe'
& $py -m pip install -r knowledge/test/query/requirements.txt
if ($LASTEXITCODE) { throw 'base install failed' }
& $py -m pip check
if ($LASTEXITCODE) { throw 'dependency check failed' }
& $py -I -B -c "from importlib.metadata import version; assert version('ragas') == '0.4.3' and version('pymilvus') == '2.6.12'"
if ($LASTEXITCODE) { throw 'isolated runtime differs' }
```

三份清单首行声明 UTF-8，兼容 pip 24.3 在简体中文 Windows 下按 CP936 解码的默认行为。仅使用 wheel 的环境需提前准备与 Python 3.12 兼容的 crcmod 包，该包由 COS SDK 间接依赖。

PyArrow 27.0.0 的 Windows wheel 会在运行时拒绝 NumPy 1.26.4，即使 pip check 没有报错。清单已固定 PyArrow 23.0.1。安装后需要跑完下方插件组的真实 ID 评分子进程。RAGAS 0.4.3 必须装入执行 pytest 的解释器。观测组的子进程使用 `-I`，不继承 PYTHONPATH。PyMilvus 2.6.12 的内部响应类型参与离线回放。真实 BGE 路径另需 pymilvus.model、FlagEmbedding 以及对应权重与推理环境，本页不下载安装模型，也不运行真实导入或查询示例。

下列两个目录分别供[恢复插件](../../knowledge/test/recovery/requirements.txt)和[观测插件](../../knowledge/test/observability/requirements.txt)使用。基础解释器必须已具备同版 LangGraph、checkpoint 及其依赖。恢复清单同时约束基础图的两个版本，只将三个 SQLite 插件装到隔离目录，避免为插件覆盖基础依赖，随后检查完整组合。恢复插件供第二个预览使用。多轮预览可独立启动。

```powershell
$root = Join-Path (Get-Location).Path 'knowledge\temp_data\preview'
$sqliteDir = Join-Path $root 'sqlite'
$otelDir = Join-Path $root 'otel'
if ((Test-Path -LiteralPath $sqliteDir) -or (Test-Path -LiteralPath $otelDir)) { throw '已有插件目录，请先核对' }
$sqlitePins = @(Get-Content -LiteralPath 'knowledge/test/recovery/requirements.txt' -Encoding UTF8 |
    Where-Object { $_ -match '^(langgraph-checkpoint-sqlite|aiosqlite|sqlite-vec)==' })
if ($sqlitePins.Count -ne 3) { throw 'sqlite requirements changed' }
& $py -m pip install --no-deps --target $sqliteDir @sqlitePins
if ($LASTEXITCODE) { throw 'sqlite install failed' }
& $py -m pip install --no-deps --target $otelDir -r knowledge/test/observability/requirements.txt
if ($LASTEXITCODE) { throw 'otel install failed' }
$previousPath = $env:PYTHONPATH
try {
    $env:PYTHONPATH = "$otelDir;$sqliteDir"
    & $py -B -P -m pip check
    if ($LASTEXITCODE) { throw 'plugin dependencies differ' }
} finally {
    $env:PYTHONPATH = $previousPath
}
```

双击启动器默认使用上述工作树的解释器。启动前先检查本地 python.txt，已有文件优先于新建的工作树环境。另选环境时，可以在 Git 忽略的 `knowledge/temp_data/preview/python.txt` 中仅写入对应 python.exe 的绝对路径，使用 UTF-8 无 BOM。请勿写入其他参数。启动器仅给恢复进程附加 sqlite 子目录。冷启动前核对三个插件的版本、名称、RECORD 与实际导入位置，确认图和 checkpoint 来自基础解释器，并用内存数据库建表。旧目录若包含整份 LangGraph，请在新位置重新准备并核对，勿直接覆盖。运行 `& .\start-agent-preview.cmd --no-open` 可启动或复用两页，`& .\start-agent-preview.cmd --check` 只检查归属及页面，不新建服务。详见[本机使用说明](../reviews/phase-7.1-end.md)。

## 组合验收

复用已有环境时先按清单核对版本与依赖。`pip check` 检查解释器下全部已安装的包，若有冲突应单独记录并定位受影响的路径。已有环境的定向回归不能证明全新安装成功。

在同一 PowerShell 会话中设置第一节变量后执行。基础回归使用 Node.js 运行真实页面脚本。LOCAL_CHECKS 的七组数字是强制执行的位置数，总数以 pytest 为准。退出码非零、跳过或遗漏都不得通过。

[组合入口](../../knowledge/test/query/agent_acceptance.py)按完整路径和参数确认 43 项必测用例。D1 的“不可行”同时接受中文与 pytest 原生的 Unicode 转义。筛选前发现的用例、最终选择的用例和实际执行的用例必须逐项一致，每项须依次通过 setup、call 和 teardown。筛除、重复、收集失败、模块级跳过和预期失败均阻断验收。即使 pytest 返回零，组合入口仍可能返回非零。检查范围限本次实际发现的用例，无法识别在发现前已经移除的非必测文件。LOCAL_CHECKS 只输出分组计数和门槛结果，pytest 自身的错误文本仍需单独处理。

```powershell
& $py -B -m knowledge.test.query.agent_acceptance
if ($LASTEXITCODE) { throw 'local acceptance failed' }
```

插件组在独立进程运行，和基础组有重叠。命令包含 Phase 7.21 起额外指定的副作用交付与过期测试。Phase 7.31 在该范围内执行 426 项，不与基础组累加。已核实的其他插件路径可分别赋给 `$sqliteDir`、`$otelDir`。恢复激活变量及 PYTHONPATH 只在本段内临时使用。

```powershell
$previousPath = $env:PYTHONPATH
$previousRecovery = $env:RECOVERY_SQLITE_TEST
foreach ($dir in @($sqliteDir, $otelDir)) {
    if (-not $dir -or -not (Test-Path -LiteralPath $dir -PathType Container)) { throw '请先指定已核对的插件目录' }
}
try {
    $env:RECOVERY_SQLITE_TEST = '1'
    $env:PYTHONPATH = "$otelDir;$sqliteDir"
    $cases = (Get-ChildItem -Path knowledge/test/query/test_recovery*.py).FullName
    & $py -B -m pytest -q -s -p no:cacheprovider --tb=short --show-capture=no --basetemp (Join-Path $env:TEMP ('rag-accept-'+[Guid]::NewGuid().ToString('N'))) @cases knowledge/test/recovery knowledge/test/observability knowledge/test/query/test_agent_telemetry.py knowledge/test/query/test_agent_load.py knowledge/test/query/test_quality_gates.py knowledge/test/query/test_effect_delivery.py knowledge/test/query/test_checkpoint_expiry.py knowledge/test/query/test_store_expiry.py
    if ($LASTEXITCODE) { throw 'plugin acceptance failed' }
} finally {
    $env:PYTHONPATH = $previousPath
    $env:RECOVERY_SQLITE_TEST = $previousRecovery
}
```

[负载报告](../evaluations/phase-7-system.md)另列独立测量命令。真实模型、索引、线上性能和保留集质量按[评测协议](../evaluations/README.md)单独核验。以上全部通过也不开放生产发布。

## 服务端单轮候选入口

[查询工厂](../../knowledge/api/query_router.py)接受仅关键字参数 `query_runner`。不传时保持原固定图。[单轮宿主](../../knowledge/services/agent_query_service.py)仅由服务端组装，将受信目录、快照标识、检索配置和规划客户端固定在应用实例上。用户输入仅提供原问、会话和是否流式，不能选择运行器。单轮不读写问答内容，不自动继承上一轮型号。会话授权、历史与删除仍沿用原来的存储和身份域。

先按本页第一节配置环境，再从根目录运行有网络拦截的[进程内 HTTP 用例](../../knowledge/test/query/test_agent_query_host.py)。测试使用真实查询路由、会话检查、候选图、执行器与核验链，所有外部客户端和商品手册均为替身。下列例子可查阅工厂装配和请求断言，不会启动监听端口。

```powershell
Invoke-AgentCheck knowledge/test/query/test_agent_query_host.py test_agent_query_host
if ($LASTEXITCODE) { throw 'candidate integration failed' }
```

部署方需要提供 [B1Catalog](../../knowledge/processor/query_process/agent/catalog.py) 的 interfaces 型号元组及 layouts 接线元组。每条接线按主机、扩展坞、VGA 侧屏幕、HDMI 侧屏幕排列，表示可调查的接法。是否支持必须查手册。快照标识只用作证据归属，宿主未锁住外部索引，部署前还需证明目录与索引一致。显式应用各自认领 SSE 队列，默认实例沿用原有队列域。相同进程的外部客户端与存储仍可能共享。HyDE、图谱与向量节点可使用部署环境的模型和数据库，关闭 Web 不会自动断开这些连接。

默认应用没有启用这条路径。仅当宿主和外部依赖都已隔离、配置经过复核时，按上述测试中的构造方式单独创建实例。回退时移除注入并完成旧任务的排空，客户端无需变更。

## 单轮设备工作台

[隔离工作台](http://127.0.0.1:18767/front/chat.html)使用显式的 [create_agent_app](../../knowledge/api/app.py)。public_catalog 必须是 service.catalog 本身，且只含允许公开的型号与组合。模拟宿主显式指定 simulated=True，只挂载页面、提交和订阅。通过 [workbench_preview](../../knowledge/test/query/workbench_preview.py) 使用合成客户端和手册，不加载用户配置。核验页面不读写浏览器聊天记录，刷新会丢失本页的会话号。匿名身份仍用 HttpOnly Cookie。工作台的问答不写入历史。任务终态在进程内暂存，由查询回收器处理。

按第一节配置后可运行以下命令，第二条仅在原端口空闲、使用独立测试解释器时执行。按 Ctrl+C 结束。宿主绑定 127.0.0.1，默认不用业务站点的模型和数据库。

```powershell
Invoke-AgentCheck knowledge/test/query test_workbench
& $py -B -m knowledge.test.query.workbench_preview --port 18767 --lifetime 86400
```

选择 1080p 75 Hz 和 H1 / D2 / S5 / S6，展开核验过程查看两次补查和一次重新规划。切换到接口比较后直接提交可看 A1 与 B2 各自的手册原片。切至单品 T1 可模拟失败，改选 A1 后重新提交可恢复。目录只是允许调查的设备范围。

独立实例需要专属进程、来源、签名和 Cookie 域。端口不同仍可能共享 Cookie。程序会复核使用的会话与任务，未提供多进程一致性。生产部署仍需复核授权、目录与索引快照、真实检索质量及资源指标。

### Windows 工作台启动与会话行为

双击 [start-workbench-preview.cmd](../../start-workbench-preview.cmd) 仅打开 [18767 单轮工作台](http://127.0.0.1:18767/front/chat.html)。与原[双页启动器](../../start-agent-preview.cmd)共用本机解释器选择，保留两个独立入口。使用 `--check` 只检查，使用 `--no-open` 在空闲时启动且不打开浏览器。端口被占用、进程归属或目录页面不匹配时保留原服务并报错。指令默认运行 24 小时，启动器不更新已经运行的后端。

Phase 7.24 起，显式工作台使用独立 Cookie 和进程内会话表，上限 1024 个。最后一次成功登记查询后 30 分钟过期，按访问清理。刷新页面不复用旧号。实例重启后第一次使用旧号会失败，手动再提交即可新建。任务缓存只保留状态，SSE 终态仍会短时等待所属客户订阅。原站和通用查询工厂沿用原有控制表。

### 核验原片来自哪一轮

[工作台](http://127.0.0.1:18767/front/chat.html)默认在请求中表达显示来源的偏好。只有服务端创建单轮实例时指定 `show_origins=True` 且提交请求包含唯一的 `Prefer: include="citation-origins"`，才收集渠道。普通单轮应用与旧请求仍默认关闭。合成体验已在服务端开启。

可选择 H1 / D2 / S5 / S6、1080p 和 75 Hz，查看四张原片。主机与扩展坞标为「首轮 · 向量检索」，S5 标为「补查 1 · HyDE 检索」，S6 标为「补查 2 · 图谱回查」。改成 D4、S1 和 S2 时，首轮只找到接口名称，补查 1 才取得扩展坞不能同时输出的原句。改成 D5 可看到两条结论相反的原片。

字段 `citation_origins` 仅在核验终态随正文返回。每项包括型号、十进制字符串原片号和本次实际命中的轮次及渠道。缺失、损坏或不匹配时撤下整组标签，仍显示通过核验的原句。渠道用于解释取证过程，手册之间出现矛盾时仍须核对版本。会话失效后保留编辑区，重新提交即可新建。

### 单轮接口问题

输入「A1 的接口有哪些？」或「A1 有什么接口？」可直接取证。输入「B2 与 A1 分别有哪些端口？」按提问顺序并列原片。输入「A1 与 C1 的接口有什么区别？」时 C1 缺证，继续保留 A1。附带供电、限制条件、第三个设备或拆开的型号需要重新明确。页面只清理首尾半角或全角空格，粘贴带换行的问题会提示补充。详见[逐题对照](../evaluations/phase-7.27-comparison.md)。

### 手册快照和版本的适用范围

受控 Agent 取片时，向量、HyDE 与图谱回填沿用标题探测，若集合明确声明 snapshot 或 version，同次查询带回对应列。无法识别的字段描述中止查询，已声明列缺失、类型错误或快照为空的行不能作为当前资料。旧集合无快照列时仍沿用服务端绑定的请求快照，不能据此证明外部索引已锁定。

使用请求快照的候选先按单次命中的商品归属、合并后原片状态及适用范围筛查，再进行子任务 RRF 和重排。原始命中、冲突和计费保留。未绑定版本时仅接受无版本资料，不能拿另版内容补缺。参见[五组对照及两个边界](../evaluations/phase-7.28-comparison.md)。

### 单轮服务指定手册版本

Phase 7.29 起，部署方可以在构造 AgentQueryService 时传入可选的 manual_versions。下例假设已经准备好目录、同一快照的只读检索配置和已批准的规划客户端。

```python
service = AgentQueryService(
    catalog=catalog,
    registry=registry,
    snapshot="workbench-v1",
    planner=planner,
    manual_versions={"A1": "edition-1", "D2": "edition-2"},
)
```

仅使用受信目录中的大写型号。版本是区分大小写的字符串，长度为 1 到 128，只接受 ASCII 字母、数字、下划线、点、冒号和短横线。服务接收字典并复制，每次运行持有独立只读映射。调整配置需要重新创建实例。请求携带额外字段不能覆盖服务端决策，公开目录、页面、来源标签和 HTTP 结构保持原样。手册发布版本不能证明设备的硬件版本。

指定版本后，只有同快照、同型号、同版本的证据可用。无版本资料也不能替代指定版本。未绑定的商品仍只用无版本资料。相同原片号可跨版本存在。同一目标发生同快照、同版本、同号异文时，按 SC-140 保守停用该目标，另一版自身损坏也可能触发此保护。来源完整性需先排查。原预览目录未绑定版本，合成配置实验见[逐题报告](../evaluations/phase-7.29-comparison.md)。

### 单轮双屏提问

在[设备核验工作台](http://127.0.0.1:18767/front/chat.html)的核验问题框中输入“请问，h1 经 d2 同时接 s5 和 s6，1080p 75 赫兹 能用吗？”可查看两轮补查的原片来源。单轮只按原问提交，必要条件由目录核对。若省略 75 赫兹，只追问刷新率。请在下一次提交完整问题，单轮不继承设备。

“请问”可带中英文逗号，“和”可换成“与”，“赫兹”和 Hz 表示同一单位。未知型号、拆开的数值、交换屏幕或额外条件仍需明确。详见[两种交付的 12 题对照](../evaluations/phase-7.34-comparison.md)。

### 候选模型的请求上限

[Phase 7.37](../reviews/phase-7.37-start.md) 在隔离解释器用 python -B -m pytest -q -p no:cacheprovider knowledge/test/query/test_sdk_generation_cap.py knowledge/test/query/test_tool_generation_cap.py 复验。使用本地 httpx.MockTransport 收取真实 ChatOpenAI 序列化后的请求，模型返回值是固定样例。

- 受控结构化请求按本次 reply 数值设置单独的生成 token 上限，HyDE 和知识图谱为 2048。如果已有正整数上限更小，保留更小值。只更新同步请求副本。LangChain 将 max_tokens 转为 max_completion_tokens 发出。实际配置须确认服务支持该字段和 JSON 模式。
- 在有效配置中指定上限。SDK 构造时已经提升为 max_tokens 的别名可用。受控路径拒绝 extra_body 和残留 model_kwargs 中的 max_tokens 或 max_completion_tokens，避免出现两个相互覆盖的限制。
- 原有 UTF-8 字节预留、回复字节检查、截止、结束原因、单次请求和工具开销记录独立生效。生成上限和预留字节使用相同的数字并不表示单位能互换。不能据此估算真实模型费用、隐藏推理量或断言服务实际执行了限制。独立无运行作用域的客户端及默认四路图沿用原配置。

### 可选的本机 BGE 实测

先核对[模型来源、版本、文件指纹与边界](../evaluations/phase-7.42-bge.md)。不要给普通查询回归注入真实模型。独立探针从两套已有本机权重读取，通过 CPU 分进程核验，按原片号比对五题。只重放同型号的合成检索，不能代替实际 Milvus 或业务保留集。若 CPU 环境使用新版 FlagEmbedding，应显式配置 BGE_RERANKER_DEVICE 为 cpu、BGE_RERANKER_FP16 为 0。探针仅在自己的子进程指定这两个值，不写入用户配置。

## 本机实时重排

已准备好本机环境时，双击 [start-bge-preview.cmd](../../start-bge-preview.cmd) 会启动或复用唯一的 [BGE 工作台](http://127.0.0.1:18770/front/chat.html)。模型预热完成才会打开页面。启动器等待上限为 360 秒，服务在预热结束后运行约 8 小时。若端口由其他程序占用或页面不匹配，启动器会保留原程序并停止。

- 新目录沿用本节前述的解释器规则。使用受信环境，确保模型解释器具备推理依赖、pytest、psutil 与预览所需包。只装基础测试依赖不足以启动真实模型。
- 在本机 Git 忽略目录 knowledge/temp_data/preview 里的 bge.txt 写入本地 BAAI 目录的单行绝对路径，无引号或附加参数。接受 UTF-8 及带 BOM 的 UTF-8。无需改动已有 python.txt。目录中应已有 bge-m3 与 bge-reranker-large。启动器只检查必要文件是否存在且非空，不下载权重。请事先核对来源。
- 在项目根目录运行 `./start-bge-preview.cmd --no-open` 可只启动或复用服务。`./start-bge-preview.cmd --check` 不启动模型、不新建锁、不开页面。检查期间尚未监听可能是预热尚未完成。两个命令均以退出码 0 表示就绪。只接受完整参数。
- 启动器只识别同一工作树、解释器、固定参数和一致页面。它不核实所有已载入代码的版本。手工运行时切勿并行加载第二套模型。

按[本机权重记录](../evaluations/phase-7.42-bge.md)确认受信的模型解释器 $modelPy 和本机 BAAI 根目录 $models。检查 18770 空闲，在开发目录运行下列前台命令，退出该进程可结束预览。普通离线环境不会自动加载权重。

```powershell
& $modelPy -I -B -X utf8 knowledge/test/query/bge_live_preview.py $models --lifetime 28800
```

等待预热结束后[访问工作台](http://127.0.0.1:18770/front/chat.html)。[复验记录](../reviews/phase-7.55-end.md)包括资源占用、真实模型范围、流式与同步对照。只处理合成设备。

## 双屏条件里的刷新率写法

在单轮、实时重排或多轮预览输入「H1 通过 D2 同时连接 S1 和 S2，1080p@75Hz 可行吗？」。可改为「1080 P ＠ 75 赫兹」，或明确端口后把 S2（HDMI）写在 S1（VGA）之前。两端数值与单位都必须完整。只写 1080p 时沿用正常的缺项追问，写成 1080p@ 时不能确定原意，需要重发。实时工作台只覆盖 1080p 75Hz。模拟工作台查询其他模式时仍须有对应手册证据。

## 用合成手册核对本机 Milvus Lite

本实验是独立命令。原有 18770 页面仍用内存内积。准备 Python 3.12.8、PyMilvus 2.6.12，沿用能完成上方本机 BGE 实测的模型解释器。下例使用已有的 NumPy 1.26.4、PyArrow 23.0.1、grpcio 1.80.0 与 packaging 24.2，仅将两个插件装入新的本机目录。安装需要包源，已有核实过的插件目录可跳过安装。实验本身不需外网。

```powershell
# 将 $model 和 $weights 分别指向本机模型解释器和 BAAI 权重根目录。
$plugins = Join-Path $env:TEMP ('rag-lite-' + [Guid]::NewGuid().ToString('N'))
& $model -I -B -m pip install --only-binary=:all: --no-deps --target $plugins milvus-lite==3.2.2 faiss-cpu==1.10.0
if ($LASTEXITCODE) { throw '插件安装失败' }
$packages = $plugins  # 后续实验沿用同一个已核验的本机插件目录
& $model -I -B -X utf8 knowledge/test/query/bge_milvus_probe.py $weights --packages $plugins
if ($LASTEXITCODE) { throw '本机 Milvus Lite 未通过' }
```

只在信任的目录中安装和加载插件。实验验证版本，基础解释器中已安装的包优先。编码使用独立进程，编码结束后再加载重排器。数据库使用新临时目录及随机回环端口，退出时关闭。正常运行仅标准输出最后一行的 JSON 用作结果。两种传输各 19 次混合检索、95 条通过逐片核对的命中、18 条最终引用。客户端和服务端都在同一台机器，HTTP 使用进程内 TestClient。不能推断 VMware 上的 Standalone、历史数据、在线推理或真实召回率。Lite 3.2.2 的内部方法 _build_server 用于分步管理启动失败和目录锁，升级前须重新验证。

## 本机 Qwen 规划实验

在隔离的 Python 3.12 模型解释器中使用已核对的 Torch 2.6.0+cu124、Transformers 4.57.6、Accelerate 1.13.0 和支持 BF16 的 NVIDIA GPU。只用已在本机准备好的 Qwen2.5-1.5B-Instruct 原版目录。文件集合与 SHA-256 见[加载器](../../knowledge/test/query/qwen_planner.py)。程序不下载补件。独立设备和插件环境沿用[本机混合检索](#用合成手册核对本机-milvus-lite)。在 PowerShell 将 `$model` 设为模型解释器，`$qroot` 设为上述目录，`$weights` 设为 BAAI 父目录，`$packages` 设为隔离插件目录，均用本机绝对路径。

```powershell
& $model -I -B -X utf8 knowledge/test/query/qwen_probe.py --qwen $qroot
& $model -I -B -X utf8 knowledge/test/query/qwen_probe.py --qwen $qroot $weights --packages $packages --delivery
```

第一条只比较原消息和权限提示。完成实验也可能返回 `eligible=false`。第二条独立重做对照，以受限组五题全部合格为前提，才创建临时库，执行同步与流式交付。检查退出码和报告中的 `delivery.ok`。任何失败均不得用合成规划顶替。日志只保留本次实验需要的题号、阶段计数、归一化计划和用量。详见[实测记录](../evaluations/phase-7.62-planner.md)。

## 在浏览器核对本机规划、检索和重排

双击 [start-qwen-preview.cmd](../../start-qwen-preview.cmd)，首次启动等待本机预热。就绪后打开[五题工作台](http://127.0.0.1:18771/front/chat.html)。只验证合成样例，在同一时刻只处理一题。服务从开始监听起保留 8 小时，重启后原会话失效。保留 18770 作为模拟规划和内存检索的对照。

|操作|命令|
|---|---|
|只检查已监听的进程和页面| `./start-qwen-preview.cmd --check` |
|启动或复用，不打开浏览器| `./start-qwen-preview.cmd --no-open` |
|启动或复用，在默认浏览器中打开| `./start-qwen-preview.cmd` |

恢复到新目录时，按[本机 Qwen 规划实验](#本机-qwen-规划实验)准备解释器、模型、插件和硬件。启动器依靠 psutil 复核归属。仅在本机忽略目录 `knowledge/temp_data/preview/` 保存四个 UTF-8 文本文件，每个一行本机绝对路径，不加引号、参数或凭据。

|文件|内容|
|---|---|
|python.txt|既有模型环境的 python.exe，多个工作台共享|
|bge.txt|含 bge-m3 与 bge-reranker-large 的 BAAI 目录，和 18770 共用|
|qwen.txt|原版 Qwen2.5-1.5B-Instruct 八文件目录|
|lite.txt|含 milvus_lite 和 faiss 的隔离 packages 目录|

程序先完成 BGE-M3 预编码。模型权重指纹、受限五题规划、CPU 重排预热、临时库写入和读回检查均成功后才允许监听。启动中暂时未监听可稍后只读检查。归属冲突时不接管已有进程。

以下代码用于复验已通过启动器归属检查的本机服务。使用[离线解释器](#选择解释器和检查范围)，只连接回环且不跟随重定向。保持页面空闲。终态校验会核对每题全文、原片、来源、轮次、阶段和 SSE 序列。

```powershell
./start-qwen-preview.cmd --check
if ($LASTEXITCODE) { throw 'preview unavailable' }
@'
from pathlib import Path
import httpx
from knowledge.test.query.bge_cases import cases
from knowledge.test.query.bge_terminal import submit
from knowledge.test.query.qwen_page import expected_qwen_page
origin = "http://127.0.0.1:18771"
with httpx.Client(base_url=origin, headers={"Origin": origin}, timeout=45, trust_env=False) as client:
    assert client.get("/front/chat.html").content == expected_qwen_page(Path.cwd())
    for stream in (False, True):
        for key in cases():
            row = submit(client, key, stream)
            print(stream, key, row["outcome"], len(row["citation_origins"]))
'@ | & $py -B -X utf8 -
```

[验收结论与耗时](../reviews/phase-7.63-end.md)。若原模板或生成消息有意改动，先重审页面替换位置和模型输入，再更新对应指纹与测试。禁止只改摘要绕过校验。

## 在本机手写设备条件

先按[联合工作台启动说明](#在浏览器核对本机规划检索和重排)启动 18771，再打开[手写页](http://127.0.0.1:18771/front/ask.html)。双击启动器仍打开原五题页。输入「H1 经 D2 同时接 S1 和 S2，1080p@75Hz 能用吗？」点“识别问题”，核对 S1 接 VGA、S2 接 HDMI 和刷新率后点“确认并核验”。将 75 改为 60 再识别，确认旧结果消失，且无法提交。仅传合成样例，不输入真实用户或设备信息。

离线用例见[识别与确认](../evaluations/phase-7.65-questions.md)。需要重测实机时，先确认没有进行中的页面核验，启动器检查通过后在仓库根目录使用已隔离的 $py 运行下列命令。该命令会独占模型逐题运行。

```powershell
./start-qwen-preview.cmd --check
if ($LASTEXITCODE) { throw "请先核对本机规划服务" }
@'
import time, httpx
from pathlib import Path
from knowledge.test.query.bge_terminal import submit
from knowledge.test.query.bge_cases import cases
from knowledge.test.query.qwen_page import expected_qwen_page, expected_ask_page
from knowledge.test.query.test_qwen_questions import VARIANTS, REJECT, resolve
origin="http://127.0.0.1:18771"
with httpx.Client(base_url=origin,headers={"Origin":origin},timeout=70,trust_env=False,follow_redirects=False) as c:
    for path,page in (("ask",expected_ask_page),("chat",expected_qwen_page)):
        r=c.get("/front/"+path+".html")
        assert r.status_code == 200 and r.content==page(Path.cwd()) and "no-store" in r.headers['cache-control']
    assert resolve(c,VARIANTS["D2"][0],Origin=origin+"0").status_code == 403
    for text in REJECT:
        r=resolve(c,text)
        assert r.status_code == 422 and r.json()=={"detail":"unsupported_question"}
    assert not c.cookies
    print("pages ok; rejects",len(REJECT),flush=True)
    r=c.post("/query",json={"query":VARIANTS["D1"][0],"is_stream":False})
    assert r.json()["status"]=="failed" and not r.json().get("answer")
    for stream in (False,True):
        for case in cases():
            text=VARIANTS[case][int(stream)]
            r=resolve(c,text)
            assert r.json()=={"case":case}
            start=time.monotonic()
            row=submit(c,r.json()['case'],stream)
            assert list(c.cookies)==["qwen_lite_18771"]
            print("sse" if stream else "sync",case,row['outcome'],len(row['citation_origins']),len(row['done_list']),round(time.monotonic()-start,3),flush=True)
'@ | & $py -B -X utf8 -
```

## 同一接法变更刷新率

在[本机 Milvus Lite 环境](#用合成手册核对本机-milvus-lite)中使用同一份 BAAI 目录与已核对的插件目录。只在独立进程内核验，保留 18770、18771 和系统默认入口。

```powershell
& $model -I -B -X utf8 knowledge/test/query/bge_milvus_probe.py $weights --packages $packages --modes
```

输出包含 sync、sse 两组九题，以及同一会话单独交替的 switch 组。核对退出码为 0 且 results.ok 为 true。题目如有错误仍保留在各组 rows，核对按题号进行。每次重跑会重新编码手册，另开临时库。交替组强制复用第一次提交返回的会话标识。该标识不会输出到报告。

用的是实际 CPU 编码和重排，检索是 PyMilvus 与本机 Lite 的混合搜索，规划和 HyDE 文本采用合成替身。PyMilvus 2.6.12 的 AnnSearchRequest 保留传入的向量对象，升级 SDK 后须复验。详见[刷新率评测](../evaluations/phase-7.64-modes.md)。

## 同型号干扰下的配对实验

沿用[本机 Lite 环境](#用合成手册核对本机-milvus-lite)，使用同一台机器已有的 BAAI 权重与已核验插件。单独运行，不同时加载两份编码器。

```powershell
& $model -I -B -X utf8 knowledge/test/query/bge_milvus_probe.py $weights --packages $packages --distractors
```

参数与 --modes 互斥。按[逐题结果](../evaluations/phase-7.66-distractors.md)核对 base 和 expanded 两组。complete 说明九题齐全并通过来源与结构校验，ok 还要求引用和结论均通过。原 7.66 对照在扩展库有两题漏证，返回 1。没有报告、出现 error 或 complete 为 false 时不能冒充这次已知质量失败。保留所有失败，禁止忽略退出码。禁用参数不影响其他实验或本机体验页。

## 按目标排除明确异模式的原片

依照[同型号干扰实验](#同型号干扰下的配对实验)准备本机解释器、插件与权重。依次运行原命令和以下独立命令。两者参数互斥。仅第二个命令在构建候选图时传入 filter_display_modes=True。

```powershell
& $model -I -B -X utf8 knowledge/test/query/bge_milvus_probe.py $weights --packages $packages --scoped-distractors
```

检索返回数量由 SDK 核验。retrieved、fused、selected、citations 为命中、范围筛选及融合、重排入选、实际引用的必需原片数。ranked_pairs 为实际送入 BGE 重排的查询与候选配对数，已核对调用中的顺序和内容。只有两组报告 complete 和 ok 全部为真且命令返回 0，才满足本地对照判据。仍须检查 D1 有明确否定、D5 两条冲突证据均在，D3 在 75Hz 不得误用 60Hz。[对照与适用范围](../evaluations/phase-7.67-display-scope.md)。

## 干扰手册上的完整候选交付

按[同型号干扰实验](#同型号干扰下的配对实验)配置隔离解释器、插件与本地权重。以下命令单独运行，不与其他模式组合，不启动网页。

```powershell
& $model -I -B -X utf8 knowledge/test/query/bge_milvus_probe.py $weights --packages $packages --scoped-delivery
if ($LASTEXITCODE) { throw 'scoped delivery failed' }
```

要求 results.ok 为真，sync、sse 各 9 行且逐题符合[交付结果](../evaluations/phase-7.68-scoped-delivery.md)，各 35 次查询、350 个命中、34 条引文。switch 用同一会话依次发同步、SSE、同步请求，结论为 no、yes、no，每轮 4 条引文。只要存在 error、原片或目标错配、运行退出码非零均不能通过。规划和补查文本为替身，检索与重排使用本机真实实现。移除参数回到五题实验。

## 在同一会话切换双频手册

Windows 下双击 [start-session-preview.cmd](../../start-session-preview.cmd) 即可打开。仅复用本工作树、同解释器、启动参数和完整页面都匹配的宿主。进程最多运行八小时。**到期后再次双击可以重启页面，先前的合成会话会随旧进程结束。** 无需 VMware、BGE 或外部服务。

```powershell
.\start-session-preview.cmd --check
.\start-session-preview.cmd --no-open
```

第一条只检查就绪性，未运行会退出 1。第二条在空闲时启动，已就绪时复用，不打开浏览器。通用入口也支持 `.\start-agent-preview.cmd --session-manual --check`。端口被其它工作树占用时不要强制停止服务。请回到原工作树打开，或等服务到期。

需要独立解释器时，在本机忽略目录 `knowledge/temp_data/preview/` 的 `session-python.txt` 中写入已安装本页基础测试依赖的本地 python.exe 绝对路径，UTF-8 单行，无参数或引号。此配置供手册会话、目录会话、双屏对比和双屏会话实验室共用。若未提供，沿用 `python.txt`，再回退至工作树内 knowledge/.venv。若提供了无效路径，先修正再启动。当前工作树已登记本次验证用的临时解释器。更换机器或移除临时依赖后需按本页开头重新准备，配置不随交付包分发。

保留原手动入口，使用与启动器一致的隔离解释器，从仓库根目录执行。

```powershell
& $py -B -X utf8 -m knowledge.test.query.manual_memory_preview
```

打开[双频手册会话页](http://127.0.0.1:18776/front/chat.html)。点击「D1 双频对照」填入问题，再点发送。看到 75Hz 不可行后，点击输入框上方「刷新率改成 60 Hz」，确认后再发送。四项都有手册依据，结论变为可行。刷新页面只恢复当前接法。再改回 75Hz 可复查原来的否定句。

也可发送「H1 经 D5 同时连接 S1 和 S2，1080p 60Hz 可行吗？」再改为 75Hz。关注五处引文与四片原文，D5 的支持和否定两句共用同一片号。冲突不会写入已确认接法。D3 在 75Hz 缺少同时输出的依据，同样不会保存。

本页七个手册型号从合成 Markdown 的 35 片原文读取。检索、规划和重排为替身，保留原会话版本和核验流程。D4、S5、S6 和单品采用原多轮样例。下节的 18775 仍为原始 75Hz 对照。所有资料只用于本地演示，不能指导真实购买。[结果与限制](../evaluations/phase-7.81-session-manual.md)。

```powershell
& $py -B -m pytest -q -p no:cacheprovider knowledge/test/query/test_manual_memory.py knowledge/test/query/test_manual_memory_delivery.py knowledge/test/query/test_manual_memory_page.py
```

## 更正确认过的双屏参数

按本页开头选择隔离解释器，再从仓库根目录运行以下命令。旧的多轮服务需重新启动才会包含新行为。这里单独使用 18775，不需要停止原来的进程。八小时后自动退出。

```powershell
& $py -B -X utf8 -m knowledge.test.query.memory_preview --port 18775 --lifetime 28800
```

在[设备记忆实验室](http://127.0.0.1:18775/front/chat.html)手写「H1 通过 D2 同时连接 S2（HDMI）和 S1（VGA），1080p 75Hz 可行吗？」。看到四条原片后，每次重新发送首问，再任选一句继续。

|后续输入|可核对的表现|
|---|---|
|刷新率改成 60 Hz|按 1080p 60Hz 查证，四个条件均缺证，当前设备回到“尚未选择”|
|分辨率更正为 2160p|保留 75Hz，四项均按 2160p 重新查证|
|改成 60Hz 吗？|撤下旧设备，提示完整新问，未执行检索|
|改为 60Hz 和 75Hz|要求重新说明，不能选其中一个|

仅承接同一会话中尚未过期的已确认接法。更正后若缺证、冲突或失败，再发「再查一下」不会引用旧配置。该页使用模拟的检索、重排和合成资料。双屏资料仅含 75Hz，不能据此推断真实设备不支持其他模式。可关闭实时进度对照同步结果。

```powershell
& $py -B -m pytest -q -p no:cacheprovider knowledge/test/query/test_display_revision.py knowledge/test/query/test_display_revision_delivery.py
```

## 手写双屏条件与追问

使用上面的隔离测试解释器与离线变量。仓库根目录执行以下命令，预检成功后打开[手写条件页](http://127.0.0.1:18774/front/guide.html)。仅回环，八小时后退出。该进程使用候选图、真实分块、手册原片与答案校验，向量、内存检索、重排、规划与 HyDE 均为模拟。不得作为真实模型效果或生产数据处理依据。

```powershell
& $py -B -X utf8 -m knowledge.test.query.manual_guide_preview
```

1. 输入「H1 经扩展坞同时接 S1 和 S2，1080p 能用吗？」。点“识别条件”，只补型号和刷新率。选 D3 和 75 Hz 后确认。查看补查记录，改成 60 Hz 后重新确认。
2. 输入「H1 经扩展坞同时接 S1 和 S2」，三个条件都要自己选。分辨率只有 1080p，仍需明确确认。手写区有变动时旧片号、旧结论和选择清空。
3. “指定端口”示例把 HDMI 放在前面。按端口还原到 S1 接 VGA 和 S2 接 HDMI。D5 在 75 Hz 的两句相反陈述可分别展开核对。

预检按完整句识别，最多 200 字符、800 字节，禁止附加指令和目录外型号。浏览器仅把原句发往本机 /query/conditions，不建查询会话。确认后才把目录规范题交给 /query。确认是页面交互，服务端仍独立限制八个问题。既有 [18773 原文页](http://127.0.0.1:18773/front/chat.html) 的入口与指纹不变。仅使用 7.77 或后续代码重新启动该服务后，才能在同一地址的 /front/guide.html 使用本机 BGE 和 Milvus Lite。旧进程不会热更新。

## 在页面展开手册原文

[原文核验页](http://127.0.0.1:18773/front/chat.html)使用[完整交付实验](../evaluations/phase-7.74-markdown-delivery.md)的 35 片合成手册。选择扩展坞、刷新率并核验，再点证据下方的「查看 … 手册原文」。高亮标记当前引用，邻近句仍保留。遇到相互矛盾的说明，可以在同一片手册中对照两条引文。D3 的 75Hz 缺证说明没有原片入口。

在当前工作树双击 [start-manual-preview.cmd](../../start-manual-preview.cmd) 可打开或启动本页。沿用下节的 python.txt、bge.txt 和 lite.txt。无须安装第二份模型。冷启动可能需要数分钟，启动器最多等待六分钟，超时后不会结束正在预热的进程。检查归属失败时保留已有服务。

```powershell
# 只核实当前服务，不启动也不打开页面
.\start-manual-preview.cmd --check
# 确认已运行或在空闲时启动，不打开浏览器
.\start-manual-preview.cmd --no-open
```

检查进程只取本机回环页面，前后复核监听、父子进程、固定命令和目录。核对 7.75 已验页面完整长度 25953 字节与 SHA-256。若页面或语料改变，先重新完成内容和浏览器验收，再更新 [检查值](../../knowledge/test/query/preview_owner.py) 和 [独立测试](../../knowledge/test/query/test_manual_launcher.py)。

独立服务复用[本机 Lite 环境](#用合成手册核对本机-milvus-lite)。确认端口空闲且有足够的可用内存后，从当前工作树根目录使用模型解释器、BAAI 根目录和插件 packages 绝对路径启动。

```powershell
$entry = (Resolve-Path -LiteralPath 'knowledge/test/query/scoped_preview.py').Path
& $model -I -B -X utf8 $entry $weights --packages $packages --manual --lifetime 28800
```

启动会预编码 35 片手册和 15 个目标，在同一临时库核对 19 次提交和 78 次检索，成功后才开放 127.0.0.1 的 18773 端口，最长运行八小时。使用独立 manual-service.lock 和会话 Cookie。其他工作台的启动器不接管本页。

手册原文由实验内的公开合成资料生成，整批嵌入页面以便逐字对照。不得将此静态方式用于受限或用户上传的资料。候选服务仍只接收八个标准问题。前端检查每一条引用及其模式和片号，保留程序核验通过的答案，未通过完整性检查的响应显示未完成。核对后更换条件即清空旧结果。

## 在页面切换双屏刷新率

已在运行时直接打开[双频工作台](http://127.0.0.1:18772/front/chat.html)。服务到期后可在当前工作树双击 [start-display-preview.cmd](../../start-display-preview.cmd)。启动器只管理双频工作台，最多等待六分钟。预热超时时宿主可能仍在准备，不能据此推断端口已可用。

本机沿用预览目录 knowledge/temp_data/preview 下的 python.txt、bge.txt、lite.txt，分别指向本机模型解释器、BAAI 模型根目录和已核实的 Lite 插件目录。每个文件仅一行本地绝对路径，不需要 qwen.txt。配置和权重均不随交付包分发。新环境的依赖准备见[本机 Lite 环境](#用合成手册核对本机-milvus-lite)。

```powershell
# 只核对已运行的进程及页面，不创建锁、不启动、不打开网页
.\start-display-preview.cmd --check
# 已就绪则复用，服务到期才启动，不另开网页
.\start-display-preview.cmd --no-open
```

只在监听端口、启动参数、解释器、工作目录、进程身份和页面字节全部通过核对时报告可用。检查前后进程变化或页面不一致时不会接管服务。若需在前台独立运行，在仓库根目录的 PowerShell 中确保 18772 空闲，使用以下等价命令。

```powershell
$entry = (Resolve-Path -LiteralPath 'knowledge/test/query/scoped_preview.py').Path
& $model -I -B -X utf8 $entry $weights --packages $packages --lifetime 28800
```

使用前台命令时保留该窗口。启动时 CPU 预编码 135 条手册原片、17 个检索目标，预热 BGE 重排，写入新建的临时 Milvus Lite。随后用同一索引通过[完整候选交付检查](#干扰手册上的完整候选交付)，共 21 次提交、82 次检索，本机约需两分钟。任一检查失败均不会开放页面。服务仅绑定 127.0.0.1，最多运行八小时，使用前台命令时可用 Ctrl+C 正常停止。重复启动不会接管其他服务。环境或端口异常时请查看当前命令的退出状态。

1. 保持 D1 与 75 Hz，点击“开始核验”，查看哪条手册依据限制了双屏同时输出。
2. 切换为 60 Hz，检查旧结论和依据已经清空。关闭实时进度再核验，应出现四条 60Hz 支持依据。切回 75 Hz，重新核验，检查否定依据恢复。
3. 选 D3 和 75 Hz，展开进度，核对一次补查与缺证说明。改选 D5 应同时看到相互矛盾的两条原片。
4. 改选接口对比，刷新率选项隐藏，只核对 A1 和 B2 的接口。刷新页面可以清空当前页面状态。

本入口使用固定规划和模拟 HyDE，只支持八种接法条件与一道接口对比。每次提交都会真实检索和重排。独立于 [Qwen 五题页](http://127.0.0.1:18771/front/chat.html)，不共享会话，不加载第二份 Qwen。请勿将此验证服务暴露给其他设备。
