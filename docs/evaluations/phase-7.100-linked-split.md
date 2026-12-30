# 评测切分时应整组复核多少题

2026-12-27 · [受托范围](../reviews/phase-7.100-start.md) · [实现](../../knowledge/evaluation/split_audit.py) · [专项](../../knowledge/test/query/test_linked_split.py) · [原逐题统计](phase-7.93-split-audit.md)

## 现有记忆脚本

冻结资料共 16 段、45 轮。与混合检索、路由、决策三类开发题比较，仅按真实存在的脚本边界统计，逐字和规范化两种口径结果一致。

|口径|数量|含义|
|---|---:|---|
|直接重合|17 轮|题面也在另外三类输入中的至少一类出现|
|受影响的脚本|15 段|至少有一轮直接重合|
|整段涉及|43 轮|取上述 15 段中全部轮次，含直接重合的 17 轮|
|仅因同一脚本关联|26 轮|需要与直接命中的轮次放在同一分区处理|

不能把 43 轮都称为重复题。没有直接命中的另一段仍缺完整商品族和手册分组，不能拿剩余两轮充当独立测试。

## 新数据如何统计

先使用[原切分检查](phase-7.93-split-audit.md)的字段约束、大小写规则、输入校验和冻结文件指纹。两个入口分别回答逐题与整组问题。稳定题键用于直接比对。候选内禁止重复题键。若候选题共享任一同字段标记，包括商品族、手册、模板、会话或规范化题面，则放入同一个候选组。多值标记可以连接多个原先分开的组。不同字段同名不产生联系，开发行不作为候选间的桥。

示例中 A 与开发资料有相同商品族，B 与 A 属于同一会话，C 与 B 共用模板，D 与 C 使用同一手册，E 与 D 属于另一相同商品族，F 独立。逐题只看到 A 直接命中。整组报告给出两个候选组，最大组五题，新增四个关联位置，A 到 E 一起复核。

|返回字段|含义|
|---|---|
|`positions`、`groups`、`largest_group`|候选位置数、连通组数、最大组题数|
|`direct_cross_positions`|与开发资料直接重合的位置数，每题即使命中多项也只算一次|
|`cross_groups`、`cross_group_positions`|至少一次直接交叉的组数和其中的位置数|
|`linked_only_positions`|上述位置中扣除直接交叉位置后的新增数量|
|`duplicate_positions`|候选内按规范化题面重复的位置数，含首次出现|
|`review_groups`、`review_positions`|直接交叉组和候选内题面重复组的并集，逐组复核|

多条候选题共享一个标签并不自动触发复核。只有其中某题与开发输入直接重合或候选内有重复题面才触发。标签过粗会让单个组很大，应先核实标注粒度。计数不能作为删题理由。没有完整标注时不得据此宣称独立性，`frozen_groups_complete` 和 `release` 始终为假，`holdout` 和 `semantic` 为空。

## 离线复验

按[离线流程](../engineering/tdd.md)运行 `python -B -m pytest -q -p no:cacheprovider knowledge/test/query/test_linked_split.py knowledge/test/query/test_split_audit.py`。需要在 Python 里核实脚本时可用下列示例。

```python
from knowledge.evaluation.split_audit import development_script_exposure

report = development_script_exposure()
assert report["turns"] == 45
assert report["exact"]["direct_turns"] == 17
assert report["exact"]["script_turns"] == 43
```

专项用独立两两比较与连通分量遍历，覆盖 128 组组合及换序、2500 题多值链。另按种子 7100 对照 600 批合成数据，每批 3 条开发题、1 到 12 条候选题。两份环境各 3749 个候选位置，1716 个组，2232 个直接交叉位置、829 个仅经关联命中的位置。加入内部题面重复后整组并集为 3110 个位置。计数、打乱顺序和输入不变性均与独立对照一致。随机构造比例不代表业务数据的重复率。
