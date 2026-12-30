## 1. 实施及验证

- [x] 1.1 TASK-416 [SC-377 / TEST-377] knowledge/processor/query_process/agent/catalog.py 与 knowledge/test/query/test_display_options.py。核对 30 种完备或缺项条件、反向端口、越界及非完整候选。
- [x] 1.2 TASK-417 [SC-378 / TEST-378] knowledge/test/query 下 qwen_questions.py、bge_live_preview.py、test_manual_conditions.py。复用有界请求读取，仅手册入口提供预检。验证无工具、无会话、非法输入、确认后两种传输。
- [x] 1.3 TASK-418 [SC-379 / TEST-379] knowledge/test/query 下 manual_guide.py、bge_live_preview.py、test_manual_guide.py。实际内联脚本验证补项、取消与改问、异步竞态、引文高亮和输入隔离。
- [x] 1.4 TASK-419 [SC-380 / TEST-380] knowledge/test/query 下 manual_guide_preview.py、bge_live_preview.py、test_manual_guide_preview.py。独立轻量模拟，临时库替身，真实候选图。验证离线、同源、预检与失败不监听。
- [x] 1.5 TASK-420 [SC-377 / TEST-377, SC-378 / TEST-378, SC-379 / TEST-379, SC-380 / TEST-380] docs/README.md、docs/engineering/agent-checks.md、docs/STATUS.md、启动与验收单、正式规格。内置浏览器走查、两份回归与空仓恢复。
