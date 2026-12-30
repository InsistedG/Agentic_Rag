## Context

沿用 7.55 模型宿主与单轮页面。服务只监听 127.0.0.1 的 18770，模型加载前不监听。ADR-005 与 ADR-012 适用于权限与验证。

## Goals / Non-Goals

一键启动和复用，独立于其他三个聊天预览。保留只读检查。无开机自启、环境下载、后台常驻守护或既有进程接管。

## Decisions

- 复用 preview_launcher 的解释器切换、环境白名单、互斥和浏览器前二次检查。使用本地 python.txt 或工作树解释器。BAAI 目录只从被忽略的 knowledge/temp_data/preview/bge.txt 读取。以 UTF-8 读取单行绝对路径，允许 BOM 和尾部换行。拒绝多行、相对、网络位置。只使用受信权重。
- workbench_catalog.live_arguments(root) 给出与现有命令相同的参数列表，含 -I -B -X utf8、knowledge/test/query/bge_live_preview.py、模型根目录、--lifetime 28800。cwd 为工作树。正式派生前按 bge_probe.check_models 检查文件。--check 不载入权重。归属核验须匹配实际解释器、父子链、目录、参数、监听地址、前后身份和页面字节。
- 独立启动锁和进程锁。启动器在 360 秒内等待就绪，超时不结束进程。宿主预热前至退出持有独立锁，避免启动器提前退出造成并行加载。--no-open 仅启动或复用，--check 不创建锁、不启动宿主、不开页面。

## Risks / Trade-offs

只保证同一工作树的预热互斥。文件存在与本机进程检查不能证明模型来源可信或识别未改变页面的全部后端差异。冷启动耗时受机器资源影响。

## Migration Plan

撤下新命令与独立配置，继续使用 7.55 前台命令。其余工作台和默认查询图保持原样。
