# Phase 7.70 · 同片多种模式的证据核验

## 复现与调整

[启动前](../reviews/phase-7.70-start.md)用真实评分器分别查询 1080p 60Hz 和 75Hz。对同一型号、同一双屏属性，下面两句分开入池时能给出支持和否定。合在同一原片后无论句序如何，均返回缺证。

> D1 在 1080p 60Hz 下支持 HDMI 与 VGA 同时输出。
> D1 在 1080p 75Hz 下不支持 HDMI 与 VGA 同时输出。

原[评分器](../../knowledge/processor/query_process/agent/grading.py)要求整片每句对当前目标均可识别。现在仅在服务器显式设置 read_mode_paragraphs=True 时，允许整片包含同型号、同属性、不同显示模式的独立规范陈述。所有句子必须完整核对，遇到限定、改写、示例、撤回等未通过的上下文仍拒绝直接作证。其他模式不会进入引文。说明书、附录标记沿用原规则。

只改变候选服务的确定性评分与来源回查。与 [7.67 的融合前筛选](phase-7.67-display-scope.md)相互独立。前者在已检索的原片中按原句定位，后者只排除整片明确说另一种模式的单句。开关均默认关闭。保留原始片号、整片摘要、原句及起止位置，不修改索引、检索、重排、模型或提示词。

## 冻结对照与故障

[实际工作台工厂与 HTTP 路由测试](../../knowledge/test/query/test_mode_paragraph_delivery.py)使用 H1、D2、S1、S2 的独立合成资料。**该组 D2 刻意在 75Hz 写成不支持，仅供本实验，在线预览的 D2 手册未变。** 客户端、预编码、模型和存储由测试替身提供。

|对照|结果|
|---|---|
|启用，合片或分片，句序正向或反向，单句筛选开或关，同步或 SSE|16 种组合，各自同会话 75→60→75，合计 48 次提交。依次不可行、可行、不可行。每次 4 个型号各一条对应条件的引用和首轮向量来源，均无补查。|
|关闭、缺省或仅开单句筛选，请求中伪造开启|两种传输共 6 项，均缺证，无引文，触发一次定向补查。|
|合片追加限定、撤回、示例或额外要求|共 8 项，D2 无有效依据，保留其他三项，整套不肯定。|
|D2 同一片 75Hz 既支持又否定|同条件保留两句，整套 5 条引文来自 4 个原片，结论冲突。60Hz 仍只引用该频率内容。|
|来源被替换|错坐标、摘要、原句、目标和极性均拒绝投影，关闭开关不能凭给定引文重建来源。|

## 额外一致性检查

开发和独立目录各执行一次下方命令，均为 1296 组。通过分片基线与预置标签双重比较。四个显示属性、三种模式各四种状态，保留至少两种模式有陈述的组合，逐个查询目标并颠倒排列。支持、否定、冲突分别 360 组，缺证 216 组。不开启时合片全部缺证。开启后与分片的状态、原句集合及原片坐标全部符合预期。

```powershell
@'
from itertools import product
from collections import Counter
from knowledge.test.query.test_grading import TARGET, grade, source
from knowledge.processor.query_process.agent.routing import DISPLAY_ATTRIBUTES
modes=("1080p 60Hz","1080p 75Hz","720p 75Hz")
verbs={"missing":(), "supports":("支持",), "refutes":("不支持",), "conflict":("支持","不支持")}
scores=Counter()
for attr, states, i, reverse in product(DISPLAY_ATTRIBUTES, product(verbs, repeat=3), range(3), (True, False)):
    if states.count("missing") > 1:
        continue
    sentences=[f"D1 在 {mode} 下{v} {attr}。" for mode,state in zip(modes,states) for v in verbs[state]]
    if reverse:
        sentences.reverse()
    doc="\r\n".join(sentences)
    goal=TARGET.model_copy(update={"attribute":attr, "condition":modes[i]})
    split,=grade(*source(*sentences,goal=goal))
    args=source(doc,goal=goal)
    legacy,=grade(*args)
    scoped,=grade(*args,read_mode_paragraphs=True)
    assert split.status == scoped.status == states[i] and legacy.status == "missing"
    assert sorted(x.text for x in split.citations)==sorted(x.text for x in scoped.citations)
    assert all(doc[x.start:x.end]==x.text for x in scoped.citations)
    scores[states[i]]+=1
print(dict(scores),sum(scores.values()))
'@ | & $py -B -X utf8 -
```

这些是复用合成标记的规则组合，不是独立业务样本。本轮没有新跑 BGE 或其他模型。查询目标变化、跨型号组合、复杂条件表格和真实召回质量不能由此推断。已运行的网页仍使用原规则。回退时移除 read_mode_paragraphs 即可。
