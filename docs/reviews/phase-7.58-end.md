# Phase 7.58 · 双屏刷新率输入验收

2026-12-27，Codex 按[启动与版本复审](phase-7.58-start.md)受托通过本地范围。可以在[实时重排](http://127.0.0.1:18770/front/chat.html)、[模拟单轮](http://127.0.0.1:18767/front/chat.html)或[多轮咨询](http://127.0.0.1:18765/front/chat.html)使用「H1 通过 D2 同时连接 S1 和 S2，1080p@75Hz 可行吗？」。页面只有合成资料。仅第一项使用本机真实 BGE。没有改变模型、提示词、重排阈值、手册、旧图、外部接口或存储。

## 行为与修复

按[本机验证说明](../engineering/agent-checks.md)准备环境，在 knowledge/test/query 下选择下列文件。测试先在旧代码运行。仅修改[共用双屏解析](../../knowledge/processor/query_process/agent/routing.py)。符号只能紧随分辨率单位和可选空格，必须跟完整刷新率。保留无分隔符时原有缺项提示及多轮规范化。

|任务与场景|证据|
|---|---|
|TASK-340 · SC-320 / TEST-320|test_explicit_display_rate.py 首次 24 失败、35 通过，修复后 59 通过。保留问句，位置换序不改屏幕端口，禁止残缺数字或规格，篡改目标仍被拒绝。|
|TASK-341 · SC-321 / TEST-321|test_explicit_rate_memory.py 先验证倒序、缺扩展坞和空格对照。4 失败、2 通过，错误时未形成待补设备。修复后扩充到 28 项，与 test_session_display_ports.py 联合 62 通过。试探不落入记忆，补齐、更正和再查均重新核验，非法输入撤下旧待补且旧版本返回 409。|
|TASK-342 · SC-322 / TEST-322|test_explicit_rate_delivery.py 初次 28 失败、32 通过。修复后 60 通过。对照两套单轮宿主的目标、计划、检索次数、引用、步骤与两种传输。120Hz 继续依目录规则判定，未替换成 75Hz。|

## TASK-343 · 实测

使用 [7.55 的冻结五题与传输约定](phase-7.55-end.md)。本机 CPU FP32 预热后用独立同源 httpx 客户端，禁用环境代理。用 bge_terminal.submit 分别核对两种交付的五题。四道双屏各增加一个同步和一个 SSE 输入，同步改用 1080p@75Hz，流式以 S2（HDMI）和 S1（VGA）换序并用 1080 P ＠ 75 赫兹。逐项与 bge_terminal._expected 核对正文、引用、来源和步骤。

|扩展坞|原写法与显式写法共同结论|每次原片数|步骤数|
|---|---|---:|---:|
|D1|不可行|4|5|
|D2|可行|4|5|
|D3|资料不足|3|7|
|D5|资料冲突|5|5|

两种传输再核对 1080p@120Hz、1080p@@75Hz、@75Hz、1080p@、1080p@7 5Hz。十次均澄清，未带引文。合计 28 次实际请求。验证仅针对这套已知目录，不推断召回率或真实用户问法覆盖率。

浏览器多轮实测，先用带全角符号和反序端口的扩展坞缺项。D2？仅追问，D1 不可行，更正为 D2 后可行且当前设备更新。模拟单轮 1080p@120Hz 资料不足，S6 与 S5 调序标明端口时 1080p@75Hz 得四条引用和两次补查。真实重排页 D2 的 75Hz 可行、120Hz 待补充、D5 的 75Hz 全角分隔符保留两条冲突原片。三页均已回到可开始新查询的状态。为使新语法生效，只重启了上述无在途连接的合成进程。此前临时会话随旧进程结束。

验前重放树 114caea4209bd37eae15917e0bc4a196425bc433，967 文件、2080 处相对链接、322 个场景。开发与重放目录各 8574 项基础（199.73、198.58 秒）、426 项插件（45.69、44.11 秒）通过，各有两条既有弃用警告。两个 LOCAL_CHECKS 均通过，release=false。两套 OpenSpec 严格检查均通过 67/67。

## 本机版本与回退

本机分支为 codex/agentic-rag-display-verified，基于[7.57](phase-7.57-end.md)新增一笔，只收本期 16 个文件。发布本机引用的条件为完整包在独立空库还原，核对文件、父链、Git 状态与严格规格，复跑显式写法、双屏、交付与多轮专项。用下面的命令恢复至新目录。解释器、本机配置、权重与服务都要单独准备。历史文档含本机路径，勿对外发布。

```powershell
$bundle = (Resolve-Path 'knowledge/temp_data/delivery/phase-7.58/agentic-rag-7.58.bundle').Path
$target = Join-Path $env:TEMP ('agentic-restore-' + [Guid]::NewGuid().ToString('N'))
git clone --branch codex/agentic-rag-display-verified --single-branch -- $bundle $target
if ($LASTEXITCODE) { throw '恢复失败' }
git -C $target fsck --full
git -C $target status --short --branch
git -C $target log -5 --oneline
```

回退可使用 7.57 版本，在原有空格模式下重启。Phase 4 仍有独立浏览器策略问题，TASK-065 不在本期关闭。真实性能、独立业务保留集和上线条件仍待核实。
