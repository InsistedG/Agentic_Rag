"""TEST-195 / SC-195 本地手册的明确状态只沿同一原片身份合并。"""
import pytest

from knowledge.processor.query_process.retrieval.evidence import build_pool
from knowledge.test.query.test_evidence_pool import local, result, scope, web


CID = "9223372036854775807"
MANUAL = "D1 模拟手册"


@pytest.mark.parametrize("title", [
    "D1 模拟手册（已作废）", "错误示例", "【已撤回】输出说明", "D1 手册已经撤销",
    "D1 - 失效", "D1 [无效]", "输出说明：作废", "错误示例：双屏输出", "本节已撤回",
    "D1 已作废", "【 已 撤 回 】手册", "D1 错误示例",
])
@pytest.mark.parametrize("turn,task", [(1, "root"), (2, "other")])
def test_manual_title_pool_retains_markers(title, turn, task):
    """TEST-195 / SC-195 多渠道、任务和轮次的普通标题不得覆盖明确状态。"""
    first = result("embedding", local(CID, title=MANUAL))
    marked = result("hyde", local(CID, title=title, item_name="D1", rank=3), turn=turn, task=task)
    later = result("kg", local(CID, title="输出说明"), turn=3)
    request = scope(snapshot="A")
    pool = build_pool(request, [first, marked, later])
    assert pool == build_pool(request, [later, marked, first, marked])
    doc, = pool.evidence.values()
    assert (doc.title, doc.item_name, doc.chunk_id, doc.content) == (title, "D1", CID, "原片")
    assert [(h.channel, h.task, h.round, h.rank) for h in pool.hits] == [
        ("embedding", "root", 1, 1), ("hyde", task, turn, 3), ("kg", "root", 3, 1),
    ]
    assert first.candidates[0].title == MANUAL


@pytest.mark.parametrize("title", [
    "", "D1（未作废）", "尚未失效", "作废记录的处理方式", "如何撤回", "错误示例的处理方式",
    "信号失效排查", "是否已撤销？", "未 作废", "D1 正常章节", "D1 手册已作废吗",
    "如何 撤回", "作废 记录的处理方式", "D1 非错误示例", "D1  未  作废",
])
def test_normal_titles_keep_first_nonempty_value(title):
    request = scope(snapshot="A")
    original = result("embedding", local(CID, title=MANUAL))
    other = result("kg", local(CID, title=title))
    doc, = build_pool(request, [other, original]).evidence.values()
    assert doc.title == MANUAL


def test_same_result_and_scoped_titles():
    first = local(CID, title=MANUAL, version="1")
    marked = local(CID, title="已作废", version="1", rank=2)
    rows = [result("embedding", first, marked, local(CID, title=MANUAL, version="2"),
                   local(CID, title=MANUAL, version="1", snapshot="B")),
            result("web", web("原片", 1, "https://example.invalid/a", MANUAL),
                   web("原片", 2, "https://example.invalid/a", "已撤回"))]
    pool = build_pool(scope(snapshot="A"), rows)
    assert len(pool.hits) == 6 and not pool.conflicts
    assert {(d.source, d.snapshot, d.version): d.title for d in pool.evidence.values()} == {
        ("local", "A", "1"): "已作废", ("local", "A", "2"): MANUAL,
        ("local", "B", "1"): MANUAL, ("web", "", ""): MANUAL,
    }


@pytest.mark.parametrize("body,owner", [("异文", "D1"), ("原片", "D2")])
def test_title_does_not_mask_conflicting_content_or_owner(body, owner):
    rows = [result("embedding", local(CID, title=MANUAL, item_name="D1")),
            result("kg", local(CID, body, title="已作废", item_name=owner), turn=2)]
    pool = build_pool(scope(snapshot="A"), rows)
    assert len(pool.hits) == 2 and not pool.evidence
    assert set(pool.conflicts) == {hit.key for hit in pool.hits}
