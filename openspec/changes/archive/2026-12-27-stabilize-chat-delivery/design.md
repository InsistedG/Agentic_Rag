# 主聊天页的历史、清空和终态

## Context

主站首次读取历史时可以并发发送，响应迟到会擦掉新消息。读取失败后点击清空可能在确认后改用未显示的新代次。进度事件可提前解锁，错误响应会显示内部错误码。

## Goals / Non-Goals

仅修改原聊天页和离线检查，保留客户端与 HTTP 成功契约、默认图和独立多轮及恢复页。上一轮基础 4208、插件 426。用 Node 执行实际脚本和合成响应，隔离预览回归，浏览器只操作本机模拟页。不得读取或清空真实历史。异常则回退本页与预览模板差异，保留服务端保护。

## Decisions

在主聊天页将清空确认绑定已展示的会话代次，保护在途请求与唯一终态，并按原记录时间展示历史消息。

### TASK-210 历史加载与清空确认

knowledge/front/chat.html 的历史加载、清理与控件，knowledge/test/query/test_chat_history.py。首次加载期间不提交，草稿保留。失败有明确的重试入口，不自动提交删除。清空前必须显示对应历史，确认后不能改用另一代。待重试只用原键、原代次。

### TASK-211 单次完成和解锁

knowledge/front/chat.html 的发送与终态、knowledge/test/query/phase2_preview.py 的重复替换、knowledge/test/query/test_chat_terminal.py。进度不解锁。仅一次合法终态可显示成功，失败清除残稿并用中文提示，释放本轮控件，过期事件不能再改页面。保留旧图 delta。

### TASK-212 历史时间

knowledge/front/chat.html 的 formatTime、knowledge/test/query/test_chat_time.py。带时区与不带时区的 UTC 时间和秒值按本地时区展示，不将未知历史时间冒充当前时刻。

## Risks / Trade-offs

限制历史加载等待，失败后仅主动重读。服务端仍按当前代次拒绝过时请求，代次不是同一代次内的消息条数。

不自动重发查询。断线或超时只标记本页未确认，后台任务仍受原排他规则约束。

只调整显示。无偏移时间只接受服务端约定的 UTC ISO 格式，不推断任意日期格式。
