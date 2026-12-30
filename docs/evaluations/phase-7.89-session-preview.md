# 双屏目录会话体验与对照

2026-12-27 · SPEC-129 · [启动](../reviews/phase-7.89-start.md) · [运行方式](../engineering/agent-checks.md#双屏目录会话) · [页面](../../knowledge/test/query/catalog_session_lab.html) · [本机体验](http://127.0.0.1:18777/front/chat.html)

## 数据与路径

[专属宿主](../../knowledge/test/query/catalog_session_preview.py)通过回环服务先禁外联，再装配 7 种合成型号的 35 个 Markdown 片段。按接法限定目录，使用真实的任务归属、会话管理、决策图、分段取证、陈述核验、SSE 和 SQLite 内存库。规划、检索和重排使用模拟客户端。页面没有普通历史接口，刷新建立空白视图。每次提交均由用户触发。覆盖范围是 H1 通过 D1、D2、D3 或 D5 同时接 S1（VGA）与 S2（HDMI）。手册只给出 1080p 的 60 Hz 和 75 Hz，不能用于真实设备选购。

## 内置浏览器操作

Codex 在 18777 上按下表顺序操作。页面首次显示 D1、75 Hz 示例，未提交时设备为空。浏览器完成后刷新复位。

|操作|实际页面表现|
|---|---|
|按默认条件提交，展开 D1 片号|不可行。原片 9300000000000012 显示不支持并用，展开为向量检索第 1 轮。|
|快捷改为 60 Hz，提交，再改回 75 Hz|先可行，再不可行。相同片号对应两句不同频率的依据，每次只展示本轮。|
|更正为 D5|手册有冲突。9300000000000042 同时显示支持和不支持，其余三项有各自依据。共五处引文、四片来源。无可续问的设备。|
|完整提交 D3、75 Hz|明确提示依据不足。仅 H1、S1、S2 有片号。|
|暂不填型号，提交，再从待补选项填入 D2 并提交|首次要求补型号，不显示旧引文。D2 可行，四项依据。|
|点击忘记设备并提交，先取消确认，再提交并确认|取消后 D2、75 Hz 仍可续问。确认后显示设备已忘记，目标及旧片号均撤下。|

临时设置浏览器宽度 320、375、768、841、1024、1440，扣除滚动条后的内容宽度分别为 305、360、753、826、1009、1425，逐项与滚动宽度相同。375 档确认 D5 两条相反陈述均可纵向阅读。已恢复默认视口。未验证实体手机、读屏软件与跨浏览器差异。

## 对照方法

开发和独立重放的七个文件逐字节一致。除入库测试外，两侧各运行以下 8 组，每组 4 轮。32 次提交均符合既有[双频手册参考终态](../../knowledge/test/query/bge_markdown_delivery.py)，比对原文、片号、检索渠道与轮次、执行步骤、错误字段及当前目标。这组检查使用旧实验的预期值，未重新加载 BGE 或 Milvus。

按[隔离环境说明](../engineering/agent-checks.md#选择解释器和检查范围)准备，将下段保存到工作树外临时目录的 `test_catalog_rounds.py`，在根目录执行 `& $py -B -m pytest -q -p no:cacheprovider $临时测试文件`。

```python
from knowledge.test.query.conftest import isolated
from knowledge.test.query.test_catalog_session_preview import client, send, consume, chain, focus
from knowledge.test.query.bge_markdown_delivery import _expected
import pytest

@pytest.mark.parametrize("dock", ["D1","D2","D3","D5"])
@pytest.mark.parametrize("stream", [True,False])
def test_matrix(client,dock,stream):
    sid=None
    for model,hz,q in [
        (dock,60,chain(dock,"1080p 60Hz").question),
        (dock,75,"改为 75 赫兹"),
        ("D1",75,chain("D1").question),
        (dock,75,"更正为 "+dock if dock!="D1" else "再查一下"),
    ]:
        version=focus(client,sid).headers["X-Device-Version"] if sid else None
        post=send(client,q,sid,stream=stream,version=version)
        assert post.status_code==200
        response=post.json()
        sid=response["session_id"]
        result=consume(client,response["task_id"])[-1][1] if stream else response
        expected=_expected(model+("-60" if hz==60 else ""),chain(model,f"1080p {hz}Hz"))
        assert {k:result[k] for k in expected}==expected
        target=focus(client,sid).json()["target"]
        if expected["outcome"] in ("unknown","conflict"):
            assert target is None
        else:
            assert target["item"]==model and target["mode"]==f"1080p {hz}Hz"
```

## 运行边界

本次从空闲端口真实启动，随后两次无浏览器启动与两次检查均是同一进程及创建时间。原 18776 仍在。仅测试替身触发默认浏览器启动，实际页面由 Codex 使用内置浏览器操作。手写输入只在当前页面保留，断流不会自动重发，重新读取当前设备不能恢复历史答案。页面按服务端剩余期限、设备版本与本轮终态更新。未实现跨标签页推送、跨进程恢复或实时模型评测。长时间活跃会话的回执上限仍待评估。
