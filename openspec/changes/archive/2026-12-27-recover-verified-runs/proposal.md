# 核验结果恢复、取消与重连

## Why

[PRD-001](../../../../docs/prd/PRD-001-agentic-rag-product-assistant.md) 的 B1 场景中，核验完成与用户看到结果之间存在中断窗口。当前任务字典、一次性队列在进程消失后不能重连，直接重跑会重复调用工具或覆盖更新后的设备。

## What Changes

在隔离入口为单次核验任务分配独立运行与线程，持久记录终态和取消。真实 LangGraph 保存交付阶段的检查点，授权后从最新进度接续。最终结果与待补偿记忆同事务记录，在确定完成后按原版本重试。SSE 每次返回最新快照。

只允许回环、合成资料、每次独立临时库。不开放任意文本存盘，不保存身份凭证、用户问题、草稿或原始异常。不恢复检索中间步骤，不改变默认图、已有端点、生产依赖、真实历史和长期画像。不对外提交或发布。

## Capabilities

### New Capabilities

- `run-recovery` — 核验结果恢复、取消与重连。

### Modified Capabilities

无。仅限隔离候选。

## Impact

ADR-002、ADR-008、ADR-010、ADR-011、ADR-012。见[启动单](../../../../docs/reviews/phase-6-start.md)与[技术设计](design.md)。
