# Tasks

## 1. 严格 TDD

- [x] 1.1 TASK-108 [SC-138 / TEST-138] 同范围反向陈述。Invoke-AgentCheck knowledge/test/query/test_grading.py test_b1_dissent。双向保护已选与漏选异议，不能据变体单独定论、引用、送裁判或写入。异型号、异条件、示例、问句、撤回和单口条件不干扰。

- [x] 1.2 TASK-109 [SC-139 / TEST-139] 必要目标绑定。Invoke-AgentCheck knowledge/test/query/test_decision_service.py test_b1_binding。受控服务拒绝错位任务，规划、检索和写入均为零。换序的等价目标、单品和双品对照仍可用。

- [x] 1.3 TASK-110 [SC-140 / TEST-140] 冲突键的判定隔离。Invoke-AgentCheck knowledge/test/query/test_decision_service.py test_b1_collision。完整保留证据池，仅受影响目标停用且不向裁判提交，严禁成功写入。其他独立反证可正常报告并标出故障。

- [x] 1.4 TASK-111 [SC-141 / TEST-141] 撤回与确认的意图区分。Invoke-AgentCheck knowledge/test/query/test_memory_dialog.py test_b1_confirmation。纯询问或明确不要忘记时只澄清，既有配置和版本保持。疑问型号不发布、不写成确认，沿用歧义更正的失效策略。真实遗忘、重放、切题与显式确认保留原约束。

- [x] 1.5 TASK-112 [SC-142 / TEST-142] 输入数值与设备边界。Invoke-AgentCheck knowledge/test/query/test_memory_dialog.py test_b1_tokens。拆分数字和型号不得拼成已知配置，零取证、零确认，合法的 1080p 75 Hz 与 120 Hz 正常。待补型号和完整查询使用相同边界。

## 2. 验收

- [x] 2.1 TASK-113 [SC-138 / TEST-138、SC-139 / TEST-139、SC-140 / TEST-140、SC-141 / TEST-141、SC-142 / TEST-142] 分项先失败再最小实现。冻结 12 题三档动作、工具与引用不得变化，45 轮五组记忆保留基线，全量离线和独立插件套件无失败或跳过。复核浏览器多轮与恢复、编号、链接、Git 与正式规格。

## 3. 验收前补审

- [x] 3.1 TASK-114 [SC-143 / TEST-143] 同代次的设备版本。Invoke-AgentCheck knowledge/test/query/test_memory_preview.py test_focus_revision。新页面获取当前版本并用于查询与清空，错误版本返回 409，禁止派发和清空。原键重试仍可确认，老客户端及默认入口保持兼容。

- [x] 3.2 TASK-115 [SC-144 / TEST-144] 记忆候选和交付绑定。Invoke-AgentCheck knowledge/test/query/test_memory_scope.py test_b1_eligibility。记忆资格拒绝错位或不完整回执，独立交付管理器也拒绝，保持原有正确回放。复用现有字段，不添加持久化状态。

- [x] 3.3 TASK-116 [SC-145 / TEST-145] 写作模型的可见引用。Invoke-AgentCheck knowledge/test/query/test_verified_answer.py test_b1_writer。同一目标的引用排列不改变完整性，规范化后按原顺序渲染。重复、遗漏、错配继续拒绝，独立否决后不重试。

- [x] 3.4 TASK-117 [SC-146 / TEST-146] 同品接口清单。Invoke-AgentCheck knowledge/test/query/test_grading.py test_b1_ports。同义清单不冲突，数量冲突不能单侧发布，非规范变体仅阻断，错误计数不成为确认事实，原文和坐标保持。
