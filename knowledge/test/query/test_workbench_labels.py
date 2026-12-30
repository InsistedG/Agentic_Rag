"""SC-232 / TEST-232 通过工作台真实脚本核对来源标签，浏览器与网络由 Node 替代。"""
import json
import re

import pytest

from knowledge.test.query.test_workbench_form import PAGE, replay


_SCRIPT = r"""
result=(async()=>{
 const sid='a'.repeat(48), tid='q_'+'c'.repeat(32), original=context.fetch;
 const rows=[];
 let headers;
 context.fetch=async (url,opts)=>{headers=opts.headers;return original(url,opts)};
 nodes.stream.checked=stream;
 for(const data of cases){
  response={session_id:sid,...(stream?{task_id:tid}:data)};
  await submit();
  if(stream){
   const source=streams.at(-1);
   source.frame('progress',data);
   assert.equal(nodes.evidence.textContent,'');
   source.frame('final',data);
  }
  assert.ok(!nodes.run.disabled);
  assert.ok(!('citation_origins' in calls.at(-1)[1]));
  rows.push({prefer:headers.Prefer,summary:nodes.summary.textContent,
    articles:nodes.evidence.children.map(article=>[
      article.text,...article.children.map(n=>[n.className||'',n.textContent])])});
 }
 return rows;
})();
"""


def _show(stream, *cases):
    return replay(f"const stream={json.dumps(stream)},cases={json.dumps(cases)};" + _SCRIPT)


def _row(item, cid, *hits):
    return dict(item=item, chunk_id=cid, hits=[dict(channel=c, round=r) for c, r in hits])


_FIRST = _row("D5", "9007199254740992", ("embedding", 1))
_NEXT = _row("D5", "9007199254740993", ("kg", 3), ("hyde", 2), ("embedding", 1))
_LAST = _row("S2", "-9223372036854775808", ("hyde", 2))
_BODY = "资料冲突，尚无法确认。请核对对应版本的手册。"
_EXTRA = ["定向补查 1", "复核条件 1", "重排剩余任务", "定向补查 2", "复核条件 2"]


def _terminal(rows, extra=_EXTRA):
    done = ["路径与取证", "核对必要条件", *extra, "整理可见证据", "核验陈述和来源", "答案已核验"]
    lines = [f"原句{i}〔{r['item']} · 原片 {r['chunk_id']}〕" for i, r in enumerate(rows)]
    return dict(status="completed", error="", outcome="conflict", done_list=done, running_list=[],
                answer="\n\n".join([_BODY, *lines, "S1 的接口未找到适用依据。"]))


@pytest.mark.parametrize("stream", [False, True])
def test_workbench_labels_request(stream):
    """TEST-232 / SC-232 同步与流式仅通过偏好头请求来源，旧响应仍可用。"""
    view, = _show(stream, _terminal([_FIRST]))
    assert view["summary"] == _BODY
    assert view["prefer"] == 'include="citation-origins"'


@pytest.mark.parametrize("stream", [False, True])
def test_workbench_labels_match(stream):
    """TEST-232 / SC-232 相邻大整数、负号、同片多句、补查与缺项按原片归属。"""
    refs = [_NEXT, _LAST, _FIRST, _NEXT]
    old = _terminal(refs)
    data = dict(old, citation_origins=[_FIRST, _NEXT, _LAST])
    shown, plain = _show(stream, data, old)
    labels = ["首轮 · 向量检索　/　补查 1 · HyDE 检索　/　补查 2 · 图谱回查", "补查 1 · HyDE 检索", "首轮 · 向量检索"]
    assert shown["summary"] == plain["summary"] == _BODY
    for i, row in enumerate(refs):
        article = [f"原句{i}", ["", f"{row['item']} · 原片 {row['chunk_id']}"]]
        assert shown["articles"][i] == [*article, ["origin", labels[i % 3]]]
        assert plain["articles"][i] == article
    assert shown["articles"][-1] == plain["articles"][-1] == ["S1 的接口未找到适用依据。"]


@pytest.mark.parametrize("rounds", [1, 2, 3])
def test_workbench_labels_limits(rounds):
    """TEST-232 / SC-232 64 条原片、九个命中及 INT64 边界。"""
    channels = ["embedding", "hyde", "kg"]
    hits = [(c, r) for r in range(1, rounds + 1) for c in channels]
    rows = [_row("A1", key, *reversed(hits)) for key in
            ("9223372036854775807", "-9223372036854775808", *map(str, range(62)))]
    data = _terminal(rows, [[], _EXTRA[:2], _EXTRA][rounds - 1])
    view, = _show(True, dict(data, citation_origins=rows))
    labels = [f"{r} · {c}" for r in ["首轮", "补查 1", "补查 2"][:rounds]
              for c in ["向量检索", "HyDE 检索", "图谱回查"]]
    assert len(view["articles"]) == 65
    for article in view["articles"][:-1]:
        assert article[-1] == ["origin", "　/　".join(labels)]


@pytest.mark.parametrize("stream", [False, True])
def test_workbench_labels_invalid(stream):
    """TEST-232 / SC-232 异常标签丢弃整组，原始结论和原片与未带标签时完全相同。"""
    data = _terminal([_FIRST, _NEXT])
    bad = [None, False, "PRIVATE", {}, [], [_FIRST], [_FIRST, _FIRST], [_FIRST, _NEXT, _LAST]]
    altered = [None, [], {}, dict(_NEXT, title="PRIVATE"), dict(_NEXT, item="S2"),
               dict(_NEXT, item=["D5"]), dict(_NEXT, chunk_id=9007199254740993),
               dict(_NEXT, chunk_id=[_NEXT["chunk_id"]]), dict(_NEXT, chunk_id="001")]
    invalid_hits = [None, [], {}, [None], [[]], _NEXT["hits"] * 2, _NEXT["hits"] * 4,
                    [dict(channel="kg", round=1, score=1)]]
    invalid_hits += [[dict(channel=c, round=1)] for c in ["web", "constructor", "__proto__", None, ["kg"]]]
    invalid_hits += [[dict(channel="kg", round=r)] for r in [-1, 0, 4, 2.5, "1", False, [1], None]]
    altered.extend(dict(_NEXT, hits=hits) for hits in invalid_hits)
    bad.extend([_FIRST, row] for row in altered)
    plain, *others = _show(stream, data, *(dict(data, citation_origins=value) for value in bad))
    assert plain["summary"] == _BODY
    assert others == [plain] * len(bad)


def test_workbench_labels_scope():
    """TEST-232 / SC-232 同号异主、超限、未完成或乱序阶段不得贡献来源。"""
    invalid = [([_FIRST, dict(_FIRST, item="S2")], _EXTRA),
               ([_row("D5", str(i), ("embedding", 1)) for i in range(65)], _EXTRA)]
    invalid.extend(([_NEXT], stages) for stages in ([], _EXTRA[:2], _EXTRA[:-1], _EXTRA[1:], _EXTRA[::-1]))
    cases = []
    for rows, stages in invalid:
        plain = _terminal(rows, stages)
        cases.extend([plain, dict(plain, citation_origins=rows)])
    views = _show(False, *cases)
    assert all(v["summary"] == _BODY for v in views)
    assert views[::2] == views[1::2]


def test_workbench_labels_narrow():
    """TEST-232 / SC-232 标签独立成行，在窄屏保留编号与换行空间。"""
    style = re.search(r"#evidence \.origin\s*\{([^}]+)\}", PAGE.read_text(encoding="utf-8"))
    assert style and "display:block" in style[1] and "overflow-wrap:anywhere" in style[1]
