# Phase 6 · 交付恢复故障矩阵

2026-12-27 · [审批范围](../reviews/phase-6-start.md) · [记录](../reviews/phase-6-end.md) · [ADR-011](../adr/ADR-011-checkpoint-recovery.md)

## 依赖与选择

优先评估 MongoDB。临时探针在 Python 3.12.8、langgraph 1.2.2、checkpoint 4.1.1、pymongo 4.17.0 和 langgraph-checkpoint-mongodb 0.5.0 下用官方 Saver、BSON 和内存集合生成 3 份快照及 3 条写入。模拟第二集合清理失败时留下 3 条 writes，重试后清零。ttl=0 没有写 created_at，3600 才有。插件发布包未核实许可，未测试真实 MongoDB 事务与 TTL 延迟。暂不选为默认方案。

本轮仅限本机 SQLite，使用[固定依赖](../../knowledge/test/recovery/requirements.txt)。依赖装在独立临时目录，主虚拟环境不变。预检发现指定旧 checkpoint_id 会触发重放，默认嵌套图可能把检索原文和配置元数据一并存入检查点，原生异常会进入 writes。隔离交付图只传服务端线程及绑定指纹，不嵌套工具图。依赖升级前须重新验证四帧结构，不能复用不兼容的旧进度。

## 实际边界

- 当前进程按 `Access.guard` 绑定会话代次。Task Store 独立分配运行与线程。运行有效期默认 3600 秒，租约 45 秒，限服务端时钟。核验完成前中断只能失败，不自动重新取证。暂停后进度由检查点恢复，完整合成结果保存在任务库，完成前快照正文为空。过期线程由 purge 回收。指纹防意外错配，不能防止宿主数据库被恶意修改。
- [检查点](../../knowledge/processor/query_process/recovery/checkpoint.py)同连接、同事务验证线程、作用域、租约代次、有效时间和运行状态。只从最后完整的 seal 或 deliver 接续。取消与完成在同库争抢终态。待补偿与完成一并提交，来源键、原版本和目标在重试时不改变。副作用跨库可能多次尝试，依靠接收方收据去重。重复订阅只读，补偿由管理器显式执行。
- [独立进程实验](../../knowledge/test/recovery/test_restart.py)在禁网子进程调用 os._exit。8 个子进程覆盖旧字典丢失、图中断但未记暂停、图完成未记终态、提交后丢确认、无检查点以及取消。链式接管中 seal 和 deliver 各 1 次，核验替身 1 次。3 个检查点和 6 条写入增长为 4 和 7，提交后数量不变。最后 epoch=3，revision=4。一项小型合成任务占 36864 字节（加入持久时间水位后复跑，初版为 32768 字节），含库表开销，不外推生产容量。实验 TTL 60 秒、租约 10 秒，精确到期一并清理。
- [体验页](http://127.0.0.1:18766/front/chat.html)只使用合成目录和预置问题。浏览器只保存运行号，SSE 每次取最新快照。服务端签名和会话控制限本进程。刷新保留进度，服务重启后不能凭旧浏览器会话接管。每次新任务独立授权，不提供跨任务记忆查询。真实用户数据、生产索引、正式 SSE、正式历史和外部服务均未接入。

## 复验

按[离线环境](../engineering/agent-checks.md)准备。基础环境不需要 SQLite 插件。以下插件路径仅为本机本轮位置，新环境把列出的插件安装到独立目录后替换。

```powershell
Invoke-AgentCheck
$env:RECOVERY_SQLITE_TEST='1'
$env:PYTHONPATH="$env:TEMP\rg-checkpoints-55263b0adce247da82a9401b0e05f835\sqlite-overlay"
$temp = Join-Path $env:TEMP ('rag-accept-'+[Guid]::NewGuid().ToString('N'))
$cases = (Get-ChildItem -Path knowledge/test/query/test_recovery*.py).FullName
& $py -B -m pytest -q -s -p no:cacheprovider --tb=short --show-capture=no --basetemp $temp @cases knowledge/test/recovery
```

测试集分开计数。插件组包含基础测试中的交付测试及额外的真实 SQLite 检查点与子进程测试，不能与基础总数相加。

## 2026-12-27 · Phase 7.20 追加的真实副本集实验

**保留 SQLite。** 本节补充前文内存集合实验。单节点副本集可以执行多文档事务，官方 MongoDBSaver 0.5.0 原生接口未把检查点和待写记录纳入调用方的 ClientSession。需要另行设计同库授权、租约、事务与清理机制才能评估替换。未变更默认实现。

### 运行条件

在本机 Windows x86_64、Python 3.12.8 的独立环境中核实 langgraph 1.2.2、langgraph-checkpoint 4.1.1、pymongo 4.17.0、langgraph-checkpoint-mongodb 0.5.0、langchain-mongodb 0.11.0。安装环境用 pip check 核对。不要把 MongoDB 插件并入默认测试依赖。

服务来自 [MongoDB 官方发行目录](https://downloads.mongodb.org/current.json) 中的 [Windows Community 8.0.40](https://fastdl.mongodb.org/windows/mongodb-windows-x86_64-8.0.40.zip)。本次记录的 ZIP SHA-256 为 `24f564e8287ffde78bf7504452ca077f81e3f9f80412fac52b278691da9b2720`。仅提取 bin/mongod.exe，CLI 会核对该文件 SHA-256。此版本的 exe 在本机显示 NotSigned，来源校验依据为 HTTPS 官方发行目录及其包摘要。未安装为系统服务，不提供二进制再分发或许可结论。

从工作树根目录调用[隔离入口](../../knowledge/test/recovery/mongo_lab.py)。`$mongoPython` 为独立解释器，`$mongod` 为核验过的可执行文件绝对路径。只在受信单用户开发机运行，进程绑定随机回环端口、无认证，仅使用合成标记。脚本不接收数据库 URI 或现有目录，启动前后检查进程、端口、版本、命令行配置、唯一主节点和副本集。退出时回收本次目录，若进程遭强制中断需检查临时目录。

```powershell
& $mongoPython -I -B -X utf8 knowledge/test/recovery/mongo_lab.py --mongod $mongod
if ($LASTEXITCODE) { throw 'incomplete MongoDB measurement' }
```

[实验用例](../../knowledge/test/recovery/mongo_cases.py)只在此隔离进程里使用真实官方 Saver。结果中的 complete 代表本次测量完整，risks 列出未满足项，release 始终为 false。离线守卫与判据测试不启动数据库。

### 观测

| 检查 | 隔离实测 | 影响 |
|---|---|---|
| 暂停与恢复 | 合成标记图 seal 后暂停，重建 Saver 与图后读取下一步 deliver，二者各执行一次 | 仅验证单进程重建图，未验证宕机及主节点切换 |
| 会话范围 | 不同 thread_id 无记录，同一线程改传另一 scope 仍能读到 | 先按可信归属控制读取，不能把 scope 参数当权限检查 |
| 写入重试 | 相同路径重发稳定。切换 task_path 后，混合批次的第二项报 11000，第一项已落库 | 不能把批次错误视为全部回滚 |
| 跨集合同步 | 中止事务后，显式绑定 session 的对照记录已回滚，原生 Saver 的快照和待写记录仍在 | 仅共享同一 MongoClient 不保证原子性 |
| 取消与租约 | 事务快照读到 epoch 1 后，另一写入撤销并推进至 2。只读租约的事务仍提交 1 条标记。在同一事务中条件更新租约产生 112 写冲突，标记为 0 条。正常租约对照提交 1 条 | 任务条件更新要与检查点写入绑定在同一事务。该对照使用单独的实验集合，尚未实现 MongoDB 任务存储 |
| 已有索引 | 预先建立与官方键相同但不唯一的两个复合索引，构造 Saver 后二者仍非唯一 | 部署前检查索引选项，不能只对比字段 |
| 到期 | 两种配置都建索引、同值重开成功。ttl=0 时没有 created_at，观察窗口内未删除。ttl=3600 时写入日期，将合成记录时间调至 2000 年，真实 TTL 监视器清除了两个集合中的记录。改为 7200 时遇到索引选项冲突 | 必须由应用实施逻辑过期、明确核实 TTL 选项和日期，不能用异步物理删除作为授权边界 |

两次分别创建独立新实例，完整 JSON 结果一致。官方 Saver 相关 5 组共 22 项布尔检查，12 项满足，10 项未满足。额外的 3 个租约对照单列。服务端将 TTL 监视器间隔设为 1 秒，最多观察 6 秒，不据此推算线上清理延迟。未启用外部连接、已有业务库、多成员复制、主节点切换、跨设备身份或真实会话重放。

<details>
<summary>两次相同的原始测量结果，已排除动态标识及路径</summary>

```json
{
  "server": "8.0.40",
  "packages": {
    "pymongo": "4.17.0",
    "langgraph": "1.2.2",
    "langgraph-checkpoint": "4.1.1",
    "langgraph-checkpoint-mongodb": "0.5.0",
    "langchain-mongodb": "0.11.0"
  },
  "primary": true,
  "leases": {
    "read_only": {
      "write_conflict": false,
      "committed": 1,
      "epoch": 2
    },
    "fenced": {
      "write_conflict": true,
      "committed": 0,
      "epoch": 2
    },
    "current": {
      "write_conflict": false,
      "committed": 1,
      "epoch": 1
    }
  },
  "saver": {
    "checks": {
      "recovery": {
        "paused": true,
        "restored": true,
        "delivered_once": true,
        "foreign_blocked": false,
        "other_thread_empty": true
      },
      "writes": {
        "retry_stable": true,
        "distinct_paths": false,
        "batch_atomic": false
      },
      "transaction": {
        "control_rolled_back": true,
        "snapshot_rolled_back": false,
        "pending_rolled_back": false
      },
      "indexes": {
        "snapshot_unique": false,
        "pending_unique": false
      },
      "ttl": {
        "zero_index": true,
        "zero_dates": false,
        "zero_reopened": true,
        "positive_index": true,
        "positive_dates": true,
        "positive_reopened": true,
        "change_supported": false,
        "positive_purged": true,
        "zero_purged": false
      }
    },
    "errors": {},
    "risks": [
      "recovery.foreign_blocked",
      "writes.distinct_paths",
      "writes.batch_atomic",
      "transaction.snapshot_rolled_back",
      "transaction.pending_rolled_back",
      "indexes.snapshot_unique",
      "indexes.pending_unique",
      "ttl.zero_dates",
      "ttl.change_supported",
      "ttl.zero_purged"
    ],
    "complete": true,
    "release": false
  },
  "complete": true,
  "release": false
}
```

</details>
