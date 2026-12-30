# Tasks

## 1. 严格 TDD

- [x] 1.1 TASK-144 [SC-167 / TEST-167] 短期待补状态。Invoke-AgentCheck knowledge/test/query/test_pending_target.py test_pending_target。新增类型只允许显式会话澄清、无取证无引用，短期限和原有过期规则有效，旧形状保持。

- [x] 1.2 TASK-145 [SC-168 / TEST-168] 双品对照承接。Invoke-AgentCheck knowledge/test/query/test_compare_followup.py test_compare_followup。只补 B1 或 B2，确认后分别查两款并展示来源，不能借单品旧指代。重复型号澄清，不得失败或当单品。

- [x] 1.3 TASK-146 [SC-169 / TEST-169] 双屏模式承接。Invoke-AgentCheck knowledge/test/query/test_mode_followup.py test_mode_followup。明确补充后按原接法重新检索，不支持的 120Hz 不得沿用 75Hz，缺两项、问号、额外条件不推断。

- [x] 1.4 TASK-147 [SC-170 / TEST-170] 隔离及交付。Invoke-AgentCheck knowledge/test/query/test_pending_delivery.py test_pending_delivery。新待补仅预览启用。同步和 SSE 均受版本、期限和身份限制，迟到不交付，试探不续期，旧失效目标不能复活。

- [x] 1.5 TASK-148 [SC-171 / TEST-171] 多轮体验入口。Invoke-AgentCheck knowledge/test/query/test_followup_page.py test_followup_page。用户可发现两个新问法，试填不提交不覆盖，当前设备准确标出已知与待补，收起无关动作，旧入口兼容。

- [x] 1.6 TASK-149 [SC-172 / TEST-172] 原片编号展示。Invoke-AgentCheck knowledge/test/query/test_signed_receipt.py test_signed_receipt。多轮页及已有决策模板按规范字符串完整展示、统计原片，不丢负号或经浮点转换，替身按原编号回填。

## 2. 验收

- [x] 2.1 TASK-150 [SC-167 / TEST-167、SC-168 / TEST-168、SC-169 / TEST-169、SC-170 / TEST-170、SC-171 / TEST-171、SC-172 / TEST-172] 各项先见有效失败后复验。完整基础回归、插件回归、冻结业务与记忆配对保持，冷启动并在浏览器走查合成多轮和恢复。复核编号与归档。
