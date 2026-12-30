# Phase 5 · 旧摘要与 Mem0 OSS 只读对照

2026-12-27 · [TASK-073 / SC-107 / TEST-107](../reviews/phase-5-start.md) · [ADR-008](../adr/ADR-008-memory-architecture.md) · [评测口径](memory-evaluation.md)

**结论**　两个提供者均仅用于隔离实验的只读对照。Mem0 在本次嵌入式 Qdrant 实验中按组合过滤能隔离合成记录。删除后重新打开 SQLite，仍能取到旧值。保持真实写入、自动迁移和跨会话读取关闭。旧摘要缺少逐项授权来源，不能直接恢复为可信目标。

## 调用边界

[实现](../../knowledge/processor/query_process/memory/shadow.py)使用显式注入的 `LegacyShadow(get_memory_summary)` 和 `Mem0Shadow(client)`。调用 `provider.observe(access, expected).status`，其中 `access` 是服务端 Session 绑定的 Access，`expected` 由服务端在该作用域取得当前 Snapshot。对照只报告状态，不把候选对象返回给对话，也不把用户问题送去向量化。调用方不要将结果作为授权、业务取值或商品事实的依据。

|状态|含义|
|---|---|
|match|唯一候选的主体、会话代次、用户角色、更新时间、有效期、版本、两条消息来源和结构化目标均符合当前快照|
|empty|服务端已授权且提供者返回规范空集|
|rejected|过期、回拨、错配、旧记录、字段异常或多行，整批不采信|
|denied|读取前无法确认归属或返回前重新核实时已失效|
|unavailable|读取调用抛错。禁止将错误文本写入日志或附到结果|

- 授权前后分别用 [Access.guard](../../knowledge/processor/query_process/memory/contracts.py) 检查，读第三方服务时不持有会话锁。实例内仅保留时间水位，时钟回退期间拒绝匹配。跨进程撤销和过期仍以受控存储的当前快照为准。影子接口无客户端超时控制，真实后端须先配置读超时和失败隔离。
- [旧工具](../../knowledge/tools/chat_memory_utils.py)调用 `get_memory_summary(scope.key, user_id=scope.principal, strict=True)`。现行底层按 `scope_type=session` 和 `scope_id` 过滤，`scope.key` 已包含主体、会话和代次。读取后仍核对 `user_id`。旧外层版本 1 是摘要格式，逐项版本在 `profile.version`。仅接受来源顺序一致、角色为 user 的完整结构。测试的旧摘要正例特意补齐这些字段。原摘要生成器输出的一般画像、自由文本和空主体均无法匹配。
- Mem0 OSS 使用 `get_all(filters={"user_id": scope.principal, "run_id": scope.key}, top_k=20)`。这里的 `run_id` 表示会话代次域，和执行任务的运行 ID 分开。读后再次检查两项，拒绝混合域、未知字段、重复和冲突，禁止仅凭 ID 回查。只检查本次返回集合，未验证远端分页完整性。
- 旧 `profile` 或 Mem0 `metadata` 只允许 `version`、`expires`、`target`、`source`，其中 `expires` 为 Unix 秒，精确到期即拒绝。来源和目标沿用严格领域模型。自由文本 `summary`、`memory` 不参与对照。测试构造方法见 [legacy_row、mem0_row](../../knowledge/test/query/test_memory_shadow.py)。

## 验证与限制

按[离线检查](../engineering/agent-checks.md)运行 `Invoke-AgentCheck knowledge/test/query/test_memory_shadow.py test_memory_shadow`。该组使用受控 Mongo 集合、实际旧读取方法和 Mem0 客户端替身。授权和故障组 6 failed → 6 passed。批次和字段组 78 failed / 6 passed → 84 passed。伪造 guard 与时钟回退组 4 failed / 84 passed → 88 passed。未经授权没有提供者请求，所有请求均只读，日志未出现合成原文。

另用官方 [mem0ai 2.2.1](https://pypi.org/project/mem0ai/2.2.1/) 的同步 `Memory` 做隔离集成。安装包元数据标示 Apache-2.0，Python ≥3.10 且 <4。本机 Python 3.12.8。原虚拟环境没有 Mem0。独立环境将与原环境重叠的 26 个包锁为原版本，使用 [qdrant-client 1.20.1](https://pypi.org/project/qdrant-client/1.20.1/)，33 包通过 uv pip check。另一组 1.21.0 同样通过实验，但需 certifi ≥2026.10.19，高于原环境的 2026.4.22。未在原环境增删依赖，未验证完整应用加装后的全部兼容性。

|检查|本地实测和处置|
|---|---|
|读取隔离|每组两次独立运行，每次 38 个 get_all / search 作用域断言。按两字段查询只见 1 条，只传 user 见 3 条，只传 run 见 2 条。缺少实体过滤的两种读取均报错。组合过滤与回查均不可省略。|
|重复与纠错|相同内容重复 add(infer=False) 产生不同 ID。update 后读取新值，身份元数据的异主变更不生效。原生删除重试抛 ValueError。需服务端幂等收据，不能依赖 SDK 去重。|
|过期|原生 expiration_date 仅按 UTC 日期处理。到期当天仍可见，前一天到期记录不出现在默认搜索，但 get(id) 仍可取回。保留服务端秒级门槛。|
|清空和重开|4 个目标记录依次经历添加、一次更正、单条删除和按主体加代次批量删除。重开后目标域检索为空，其余 3 域未受影响。history 留下 9 行含旧值或新值的记录，messages 为 0 行。未满足物理清理要求。|
|模型与遥测|所有样本使用恒定四维嵌入，禁用 LLM 和自动推断。每次完整探针记录 7 次 add 嵌入、20 次 search 嵌入和 1 次 update 嵌入。模型请求及审计钩子观察到的联网、子进程尝试均为 0。未测试推断效果、真实向量质量、云端服务或费用。|
|隐私|SDK 默认启用遥测。必须在导入前设置 MEM0_TELEMETRY=false、MEM0_DIR 和隔离的历史路径。关闭后仍会创建本地 config.json。合成探针启用 SDK 调试日志，计到 7 条 DEBUG、2 条 INFO 带样本正文。需隔离第三方日志。若装有 spaCy 但缺模型，源码可尝试下载模型，本实验未装该扩展。|
|实际只读适配|下列独立脚本使用真实 Memory、Qdrant 本地目录及 SQLite，只有会话、LLM 与嵌入替身。单条合法、重复、清空依次观察到 match、rejected、empty。所有写操作仅用于准备和回收一次性合成实验数据，影子适配器不写入。|

## 最小复现

在仓库根目录用 PowerShell 新建独立临时环境。只有官方 PyPI 安装步骤需要联网。此处固定关键版本，完整预检另固定原环境的重叠包，其他机器的依赖解析结果可能不同。实验数据在单独进程的临时目录内自动回收，不要求访问已有服务或配置。

```powershell
$lab = Join-Path ([IO.Path]::GetTempPath()) ("mem0-check-" + [guid]::NewGuid().ToString("N"))
uv --no-config venv --python 3.12 $lab
$py = Join-Path $lab "Scripts/python.exe"
uv --no-config pip install --python $py --only-binary :all: --index-url https://pypi.org/simple mem0ai==2.2.1 qdrant-client==1.20.1 pydantic==2.13.3 numpy==1.26.4
uv --no-config pip check --python $py
```

以下 Python 代码可在 PowerShell 的单引号 here-string 中传给 `& $py -I -B -`。预期退出 0，输出含三个状态、9 条历史和 0 次网络尝试。脚本只复现核心结论，完整矩阵另含故障、重试、日志和过滤变体。

```python
# 运行环境为独立 Python 3.12，当前目录为项目根。仅生成临时合成数据。
import os, sys, logging, tempfile
from pathlib import Path
from contextlib import contextmanager, nullcontext
from types import SimpleNamespace
from unittest.mock import patch
from datetime import datetime, timedelta, timezone
from time import time

sys.path.insert(0, str(Path.cwd()))
from knowledge.processor.query_process.memory.contracts import Access, Target, Source
from knowledge.processor.query_process.memory.provider import Snapshot
from knowledge.processor.query_process.memory.shadow import Mem0Shadow

events = []
def offline(name, args):
    if name in {"socket.connect", "socket.getaddrinfo", "socket.sendto", "socket.sendmsg",
                "subprocess.Popen", "os.system", "os.startfile"}:
        events.append(name)
        raise RuntimeError("offline")
sys.addaudithook(offline)
with tempfile.TemporaryDirectory() as d:
    # 以下变量只作用于单独的实验进程。
    root = Path(d)
    system = os.environ["SystemRoot"]
    os.environ.clear()
    os.environ.update(SystemRoot=system, USERPROFILE=d, HOME=d, TEMP=d, TMP=d,
                      MEM0_TELEMETRY="false", MEM0_DIR=d, HF_HUB_OFFLINE="1")
    logging.disable(logging.CRITICAL)
    from mem0 import Memory
    from mem0.memory.main import EmbedderFactory, LlmFactory
    from mem0.memory import telemetry

    @contextmanager
    def open_db():
        cfg = {"history_db_path": str(root / "history.db"), "vector_store": {
            "provider":"qdrant", "config":{"path": str(root / "vectors"),
            "embedding_model_dims":4, "collection_name":"synthetic"}}}
        vec = SimpleNamespace(embed=lambda *a, **kw: [1., 0., 0., 0.])
        with patch.object(EmbedderFactory, "create", return_value=vec), \
             patch.object(LlmFactory, "create", return_value=object()):
            client = Memory.from_config(cfg)
            try:
                yield client
            finally:
                client.close()
                client.vector_store.client.close()

    access = Access(SimpleNamespace(actor="synthetic", scope="s1-g1", guard=nullcontext))
    with access.guard() as scope:
        pair = dict(user_id=scope.principal, run_id=scope.key)
    snap = Snapshot(1, Target(kind="single", item="A1"),
                    Source(user="u", assistant="a"), int(time()) + 300)
    meta = dict(version=snap.version, expires=snap.expires, target=snap.target.model_dump(),
                source=snap.source.model_dump())
    today = datetime.now(timezone.utc).date()

    with open_db() as c:
        def add(keys, expiry=None):
            return c.add("SYNTH", infer=False, metadata=meta, expiration_date=expiry,
                         **keys)["results"][0]["id"]
        def ids(keys):
            current = {r["id"] for r in c.get_all(filters=keys)["results"]}
            assert current == {r["id"] for r in c.search("scope", filters=keys)["results"]}
            return current
        a = add(pair)
        b = add(dict(pair, user_id="other"))
        s = add(dict(pair, run_id="s2-g1"))
        g = add(dict(pair, run_id="s1-g2"))
        assert ids(pair) == {a}
        assert ids({"user_id": scope.principal}) == {a,s,g}
        assert ids({"run_id": scope.key}) == {a,b}
        shadow = Mem0Shadow(c)
        assert shadow.observe(access, snap).status == "match"
        duplicate = add(pair)
        assert duplicate != a
        assert shadow.observe(access, snap).status == "rejected"
        expired = add(pair, today-timedelta(days=1))
        same_day = add(pair, today)
        assert ids(pair) == {a,duplicate,same_day}
        assert c.get(expired)["memory"] == "SYNTH"
        c.update(a, text="SYNTH_NEW")
        c.delete(a)
        assert not c.get(a) and len(c.history(a)) == 3
        c.delete_all(**pair)
        assert not ids(pair) and shadow.observe(access, snap).status == "empty"

    with open_db() as c:
        assert not c.get_all(filters=pair, show_expired=True)["results"]
        assert all(c.get(i) is not None for i in (b,s,g))
        retained = sum(len(c.history(i)) for i in (a,duplicate,expired,same_day))
        assert retained == 9
    assert not events and not telemetry.MEM0_TELEMETRY
    print("shadow: match / rejected / empty; history:", retained, "network:", len(events))
```
