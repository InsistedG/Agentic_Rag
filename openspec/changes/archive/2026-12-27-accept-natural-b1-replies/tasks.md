# Tasks

## 1. 严格 TDD

- [x] 1.1 TASK-161 [SC-181 / TEST-181] 自然补充与错位保护。Invoke-AgentCheck knowledge/test/query/test_spoken_fill.py test_spoken_fill。「选 B2」「是 B2」「就 B1 吧」「刷新率是 75Hz」「75 赫兹」「分辨率为 1080p」「选 D2」重查且原有约束保留。问号只澄清，错位不标为沿用，候选目录之外、混用与拆分不生效。

- [x] 1.2 TASK-162 [SC-182 / TEST-182] 双屏首问。Invoke-AgentCheck knowledge/test/query/test_spoken_question.py test_spoken_question。只在本机多轮入口接受完整匹配，保留每个设备和目标条件，不将错误型号、额外限定或非法数值规范化为有效请求。

- [x] 1.3 TASK-163 [SC-183 / TEST-183] 待补试填。Invoke-AgentCheck knowledge/test/query/test_fill_controls.py test_fill_controls。仅在可信待补目标下显示对应试填按钮和输入提示，清晰区分选项与示例。保护已有草稿，无自动提交、无残留、无附加存储，兼容窄屏。

- [x] 1.4 TASK-164 [SC-184 / TEST-184] 交付保护。Invoke-AgentCheck knowledge/test/query/test_spoken_delivery.py test_spoken_delivery。核对实际结论、引文、记忆状态与过期阻断，不扩大既有访问范围。

## 2. 验收

- [x] 2.1 TASK-165 [SC-181 / TEST-181、SC-182 / TEST-182、SC-183 / TEST-183、SC-184 / TEST-184] 严格 TDD 和三组回归，冷启动两页并实际验收补充、试填、提问、刷新与恢复，完成编号链接复核。

## 3. 验收前补审

- [x] 3.1 TASK-166 [SC-185 / TEST-185] 模式边界。Invoke-AgentCheck knowledge/test/query/test_b1_mode_boundary.py test_b1_mode_boundary。单轮解析、候选服务校验、多轮补全均拒绝破碎数值与单位，保留合法间隔与完整三位刷新率。

## 4. 页面补审

- [x] 4.1 TASK-167 [SC-186 / TEST-186] 错位提示。Invoke-AgentCheck knowledge/test/query/test_fill_mismatch.py test_fill_mismatch。不沿用旧条件，不以泛化单品例子误导，提示原待补项和重发完整问题，正常换题与问候不受影响。
