# 单轮工作台的会话隔离与本机重启

## Context

上一阶段实测单轮即使不写历史也会新增持久会话登记。回收任务后控制记录仍在，空白和超长问题也会分配资源。不同端口不能隔离同名 Cookie，工作台过期后还缺少独立启动入口。

## Goals / Non-Goals

只为显式的单轮工作台隔离会话控制、拒绝无效请求、限制终态缓存，并提供可核实归属的独立本机启动入口。默认应用和双页启动契约保持。

## Decisions

工作台每个应用实例有独立会话表，容量 1024，按最后一次有效查询提交续期 30 分钟。使用单调时钟，过期后查找和重新登记时清除。满额拒绝新会话，已有会话仍可使用。服务不做历史恢复，过期或重启后旧号拒绝，客户下一次显式提交可新建。保留既有签名主体和授权复核。只对工作台使用独立 Cookie 名，保持合成预览的专名。每次授权仍须核实原主体、会话和应用。工作台任务的正文只供同步返回或 SSE 队列交付，不在公共任务结果副本保存。

保留原 start-agent-preview.cmd 及默认双页顺序，新增 start-workbench-preview.cmd，仅检查和打开 18767。检查器比对受信模板、完整公开目录、模拟标记、端口和前后进程归属。不引入浏览器绕行，验收仅用 --check 与 --no-open 和获准的内置浏览器。

### TASK-219 登记前拒绝无效输入

knowledge/api/query_router.py、knowledge/test/query/test_workbench_input.py。非法输入返回安全 422，不发身份、不触发会话、任务或工具。合法 1 至 2000 字正常处理，不变更原站。

### TASK-220 工作台实例隔离和到期

knowledge/api/{app,query_access,query_router}.py、knowledge/test/query/{workbench_preview,test_workbench_sessions}.py。实例只在内存认领自己的会话，复核归属与过期，不碰历史控制库。满额 503，过期和跨域 404。默认站 Cookie 保留。

### TASK-221 限制正文保留

knowledge/api/query_router.py、knowledge/utils/task_utils.py、knowledge/test/query/test_workbench_retention.py。工作台的任务结果不留正文副本，原 SSE 仅供所属订阅，过期销毁。旧应用终态与轮询不受影响。

### TASK-222 独立双击入口

start-workbench-preview.cmd、knowledge/test/query/{preview_launcher,preview_owner,workbench_preview,workbench_catalog,test_workbench_launcher}.py。仅为 18767 启动一次合成宿主，完整核对进程与动态页面。只读模式不启动，不匹配时不接管，原双页不变。

## Risks / Trade-offs

上阶段基础 4523 项、插件 426 项。明确新增工作台的 422、503 及到期拒绝，原站不迁移、不删除旧记录。内存限单进程，过期项按访问惰性清除。SSE 待交付队列保留原回收机制。仅合成手册、替身客户端与既有离线依赖，不开放生产。回退关闭工作台，撤销本阶段显式装配、结果选项及单独启动器。
