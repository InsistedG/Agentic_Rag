# 基准切分前检查

2026-12-27 · [启动单](../reviews/phase-7.93-start.md) · [审计实现](../../knowledge/evaluation/split_audit.py) · [测试](../../knowledge/test/query/test_split_audit.py) · [标注协议](benchmark-design.md)

## 现有数据能回答什么

16 组记忆脚本中，15 组至少有一轮与其它开发组存在逐字相同的输入。不能把已有脚本按行拆开，作为独立业务保留集估算泛化表现。重复可能来自问候、确认或设备变更等共用操作。它提示需要复核关联关系，无法单独证明训练泄漏。

[原冻结清单](../../knowledge/evaluation/agent_benchmark.py)仍报告路由 32、决策 12、记忆 45 轮，共 89 个位置、54 种原文。另对历史 mixed 验证指纹并计数 25 题。当前检查使用相同四份文件，先核实全部指纹，再把这 25 题也纳入输入重合统计。保留一条空输入控制题。未重写题面、标注、顺序、题集或旧分母。

|口径|输入位置|不同文本|重复文本种数|重复组内位置，含每组首个|与其他来源重合的位置|涉及记忆脚本|
|---|---:|---:|---:|---:|---:|---:|
|逐字|114|79|13|48|27|15 / 16|
|规范化|114|78|13|49|28|15 / 16|

|来源|位置|逐字与其它组重合|规范化与其它组重合|
|---|---:|---:|---:|
|mixed|25|0|0|
|路由|32|2|3|
|决策|12|8|8|
|记忆|45|17|17|

每个来源位置在该行只计一次。两两交集另按不同文本计数，逐字与规范化两档均为路由与决策 2、路由与记忆 2、决策与记忆 8。mixed 与另外三组分别为 0。多来源共享同一题时，不能相加得到去重样本数。

规范化使用 Unicode NFKC 和大小写折叠，移除空白及末尾中英文句号、问号、叹号。保留型号内的连接符、小数点、否定词和设备顺序。会把部分本应区分的输入归为待核对项，也无法识别所有同义表达。只做风险提示。不能自动改标、删题或据此宣布质量改善。

## 离线调用

在[隔离环境](../engineering/agent-checks.md#选择解释器和检查范围)用下列命令。仅限获准离线题与合成检查，不接受外部上传。

```powershell
& $py -B -c "from knowledge.evaluation.split_audit import development_inventory; print(development_inventory())"
& $py -B -m pytest -q -p no:cacheprovider knowledge/test/query/test_split_audit.py knowledge/test/query/test_agent_benchmark.py knowledge/test/query/test_quality_gates.py
```

下例只演示分区检测。标识采用 ASCII 字母或数字开头的别名，其余字符可含点、短横线、下划线和冒号，比较时忽略大小写。每个分区都是非空字典列表，分区内题键唯一。单轮题也要有组号。为多件商品列出所有商品族和手册版本，手册标识应包含对应产品及版本，避免所有第一版手册都共用一个标识。题面必须是规范化后非空的文本。每条记录只接收示例中的六个字段。

```python
from knowledge.evaluation.split_audit import audit_split

dev = dict(key="D-01", text="示例甲允许并用吗？", families=["series-A"],
           manuals=["manual-A-v1"], template="parallel", conversation="g1")
candidate = dict(key="C-01", text="示例乙能否同时使用两路？", families=["series-A"],
                 manuals=["manual-B-v1"], template="parallel", conversation="g2")
report = audit_split([dev], [candidate])
assert report["cross"]["families"] == report["cross"]["template"] == 1
assert report["affected_positions"] == 1
```

- `cross` 统计候选位置与标注开发组在题键、题面、规范化题面、商品族、手册版本、模板、会话组上的重合。题面两列还检查所有内置开发输入。各列分母都是候选位置数。同一位置命中多个商品族也只计一次该列。
- `within` 单列候选内部逐字或规范化重复组内的全部位置。不同题可以在分区内共享分组。所有风险取并集得到 `affected_positions`。
- 报告只有固定键和计数、布尔或空值。缺字段、额外标签和分区内重复题键拒绝整批。开发四组缺少完整的分组标注，始终返回 `frozen_groups_complete=false`。新传入的分组只在两个补充分区之间比较。不会凭文本推断分组或查阅任何真实保留集。

## 额外交叉验证

两个环境各运行 288 组。每组含一条合成开发记录和三条候选记录。题键、商品族、手册、模板、会话各有相交或分离两种设置，共 32 种。第一条候选与开发题的文字关系、第二条候选与第一条的文字关系分别取不同、仅规范化相同、逐字相同三种，第三条固定独立。预期计数直接从开关推导。核对输入对象保持不变、各轴及并集数字和原冻结报告。两侧各 864 个构造位置，479 个命中至少一项，预期均一致。构造的命中率没有业务含义。

真实独立题集尚缺完整的分组、授权快照和独立标注。检查不执行推理，不评估语义忠实度，不改变生产准入。
