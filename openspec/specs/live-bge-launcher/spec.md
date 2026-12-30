# live-bge-launcher Specification

## Purpose

为受控的本机模型工作台提供可重复执行的启动和检查方式。加载期间避免多次占用模型资源，仅在服务进程、配置和页面均符合本机预览要求时打开浏览器。

## Requirements

### Requirement: SPEC-097 本机模型启动与归属核验

系统 MUST 只在用户选择本机 BGE 工作台且环境合格时启动预览，拒绝打开未经确认的实例。关联 PRD-001、ADR-005、ADR-012。

#### Scenario: SC-317 进程与页面归属

- **WHEN** 启动器检查 18770
- **THEN** 只认可本机回环、同工作树、同解释器链、预定命令和本机模型页面。若归属改变或正文不一致则阻断。
- **验证** TEST-317，test_bge_preview_owner.py。

#### Scenario: SC-318 启动选择与复用

- **WHEN** 双击或选择只检查、不开页
- **THEN** 单独启动或复用实时工作台，拒绝缺失的配置、权重、冲突模式和已占用的错误端口。检查模式不启动模型，无下载。原入口兼容。
- **验证** TEST-318，test_bge_launcher.py 和本机 CLI。

#### Scenario: SC-319 加载期间互斥

- **WHEN** 预热未完成或出现启动错误
- **THEN** 同一工作树最多一个模型进程进入加载，退出或失败后可重试。等待有上限。不会终止原服务。
- **验证** TEST-319，test_bge_start_lock.py 和冷启动走查。
