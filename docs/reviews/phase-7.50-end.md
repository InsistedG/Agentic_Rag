# Phase 7.50 · 表格与补查交付验收

2026-12-27，Codex 受托核对[冻结范围](phase-7.50-start.md)和[逐题实测](../evaluations/phase-7.50-delivery.md)。SPEC-092。按[工程命令](../engineering/agent-checks.md)选择下列 knowledge/test/query 中的文件，pytest 禁用插件自动加载和缓存。实际权重在单独的隔离进程内测试。

## 红灯与复验

- TASK-311 · SC-297 / TEST-297。原 test_bge_bindings.py 36 通过。新 test_table_bindings.py 先 6 失败，加入表格副本及查询列表后 6 通过。并发错绑、二次消费、元数据类型和提示覆盖又出现 9 失败、33 通过。按完整提示和当前线程绑定后新 42、合计 78 通过。
- TASK-312 · SC-298 / TEST-298。test_table_terminal.py 缺模式参数 26 失败。增加入口仍有 18 失败、8 通过，复现直接沿用原金标时的终态与进度差异。独立核对排序、补查和零来源后新 26、旧 test_bge_terminal.py 75，合计 101 通过。拒绝补入空的来源字段、错误进度、反向说明正文和错位引文。
- TASK-313 · SC-299 / TEST-299。test_table_delivery.py 首轮 20 失败。接入实验接口后仍有 12 失败、8 通过。原接口对比无可见引文，缺失的来源投影不会检查回执，实验可能误收其他运行的回执。现独立重建证据池，复核全部计划、回执、每批排序、截断和 D1/D2 原方向片。新 20、旧 test_bge_delivery.py 18 合计 38 通过。再对控制器首次核验实收的排序注入少选、逆序、降级，复现 3 项漏检。增加逐轮快照后新 23 通过。仅补强离线校验，未改变正式无引文响应。
- TASK-314 · SC-300 / TEST-300。test_table_delivery_probe.py 命令和两个子进程选择 3 失败、3 通过。实现独立互斥入口后与 test_bge_probe.py 和 test_bge_delivery_probe.py 合计 55 通过。四份新测试加 test_bge_delivery.py 共 115 通过。
- TASK-315。验前重放 Git 树 9daaca98ceb103d30a75ceae478a537233caa4e3，882 个文件、1924 处链接，300 个场景均有任务和测试。开发树、重放树各 7246 项基础通过（192.42、191.09 秒）。各 426 项插件通过（55.52、54.47 秒）。各有两条来自 AnyIO 和 langchain-community 的弃用警告。两处 LOCAL_CHECKS 通过，release 仍为 false，holdout 和 semantic 未提供。OpenSpec 严格校验均为 61/61。

## 结论

受托通过本机实验并归档。业务处理、网页、真实数据和线上配置均未改变。仅有测试工具及说明。五道开发题同时经过真实模型和受控客户端，不能外推线上提升。真实规划、真实图谱写入、商品保留集、浏览器在线模型体验仍未验收。Phase 4 浏览器受阻项单独保留。回退时使用上一独立分支的探针、测试和说明。
