# Phase 7.106 · 接入 Mem0 OSS 长期设备偏好

2026-12-28，用户指定 mem0ai/mem0 最新实现。依据[委托](delegation-2026-12-27.md)受托批准本机独立页的显式设备记忆，PRD-001 B1，ADR-008、009、010、012。沿用 7.105 的本机问答外发范围，Mem0 不调用外部模型。受托授权不含云端记忆、生产用户、旧数据迁移或原业务库写入。

[提案](../../openspec/changes/archive/2026-12-28-remember-manual-devices/proposal.md) · [设计](../../openspec/changes/archive/2026-12-28-remember-manual-devices/design.md) · [增量](../../openspec/changes/archive/2026-12-28-remember-manual-devices/specs/manual-device-memory/spec.md) · [任务](../../openspec/changes/archive/2026-12-28-remember-manual-devices/tasks.md)

只保存用户主动选择的一或两款商品，有效期 30 天。浏览器持有服务端随机签发的长期凭据，限本机、同浏览器，不能充当已登录 User。查询、答案和商品事实不得作为写入来源。先验证安装与删除，后在真实问答页开放显式保存。以受控存储记录版本，Mem0 保存选择。每次加载前检查归属及有效期，故障不静默回退至旧配置。切换选择时不自动覆盖记忆，忘记不影响其他浏览器。

验收要求包含真实 SDK 进程重启、双主体、同版竞写、撤销及过期、故障降级、重复回调、删除后文件检查和浏览器操作。回退可停用独立记忆开关，保留无记忆手册查询。不得宣称系统级擦除或跨设备身份。
