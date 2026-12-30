"""将同一组真实工作台响应送进实际模板，逐项比较原片号和渠道。"""
import json
import re

from fastapi.testclient import TestClient
import pytest

from knowledge.test.query.decision_samples import chain
from knowledge.test.query.test_query_delivery import events
from knowledge.test.query.test_workbench_form import replay
from knowledge.test.query.test_workbench_preview import ORIGIN
from knowledge.test.query.workbench_preview import create_preview


_CASES = [
    ("H1 通过 D2 同时连接 S5 和 S6，1080p 75Hz 可行吗？", "可行", ["H1", "D2", "S5", "S6"]),
    (chain("D4").question, "不可行", ["H1", "D4", "S1", "S2"]),
    (chain("D5").question, "资料冲突", ["H1", "D5", "D5", "S1", "S2"]),
    (chain("D3").question, "资料不足", ["H1", "S1", "S2"]),
    ("C1 的接口", "资料不足", []),
    ("T1 的接口", "未完成", []),
    ("它有哪些接口？", "待补充", []),
    ("A1 的接口", "已核实", ["A1"]),
]
_LABELS = {"D4": "补查 1 · HyDE 检索", "S5": "补查 1 · HyDE 检索", "S6": "补查 2 · 图谱回查"}
_PREFER = 'include="citation-origins"'


def _capture(client, stream, prefer):
    rows = []
    sid = None
    for query, _, _ in _CASES:
        body = {"query": query, "is_stream": stream, "session_id": sid}
        post = client.post("/query", json=body, headers={"Prefer": _PREFER} if prefer else {})
        assert post.status_code == 200
        receipt = post.json()
        sid = sid or receipt["session_id"]
        assert sid == receipt["session_id"]
        frames = []
        if stream:
            response = client.get("/stream/" + receipt["task_id"])
            frames = events(response)
            assert [e for e, _ in frames].count("final") == 1 and frames[-1][0] == "final"
            assert "citation_origins" not in receipt and "citation_origins" not in str(frames[:-1])
        rows.append({"query": query, "post": receipt, "frames": frames})
    return rows


_REPLAY = r"""
result=(async()=>{
 const original=context.fetch, output=[], headers=[];
 context.fetch=(url,opts)=>{ headers.push(opts.headers.Prefer);return original(url,opts) };
 for(const row of rows){
   change('question',row.query,'input');
   response=row.post;
   nodes.stream.checked=Boolean(row.frames.length);
   await submit();
   for(const [name,payload] of row.frames){
     assert.equal(nodes.evidence.children.length,0);
     streams.at(-1).frame(name,payload);
   }
   assert.ok(!nodes.run.disabled);
   const refs=nodes.evidence.children.filter(line=>line.children.length).map(line=>
     [line.children[0].textContent,line.children[1]?.textContent??null]);
   output.push([nodes.state.textContent,refs,headers.at(-1)]);
 }
 return output;
})();
"""


@pytest.mark.parametrize("stream", [False, True])
def test_workbench_roundtrip(isolated, monkeypatch, stream):
    """TEST-234 / SC-234 同一页面连续提交，真实命中与页面逐条比对，关闭偏好不改变答案。"""
    app = create_preview(monkeypatch, ORIGIN)
    with TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}) as c:
        html = c.get("/front/chat.html").text
        catalog = json.loads(re.search(r'<script id="catalog" type="application/json">(.*?)</script>', html)[1])
        baseline = _capture(c, stream, False)
        shown = _capture(c, stream, True)
    displayed = replay("const rows=" + json.dumps(shown) + ";" + _REPLAY, catalog)
    for case, old, current, page in zip(_CASES, baseline, shown, displayed, strict=True):
        _, label, items = case
        state, refs, requested = page
        assert state == label and requested == _PREFER
        left, right = [r["frames"][-1][1] if stream else r["post"] for r in (old, current)]
        assert "citation_origins" not in left
        for key in ("status", "answer", "outcome", "error", "done_list"):
            assert left[key] == right[key]
        actual = re.findall(r"〔([A-Z][0-9]) · 原片 ([0-9]+)〕", right["answer"])
        assert sorted(item for item, _ in actual) == sorted(items)
        assert len(set(actual)) == len(actual)
        assert refs == [[f"{item} · 原片 {cid}", _LABELS.get(item, "首轮 · 向量检索")]
                        for item, cid in actual]
        if "D5" in items:
            assert {cid for item, cid in actual if item == "D5"} == {"9154846122156158", "9247721863588916"}
        if not items:
            assert "citation_origins" not in right
