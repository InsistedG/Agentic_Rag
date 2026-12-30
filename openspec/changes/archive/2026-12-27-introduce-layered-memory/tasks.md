# Tasks

见[启动单](../../../../docs/reviews/phase-5-start.md)，按顺序保存每项原始结果。

## 1. 记忆范围与来源

- [x] 1.1 TASK-066 [SC-100 / TEST-100] 冻结多轮对照。Invoke-AgentCheck knowledge/test/query/test_memory_baseline.py test_memory_baseline。冻结独立脚本，现有单轮服务和旧摘要读取行为留证。

- [x] 1.2 TASK-067 [SC-101 / TEST-101] 授权和工作层。Invoke-AgentCheck knowledge/test/query/test_memory_scope.py test_memory_scope。读写前核验作用域，工作值随轮结束丢弃，匿名无 User 权限。

- [x] 1.3 TASK-068 [SC-102 / TEST-102] 持久值与写入资格。Invoke-AgentCheck knowledge/test/query/test_memory_scope.py test_memory_eligibility。只接受有来源的结构化目标与终态，拒绝任意文本、商品能力及旧失败答案。

## 2. 版本与撤销

- [x] 2.1 TASK-069 [SC-103 / TEST-103] 受控读写。Invoke-AgentCheck knowledge/test/query/test_memory_provider.py test_memory_store。单一确认记录，重放无重复副作用，所有者和版本可核对。

- [x] 2.2 TASK-070 [SC-104 / TEST-104] 更正与竞争。Invoke-AgentCheck knowledge/test/query/test_memory_provider.py test_memory_correction。过期版本不可覆盖新值，只认已提交收据，同版并发仅一项生效。

- [x] 2.3 TASK-071 [SC-105 / TEST-105] 撤回与删除重试。Invoke-AgentCheck knowledge/test/query/test_memory_provider.py test_memory_forget。逻辑撤回先完成，明确物理待办，重试仅清理旧版本。

- [x] 2.4 TASK-072 [SC-106 / TEST-106] 有效期和授权撤销。Invoke-AgentCheck knowledge/test/query/test_memory_provider.py test_memory_expiry。到期即停用，旧权限不可读写，回退时钟不复活已过期项。

## 3. 候选提供者与多轮调用

- [x] 3.1 TASK-073 [SC-107 / TEST-107] 旧工具及 Mem0 只读对照。Invoke-AgentCheck knowledge/test/query/test_memory_shadow.py test_memory_shadow。请求绑定服务端作用域，返回前逐条复核，异常隔离且无写调用。

- [x] 3.2 TASK-074 [SC-108 / TEST-108] 目标补全。Invoke-AgentCheck knowledge/test/query/test_memory_dialog.py test_memory_dialog。只继承明确相关条件，重新检索并核验，故障和歧义不能沿用旧值。

- [x] 3.3 TASK-075 [SC-109 / TEST-109] 写入和失效竞争。Invoke-AgentCheck knowledge/test/query/test_memory_dialog.py test_memory_delivery。失效后不发布旧结果，正常单轮可降级，重复与不合格响应不写成功记忆。

## 4. 体验和对照

- [x] 4.1 TASK-076 [SC-110 / TEST-110] 隔离聊天页。Invoke-AgentCheck knowledge/test/query/test_memory_preview.py test_memory_preview。真实会话校验下连贯多轮，界面标注合成来源，匿名无跨会话记忆。

- [x] 4.2 TASK-077 [SC-111 / TEST-111] 分组回放。Invoke-AgentCheck knowledge/test/query/test_memory_baseline.py test_memory_pairs。报告有效轮次、纠错、污染、遗忘、写入和时延，真实与替身分列。

## 5. 阶段复核

- [x] 5.1 TASK-078 [SC-100 / TEST-100 至 SC-111 / TEST-111] 检查全量回归、页面、失败探针、链接、编号、Git 范围与 OpenSpec。更新任务、状态页、验收记录和文档索引。满足验收条件才同步正式规格，核对归档后正文。
