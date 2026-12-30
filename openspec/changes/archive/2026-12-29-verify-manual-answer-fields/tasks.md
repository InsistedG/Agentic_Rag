## 1. Phase 16 分项实施和核验

下列路径以 knowledge/ 为根。按依赖顺序执行，先观察失败再最小实现，受托验收后勾选。

- [x] 1.1 TASK-616 [SC-546 / TEST-546] services/field_facts.py。test/query/test_field_facts.py 检查所问属性、原句值、对象和限定语。
- [x] 1.2 TASK-617 [SC-547 / TEST-547] services/field_action.py。test/query/test_field_action.py 覆盖等值单位、动作、额外承诺、反证与拒绝边界。
- [x] 1.3 TASK-618 [SC-548 / TEST-548] services/field_action.py。test/query/test_field_action.py 覆盖范围、按键身份、分句和最小差别对。
- [x] 1.4 TASK-619 [SC-549 / TEST-549] services/field_review.py。test/query/test_field_review.py 覆盖复核矩阵、冲突与归属。
- [x] 1.5 TASK-620 [SC-550 / TEST-550] services/field_review.py。test/query/test_field_agent.py 用真实图和模拟调用测试单品、双品、异常和取消。
- [x] 1.6 TASK-621 [SC-551 / TEST-551] evaluation/field_replay.py、field_pins.py 与 reports/phase16/。test/query/test_field_replay.py 检查可重建性、污染和计数。
- [x] 1.7 TASK-622 [SC-552 / TEST-552] evaluation/field_report.py、field_view.html、field_view.js、reports/phase16/index.html，test/query/test_field_report.py 和本期审批、评测及导航。
