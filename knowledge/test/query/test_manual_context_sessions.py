"""SPEC-143 · 独立的 35 片手册对照，所有材料均为合成。"""
from hashlib import sha256
import json

import pytest

from knowledge.api.session_workbench import create_session_workbench
from knowledge.processor.query_process.agent.catalog import B1Catalog
from knowledge.test.query import test_catalog_session_page as page
from knowledge.test.query.decision_samples import ATTR, DecisionLab, chain
from knowledge.test.query.test_agent_query_service import _build
from knowledge.test.query.test_catalog_session_http import focus, submit_result
from knowledge.test.query.test_display_manual_heading import _chunk
from knowledge.test.query.test_query_delivery import browser


_NOTES = {
    "D1": "注意：D1 在 1080p@75Hz 下不支持 HDMI 与 VGA 同时输出。",
    "D2": "以下示例。D2 在 1080p@75Hz 下不支持 HDMI 与 VGA 同时输出。",
    "D3": "D3 在所有显示模式下 HDMI 和 VGA 不能同时工作。",
    "D5": "仅限海外版，\nD5 在 1080p@75Hz 下不支持 HDMI 与 VGA 同时输出。",
}
_FINGERPRINT = "9defda188d4e03d95d25133656bc835c647e642932e82587206164f56501c6ae"


@pytest.fixture
def books(isolated):
    """每个型号的两档原句同片，另外提供一片说明和三片无关材料。"""
    docs = {}
    for i, name in enumerate(("H1", "S1", "S2", *_NOTES)):
        direct = "\n".join(f"{name} 在 1080p {hz}Hz 下支持 {ATTR[name]}。" for hz in (75, 60))
        bodies = (direct, _NOTES.get(name, f"{name} 的使用环境。"), f"{name} 的配件说明。",
                  f"{name} 请保持设备干燥。", f"{name} 无需拆机。")
        docs[name] = {}
        for j, body in enumerate(bodies):
            chunk = _chunk(name, body)
            text = chunk["content"]
            docs[name][text] = dict(item_name=name, content=text, title=chunk["title"],
                                    chunk_id=9600000000000001 + 10 * i + j)
    return docs


def test_corpus(books):
    """SC-459 / TEST-459 · 分块、原片号和内容均须满足预先固定的清单。"""
    assert len(books) == 7 and all(len(group) == 5 for group in books.values())
    rows = [[doc["item_name"], str(doc["chunk_id"]), doc["title"], doc["content"]]
            for group in books.values() for doc in group.values()]
    assert len({row[1] for row in rows}) == 35
    assert all(int(row[1]) > 2**53 and row[3].startswith(row[2] + "\n\n") for row in rows)
    data = json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode()
    assert sha256(data).hexdigest() == _FINGERPRINT


@pytest.fixture
def host(books, controls, monkeypatch):
    def build(reverse):
        def catalog(name, channel):
            return list(reversed(books[name])) if reverse else list(books[name])

        lab = DecisionLab(catalog)
        lab.entry = lambda name, text: books[name][text].copy()
        lab.install(monkeypatch)
        layouts = tuple(("H1", dock, "S1", "S2") for dock in _NOTES)
        query = _build(catalog=B1Catalog(layouts=layouts), snapshot="context-lab-7102", read_mode_paragraphs=True)
        return create_session_workbench(query=query, show_origins=True), lab

    return build


# 与被测评分器分开列出期望，不从模型输出或实验语料反推结论。
_MODES = (("D1", 75, "unknown"), ("D1", 60, "yes"), ("D2", 75, "yes"), ("D2", 60, "yes"),
          ("D3", 75, "unknown"), ("D3", 60, "unknown"), ("D5", 75, "yes"), ("D5", 60, "yes"))
_IDS = {"H1": "9600000000000001", "S1": "9600000000000011", "S2": "9600000000000021",
        "D1": "9600000000000031", "D2": "9600000000000041", "D3": "9600000000000051",
        "D5": "9600000000000061"}


def _check_result(row, dock, hz, expected):
    assert row["outcome"] == expected
    title, *body = row["answer"].split("\n\n")
    mode = f"1080p {hz}Hz"
    claims = {"H1": "双路输出", "S1": "VGA 输入", "S2": "HDMI 输入"}
    if expected == "yes":
        assert title == "指定条件下可行。以下必要条件都有资料支持。"
        claims[dock] = "HDMI 与 VGA 同时输出"
    else:
        assert title == "资料不足，尚无法确认。"
        body.remove(f"{dock} 的HDMI 与 VGA 同时输出（{mode}）未找到适用依据。")
    assert sorted(body) == sorted(f"{name} 在 {mode} 下支持 {attr}。〔{name} · 原片 {_IDS[name]}〕"
                                  for name, attr in claims.items())
    origins = sorted(row["citation_origins"], key=lambda ref: ref["item"])
    assert origins == [{"item": name, "chunk_id": _IDS[name], "hits": [{"channel": "embedding", "round": 1}]}
                       for name in sorted(claims)]


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("dock,hz,expected", _MODES)
def test_matching_session(host, reverse, stream, dock, hz, expected):
    """SC-460 / TEST-460 · 反转每个型号的五片顺序，逐条核对本轮与反向传输的再查。"""
    app, lab = host(reverse)
    with browser(app) as c:
        mode = f"1080p {hz}Hz"
        sid, row = submit_result(c, chain(dock, mode).question, stream)
        _check_result(row, dock, hz, expected)
        target = focus(c, sid).json()["target"]
        assert lab.calls["embedding"] == 4
        _, again = submit_result(c, "再查一下", not stream, sid)
        if expected == "yes":
            assert target == dict(kind="setup", host="H1", item=dock, left="S1", right="S2", mode=mode)
            _check_result(again, dock, hz, expected)
            assert lab.calls["embedding"] == 8 and focus(c, sid).json()["target"] == target
        else:
            assert target is None and again["outcome"] == "clarify"
            assert "citation_origins" not in again and "原片" not in again["answer"]
            assert lab.calls["embedding"] == 4 and focus(c, sid).json()["target"] is None


def test_page_sequence(host):
    """SC-461 / TEST-461 · 逐轮比对真实 SSE、设备快照与原页面脚本。"""
    steps = [
        (chain("D1", "1080p 60Hz").question, "D1", 60, "yes"),
        ("改为 75 Hz", "D1", 75, "unknown"),
        ("再查一下", None, None, "clarify"),
        (chain("D2").question, "D2", 75, "yes"),
        ("更正为 D5", "D5", 75, "yes"),
        ("再查一下", "D5", 75, "yes"),
        ("更正为 D3", "D3", 75, "unknown"),
        ("再查一下", None, None, "clarify"),
        (chain("D2", "1080p 60Hz").question, "D2", 60, "yes"),
        ("忘记设备", None, None, "forgotten"),
        ("再查一下", None, None, "clarify"),
    ]
    app, lab = host(False)
    questions = [text for text, *_ in steps]
    with browser(app) as c:
        data = page.series(c, questions)
    assert lab.calls["embedding"] == 28
    rendered = page.simulate(page.START + """
const views=[];
for(const [i,q] of data.questions.entries()){
  type(q);await send(i);views.push(dump());
}
return {views,posts};
""", questions=questions, **data)
    assert [json.loads(p["options"]["body"])["query"] for p in rendered["posts"]] == questions
    for step, row, get, view in zip(steps, data["final"], data["get"], rendered["views"], strict=True):
        _, dock, hz, code = step
        assert row["outcome"] == code
        target = get["body"]["target"]
        if code == "yes":
            mode = f"1080p {hz}Hz"
            assert target["item"] == dock and target["mode"] == mode
            assert view["focus"] == f"H1 · {dock} · S1 + S2 · {mode} · 可续问"
        else:
            assert target is None and "未记录设备" in view["focus"]
        if dock:
            _check_result(row, dock, hz, code)
            for sentence in row["answer"].split("\n\n"):
                assert sentence.split("〔")[0] in view["result"]
            for ref in row["citation_origins"]:
                assert view["result"].count(ref["chunk_id"]) == 1
            assert view["result"].count("原片") == len(row["citation_origins"])
        else:
            assert "citation_origins" not in row and "原片" not in view["result"]
            assert row["answer"] in view["result"]
