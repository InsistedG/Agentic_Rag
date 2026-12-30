"""SC-378 / TEST-378 纯文本预检和显式提交的边界。"""
from fastapi.testclient import TestClient
import pytest

from knowledge.test.query.bge_markdown import questions
from knowledge.test.query.bge_markdown_delivery import submit
from knowledge.test.query.test_bge_live_preview import _send
from knowledge.test.query.test_bge_mode_runtime import _assert_failure
from knowledge.test.query.test_display_options import CONDITIONS, sentence
from knowledge.test.query.test_markdown_preview import lab, manifest, live, ORIGIN


PATH = "/query/conditions"
PLAIN = {"Content-Type": "text/plain;charset=UTF-8"}


@pytest.fixture
def client(monkeypatch, lab):
    app = live.create_manual_reader(monkeypatch, ORIGIN, lab.index, lab.model)
    with TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}) as http:
        yield http


def test_partial_conditions(client, lab):
    for dock, res, rate in CONDITIONS:
        text = sentence(dock, res, rate, True).ljust(200, "　")
        response = client.post(PATH, content=text, headers=PLAIN)
        assert response.status_code == 200, (dock, res, rate)
        assert response.json() == {"dock": dock, "resolution": res, "rate": rate}
        assert "no-store" in response.headers["cache-control"]
    assert not client.cookies and not lab.store.calls and not lab.model.compute_score.called


def test_bad_conditions(client, lab):
    text = sentence("D2", "1080", "60")
    for value, code in [(text.ljust(201), 422), (b"\xff", 422), (text+"PRIVATE", 422), ("", 422),
                        (text+"\n", 422), (text.replace("60", "72"), 422), (text.replace("D2", "D4"), 422),
                        (iter((b"x"*400, b"y"*401)), 413), ("对比 A1 和 B2 的接口", 422)]:
        response = client.post(PATH, content=value, headers=PLAIN)
        assert response.status_code == code and "PRIVATE" not in response.text
    for extra, code in [({"Origin": live.QWEN_ORIGIN}, 403), ({"Content-Type": "application/json"}, 415),
                        ({"Content-Encoding": "gzip"}, 415), ({"Host": "other.invalid"}, 400)]:
        assert client.post(PATH, content=text, headers={**PLAIN, **extra}).status_code == code
    for name, value in (("Origin", ORIGIN), ("Host", "127.0.0.1:18773"), ("Content-Type", "text/plain")):
        headers = [] if name == "Content-Type" else list(PLAIN.items())
        assert client.post(PATH, content=text, headers=headers+[(name, value)]*2).status_code == (
            415 if name == "Content-Type" else 403)
    assert client.get(PATH).status_code == 405
    client.headers.pop("origin")
    assert client.post(PATH, content=text, headers=PLAIN).status_code == 403
    assert not client.cookies and not lab.store.calls and not lab.model.compute_score.called


@pytest.mark.parametrize("stream", [True, False])
def test_only_confirmed_catalog_text_reaches_graph(client, lab, stream):
    for key in questions():
        dock, rate = key.split("-")[0], "60" if "-" in key else "75"
        text = sentence(dock, "1080", rate, True)
        before = len(lab.store.calls)
        _assert_failure(_send(client, text, stream))
        info = client.post(PATH, content=text, headers=PLAIN).json()
        assert len(lab.store.calls) == lab.model.compute_score.call_count == before
        assert info == {"dock": dock, "resolution": "1080", "rate": rate}
        submit(client, key, stream)
    assert len(lab.store.calls) == lab.model.compute_score.call_count == 33
