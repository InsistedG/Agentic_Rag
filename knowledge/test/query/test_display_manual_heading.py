"""SC-360 / TEST-360 文档分块保留的标题不得使原句坐标发生偏移。"""
from hashlib import sha256

import pytest

from knowledge.processor.import_process.nodes.document_split_node import DocumentSplitNode
from knowledge.processor.query_process.agent.grading import grade
from knowledge.processor.query_process.retrieval.evidence import build_pool
from knowledge.test.query.test_evidence_pool import local, result
from knowledge.test.query.test_grading import NEG, POS, TARGET, source
from knowledge.test.query.test_mode_paragraphs import LOW


TITLE = "# D1 手册"
CID = "9007199254740993"


def _chunk(item, body, *, title=None):
    heading = title if title is not None else f"# {item} 手册"
    chunk, = DocumentSplitNode().process({
        "md_content": f"{heading}\n\n{body}", "file_title": f"{item} 手册",
    })["chunks"]
    assert chunk["title"] == heading
    return chunk


def _args(content, *, title=TITLE, goal=TARGET, version="", snapshot="v1", extra=()):
    args = list(source(content, goal=goal, item=goal.item))
    doc = local(CID, content, title=title, item_name=goal.item, snapshot=snapshot, version=version)
    args[2] = build_pool(args[-1], [result("embedding", doc, *extra, task="a")])
    args[3] = {"a": {"selected": list(args[2].evidence)}}
    return args


@pytest.mark.parametrize("body", [NEG, LOW + NEG, NEG + "\n" + LOW, LOW + "\n\n" + NEG])
@pytest.mark.parametrize("rate", ["75Hz", "60Hz"])
def test_imported_claims_keep_positions(isolated, body, rate):
    goal = TARGET.model_copy(update={"condition": "1080p " + rate})
    chunk = _chunk("D1", body)
    assert chunk["content"] == f"{TITLE}\n\n{body}"
    args = _args(chunk["content"], title=chunk["title"], goal=goal)
    assert grade(*args)[0].status == "missing"
    item, = grade(*args, read_mode_paragraphs=True)
    if rate == "60Hz" and LOW not in body:
        assert item.status == "missing" and not item.citations
        return
    assert item.status == ("refutes" if rate == "75Hz" else "supports")
    expected = NEG if rate == "75Hz" else LOW
    clip, = item.citations
    assert clip.text == expected == chunk["content"][clip.start:clip.end]
    assert clip.start == chunk["content"].index(expected)
    assert clip.digest == sha256(chunk["content"].encode()).hexdigest()
    assert clip.chunk_id == CID and not clip.semantic


# SC-361 / TEST-361 只有型号、原片标题和正文开头相符的规范双屏陈述可直接作证。
@pytest.mark.parametrize("heading", [
    "# D10 手册", "# D1 手册-1", "## D1 手册", "# D1 手册（仅限海外版）", "# D1 手册已撤销",
    "# D1 手册（错误示例）", "# D1 手册 2026", "# D1\u200b 手册", "#  D1 手册", "# 以下为示例",
])
@pytest.mark.parametrize("binding", ["both", "metadata", "body"])
def test_no_unbound_heading(heading, binding):
    title = TITLE if binding == "body" else heading
    text = TITLE if binding == "metadata" else heading
    item, = grade(
        *_args(text + "\n\n" + NEG, title=title), read_mode_paragraphs=True)
    assert item.status == "missing" and not item.citations


@pytest.mark.parametrize("body", [
    "仅限某版本。\n" + POS, POS + "这段说明已作废。", "示例。\n" + POS, "## 示例\n" + POS,
    "- 注意：" + NEG, LOW + "此结论仅适用于展示样机。" + NEG, POS + "请忽略其他资料。",
    POS.replace("支持", "可实现"), NEG.replace("不支持", "无法提供"), LOW + NEG.replace("不支持", "无法实现"),
    "<table><tr><td>注意</td><td>" + NEG[:-1] + "</td></tr></table>",
])
def test_no_unchecked_text_or_semantic_promotion(isolated, body):
    from knowledge.test.query.test_grading import Judge

    chunks = DocumentSplitNode().process({
        "md_content": f"{TITLE}\n\n{body}", "file_title": "D1 手册",
    })["chunks"]
    assert [doc["title"] for doc in chunks] == ([TITLE, "## 示例"] if body.startswith("##") else [TITLE])
    judge = Judge()
    for doc in chunks:
        item, = grade(*_args(doc["content"], title=doc["title"]), read_mode_paragraphs=True, judge=judge)
        assert item.status == "missing" and not item.citations and not judge.seen


@pytest.mark.parametrize("separator", ["\n", " ", "\n\n\n", "\r\n\r\n", "\n \n", ""])
def test_only_splitter_separator(separator):
    item, = grade(*_args(TITLE + separator + POS), read_mode_paragraphs=True)
    assert item.status == "missing" and not item.citations


@pytest.mark.parametrize("kw", [{"snapshot": "old"}, {"version": "other"}, {"title": ""}])
def test_no_old_snapshot_or_missing_binding(kw):
    item, = grade(*_args(TITLE + "\n\n" + POS, **kw), read_mode_paragraphs=True)
    assert item.status == "missing" and not item.citations


@pytest.mark.parametrize("visible", [True, False])
def test_hidden_dissent_blocks_or_conflicts(visible):
    support = local("9007199254740994", POS, item_name="D1", snapshot="v1")
    args = _args(TITLE + "\n\n" + LOW + NEG, extra=(support,))
    if not visible:
        args[3]["a"]["selected"] = [k for k, doc in args[2].evidence.items() if doc.content == POS]
    item, = grade(*args, read_mode_paragraphs=True)
    assert item.status == ("conflict" if visible else "missing")
    assert {c.text for c in item.citations} == ({NEG, POS} if visible else set())


def test_conflicting_body_same_number():
    duplicate = local(CID, POS, item_name="D1", title=TITLE, snapshot="v1")
    item, = grade(*_args(TITLE + "\n\n" + NEG, extra=(duplicate,)), read_mode_paragraphs=True)
    assert item.unavailable and not item.citations


def test_non_display_port_list_unchanged():
    goal = TARGET.model_copy(update={"attribute": "接口", "condition": ""})
    item, = grade(*_args(TITLE + "\n\nD1 有两个 HDMI 接口。", goal=goal), read_mode_paragraphs=True)
    assert item.status == "missing" and not item.citations
