# 手册页的 Mem0 长期偏好

> 本页记录显式商品选择。Phase 7.107 另行加入[可授权的自动偏好提取](phase-7.107-profile.md)，相关陈述与偏好外发说明见新记录。安装与重启方法沿用下文。

2026-12-28 · [本机问答页](http://127.0.0.1:18781/front/chat.html) · [验收](../reviews/phase-7.106-end.md) · [问答环境与调用费用](phase-7.105-live.md)

## 页面行为

选择一款或两款商品，点击「记住选择」。刷新或重启服务后，在同一个浏览器配置中可以看到型号和到期日期。临时换商品只影响当前查询，点击「更新选择」才替换偏好并重新计时。点击「忘记」后保留当前表单和问题草稿，刷新后回到默认商品。多个标签页同时更改时，旧版本需刷新后再操作。

使用本机同一浏览器配置的其他人也能看到这项偏好。共用电脑建议不用记忆，或先点「忘记」再离开。清 Cookie 会丢失访问凭据，不能代表服务端记录当场删除。浏览器未保存 Cookie 时无法跨次恢复。每次加载只按服务启动时取得的商品目录确认。手册问答保留原有的 DeepSeek 调用和计费范围。只有主动提交查询时才会发送问题、所选商品名和相关手册片段。

## 安装、启动与关闭

本机已准备好运行目录。若新建工作树，先按 [7.105 的版本记录](phase-7.105-live.md)准备具有本地权重和配置的 Python 3.12 环境。在工作树根目录运行下列命令。依赖清单只补充此基础环境，不能当作从空环境独立安装的完整清单。

```powershell
$root = 'E:\AI+Py\shopkeeper_brain - 副本\knowledge'
$py = Join-Path $root '.venv\Scripts\python.exe'
$target = Join-Path $PWD 'knowledge\temp_data\preview\mem0'
if (-not (Test-Path -LiteralPath $target)) {
    & $py -B -m pip install --only-binary=:all: --no-deps --target $target -r knowledge/test/memory/requirements.txt
    if ($LASTEXITCODE) { throw 'Mem0 install failed' }
}
$previous = $env:PYTHONPATH
try {
    $env:PYTHONPATH = $target
    & $py -B -P -m pip check
    & $py -B -m knowledge.test.memory.mem0_devices_probe --synthetic
    if ($LASTEXITCODE) { throw 'Mem0 probe failed' }
} finally {
    $env:PYTHONPATH = $previous
}
.\start-deepseek-preview.ps1 -KnowledgeRoot $root
```

启动器通过隐藏输入获取 API 密钥，已有安全注入的进程变量可选 `-UseProcessKey`。不要把凭据放入源码、命令行或链接。看到 VM_READY、BGE_READY、MEM0_READY 后等待页面就绪。用 Ctrl+C 停止前台服务。单机单进程运行，关闭记忆用 `-NoMemory` 重启。关闭不等于清库。SDK 缺失、版本不符或初始化失败时，页面仍可查询，记忆区提示暂不可用。

## 接入边界

- 复核 [官方 pyproject](https://github.com/mem0ai/mem0/blob/main/pyproject.toml) 与 [PyPI](https://pypi.org/project/mem0ai/2.2.1/)，本次稳定版 mem0ai 2.2.1，Apache-2.0。可选向量依赖限制 pymilvus 小于 2.6.0，现有手册环境为 2.6.12。因此只用核心包及内嵌 Qdrant 1.20.1，VMware 的 Milvus 和 Neo4j 继续只读。原 .venv 未覆盖。
- [SDK 适配器](../../knowledge/processor/query_process/memory/mem0_devices.py)使用 Memory.add(infer=False)、按 user_id 和 run_id 过滤的 get_all 及逐条 delete。BGE-M3 在本地生成 1024 维向量，恢复按确定的归属和版本读取，未做近似相似度匹配。历史库只在内存中，每次操作关闭。禁用遥测和自动推断，没有将问答客户端传入 Mem0。SDK 提示未安装 spaCy 和 fastembed，当前路径不使用词形还原或 BM25。
- [版本管理](../../knowledge/processor/query_process/memory/device_memory.py)和向量文件在 `%LOCALAPPDATA%\ShopkeeperBrain\ManualDevices` 下，由当前系统账户管理。文件未应用额外的应用层加密。同一系统账户可以直接读文件，Cookie 也无法隔离同一主机的不同端口。只在可信本机环境使用。浏览器以带签名的随机标识访问，限定路径、HttpOnly、SameSite=Strict。版本数据库保存本机签发材料、主体摘要、版本和补偿指针，避免拷贝传播。问答客户端和日志均不接收浏览器凭据。
- 选择有效期为最后一次显式保存后 30 天。过期在访问时停用，清理由后续记忆请求触发，单次最多尝试 32 项。清理失败保留待办并在页面提示。长期离线、连续故障或积压时文件可能继续存在。撤销后的版本记录用于防止旧请求覆盖新值。没有后台定时物理擦除承诺。
- 为检查 secure_delete 生效值，适配器使用固定版本 Qdrant 本地存储的内部连接。SDK 升级必须复跑隔离探测和实际读写。此实现仅覆盖手册页的显式偏好，未向匿名浏览器开放账户级 User Memory、跨设备同步或旧聊天历史。

## 复验结果

| 环境 | 操作 | 观察 |
|---|---|---|
| SDK 隔离探测 | 四个全新 Python 进程，固定四维嵌入，禁用网络，合成主体甲、乙 | 保存后 A、C 可见，更正后 B、C 可见，遗忘及重开后仅 C 可见。每次遍历独立临时目录下 5 个文件，均无 history.db |
| 额外真实 SDK 探测 | 可控时钟下两主体相隔一秒保存、重开、精确过期、回拨、旧版本重试、移除目录项 | 先到期的选择失效，后者仍可见。回拨未复活，旧版本被拒，目录移除后另一项失效。未检测到网络连接尝试或两个明文标记 |
| 实际 HTTP 服务 | 两个独立 Cookie 容器保存相同两款商品，甲更正后重放，分别遗忘 | 两次保存耗时约 281 和 203 毫秒，更正约 203 毫秒，旧版本返回 409。两次遗忘约 32 毫秒，甲的撤回不改变乙。均已回到空状态 |
| 实际浏览器 | 保存 B3-241H 和 B3-211H，刷新、重启服务、再刷新，按恢复的选项询问 HDMI 接法 | 两款均恢复。真实 DeepSeek、本地 BGE、VMware 检索共召回 32 片，重排后归属通过 24 片，按型号给出 2 和 3 条原文。问答页面报告 3472 tokens |
| 实际浏览器 | 更新为一款，刷新，填写草稿后遗忘，再次刷新 | 单款恢复正确，问题未恢复。遗忘时草稿保留，刷新后记忆为空，已恢复干净体验页 |

上述结果只证明本次生命周期和一题真实调用。文件检查只检索合成明文，不能证明存储介质、系统快照或备份已擦除。没有独立语义保留集或检索质量提升结论。原模型环境在有无 Mem0 插件时 pip check 均报告相同四项不兼容，opencv-python、opencv-python-headless、tifffile 要求较高版本的 NumPy，torchaudio 要求另一版本的 Torch。未改动这些无关组件。
