# Phase 7.1 · 重新打开本地体验页

[委托](delegation-2026-12-27.md) · [提案](../../openspec/changes/archive/2026-12-27-reopen-local-previews/proposal.md) · [设计](../../openspec/changes/archive/2026-12-27-reopen-local-previews/design.md) · [规格](../../openspec/changes/archive/2026-12-27-reopen-local-previews/specs/local-previews/spec.md) · [任务](../../openspec/changes/archive/2026-12-27-reopen-local-previews/tasks.md)

2026-12-27，Phase 7 受托归档后新增的本地交付维护。基于 codex/agentic-rag 的 5962915 和既有未提交差异。让用户在本机回环服务退出后双击一次重新体验多轮和恢复。只服务于原合成页面，不接真实客户、模型或数据库。 不添加系统服务、定时任务、防火墙例外、默认端口切换或联网安装。不读取 .env，不提交本机路径、二进制依赖和配置。拒绝陌生占用，不结束现有进程，不试探已被禁用的地址。


基于 [PRD-001](../prd/PRD-001-agentic-rag-product-assistant.md) 和 ADR-008、010、011、012。复用 memory_preview 与 recovery_preview 两个宿主和现有授权边界。固定 127.0.0.1 的 18765 与 18766，最多 86400 秒。启动前使用运行这两个宿主的 Python 3.12 环境和已装的 psutil 核对监听者、主进程或虚拟环境父进程、启动参数以及工作树。通过无代理、无重定向的本机只读请求比较 HTML，打开之前再确认。该校验用于防止误开其他服务，不提供对恶意本机管理员的防护。

Windows 双击入口从脚本位置定位独立树，不要求绑定全局环境。允许使用本机已验证解释器和 SQLite 插件的本地缓存，路径记录于被 Git 忽略的 knowledge/temp_data/preview 下。插件必须来自已有隔离目录并按版本预检，仅挂到恢复子进程。临时配置缺失时尝试本树虚拟环境，禁止自动下载。只允许双击者打开固定地址。自动验收采用 --check、--no-open 和隔离替身，不用命令行操纵浏览器。


|任务|规格及场景|验证|涉及文件|验收条件|
|---|---|---|---|---|
|TASK-104|SPEC-046 / SC-135|TEST-135|knowledge/test/query/preview_owner.py、knowledge/test/query/test_preview_owner.py|test_preview_owner。只认回环、预期启动命令、解释器和工作目录，同一进程返回本版模板才可打开。陌生占用和重定向都不得跟随，无法确认时拒绝|
|TASK-105|SPEC-046 / SC-136|TEST-136|knowledge/test/query/preview_launcher.py、knowledge/test/query/test_preview_launcher.py|test_preview_launcher。只从固定入口开多轮与恢复，子进程独立、隐藏、限时。插件缺失不影响多轮，复用时不能再次启动，无外部连接|
|TASK-106|SPEC-046 / SC-137|TEST-137|knowledge/test/query/preview_launcher.py、knowledge/test/query/test_preview_launcher.py、start-agent-preview.cmd|test_preview_command。同时只有一个启动者，检查模式不启动服务或浏览器。正常入口只打开确认可用的页，失败提示不展示异常正文|

TASK-107 复核归属和冷启动、热复用、无浏览器检查模式，完整回归，更新状态、文档入口和验收，保留现有受托浏览器证据。不得让测试中断用户已打开的服务。回退时停止使用辅助脚本，沿用手工隔离启动方式。无架构变更。

## 受托决定

2026-12-27，材料 4/4，严格校验 15/15，前序编号至 SPEC-045、SC/TEST-134、TASK-103。按用户本次授权通过 Phase 7.1 本地维护，实施前 0/4。归属接口以 inspect_preview(port, root, python) 返回 free、ready、starting 或 blocked，只在本机端口归属通过后发起就绪检查。现场验证不替换用户已打开的进程。
