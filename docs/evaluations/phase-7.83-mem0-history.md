# Phase 7.83 · 删除后分别检查 Mem0 历史和向量库

2026-12-27，Codex 在独立临时目录运行[本机实验](../../knowledge/test/query/mem0_history_probe.py)。只使用随机合成字符串，未加载项目配置、真实记忆和外部模型。结论限于下面锁定的客户端与本地持久化方式。

## 结果

**真实写入继续关闭。** 两组更正并删除后，按标识读取为空，按主体和会话筛选也为空。历史改用 SQLite 内存库可避免在重开后通过历史接口读回原内容。持久化向量库文件里仍直接找到了更正后的合成标记。只检查接口和历史库会漏掉这个现象。

|观察项|文件历史|内存历史|
|---|---:|---:|
|删除后可查的目标记录|0|0|
|重开后可查的目标记录|0|0|
|重开后两个对照均保留原值|是|是|
|删除后当前实例的历史行数|3|3|
|当前实例的历史可见标记数|2|2|
|重开实例后的历史行数|3|0|
|重开实例后历史可见标记数|2|0|
|历史文件命中标记数|2|0|
|向量库文件检出更正前的标记|否|否|
|向量库文件检出更正后的标记|是|是|
|检查的普通文件数量|4|3|

两个工作目录各运行两个独立的新进程，各进程内两种后端使用不同的临时数据目录。每组有一条被更正后删除的目标，另有同用户不同会话和不同用户同会话两条对照。更正前、更正后、删除后和重新打开后分别按标识和两字段校验。每次重开由同一进程关闭并重新实例化 SDK 完成。没有做进程崩溃或远程服务测试。

正式复测的四次运行报告一致，均无被拦截的外部事件。首次调试中 urllib3 导入时尝试绑定 IPv6 回环探测，审计阻止该操作并将整次结果判为无效。随后仅在隔离进程导入 SDK 时将 socket.has_ipv6 暂置为假，避免该探测。保留所有联网和子进程拦截。

## 复现方式

使用 Python 3.12.8 和 uv 0.11.7，基础解释器见[离线检查](../engineering/agent-checks.md)。仅安装阶段访问官方 PyPI。创建工作树和现有解释器以外的独立包目录，不写入项目依赖。关键版本与[此前比较](phase-5-providers.md)相同，其他传递依赖重新解析，共 33 个包。

```powershell
$deps = Join-Path ([IO.Path]::GetTempPath()) ('mem0-deps-' + [guid]::NewGuid().ToString('N'))
$env:UV_INDEX = $env:UV_INDEX_URL = $env:UV_EXTRA_INDEX_URL = $env:UV_FIND_LINKS = $null
uv --no-config --no-cache --no-python-downloads pip install --no-sources --only-binary :all: --default-index https://pypi.org/simple --keyring-provider disabled --target $deps --python $py mem0ai==2.2.1 qdrant-client==1.20.1 pydantic==2.13.3 numpy==1.26.4
if ($LASTEXITCODE) { throw '实验依赖不可用' }
& $py -I -B -S -X utf8 knowledge/test/query/mem0_history_probe.py --synthetic $deps
if ($LASTEXITCODE) { throw '实验未完成' }
```

入口要求独立进程、禁写字节码、不导入系统站点包和显式合成参数。只用临时 HOME 和随机测试目录。禁用遥测、模型、外部连接和子进程，固定四维嵌入，写入使用 infer=False。只对本次新建的目标执行单条删除。仅检查各组临时工作目录下的普通文件，拒绝符号链接、重解析点、硬链接和超限扫描。检测方法为按两段随机 ASCII 标记进行精确字节查找，未读取交换文件、磁盘空闲区、备份和硬件层，不检查其它编码。没有命中不能证明物理清除。

`measured=true` 仅表示观测完整。两个业务判据 `real_writes` 和 `physical_erasure_verified` 均保持 false。进程内历史也会在当前实例保留已删除的值，必须独立处理授权及有效期。结果不能外推到托管服务、其它版本或真实向量。
