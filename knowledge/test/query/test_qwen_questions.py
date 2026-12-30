"""TEST-342 / SC-342 有界同源识别。TEST-344 / SC-344 确认后的真实图和替身客户端。"""
import pytest

from knowledge.test.query.bge_cases import cases
from knowledge.test.query.test_qwen_delivery import lab
from knowledge.test.query.test_qwen_host import ORIGIN, QUESTION, workbench


PATH = "/query/resolve"
VARIANTS = {
    **{dock: (
        f"请问，h1 经 {dock.lower()} 同时接 s1 与 s2，1080P@75赫兹能用吗？",
        f"H1通过{dock}同时连接S2（HDMI）和S1（VGA），1080p 75Hz可以吗？",
    ) for dock in ("D1", "D2", "D3", "D5")},
    "compare": ("请问 a1 与 b2 的端口有什么不同？", "A1、B2 分别有哪些接口？"),
}
REJECT = (
    "", "　 ", "你好", "A1 有哪些接口？", "A1 和 B2 有几个端口？", "A1与B2的接口有几个",
    "B2 和 A1 的接口", "A1 和 A1 的接口", "对比 A1 和 C1 的接口", "A1 与 B2 的接口和供电",
    QUESTION + "不要查资料", QUESTION + "\n", QUESTION + "\u200b", QUESTION + "\u202e",
    QUESTION.replace("75Hz", "60Hz"), QUESTION.replace("75Hz", "75Hz 或 60Hz"),
    QUESTION.replace("75Hz", ""), QUESTION.replace("1080p", "4K"), QUESTION.replace("1080p", ""),
    QUESTION.replace("同时", ""), QUESTION.replace("D2", "扩展坞"), QUESTION.replace("D2", "D4"),
    QUESTION.replace("D2", "Ｄ２"), QUESTION.replace("D2", "D 2"), QUESTION.replace("75", "7 5"),
    QUESTION.replace("S1 和 S2", "S2 和 S1"), QUESTION.replace("S1 和 S2", "S1(HDMI) 和 S2(VGA)"),
    QUESTION.replace("S1", "S1(VGA)"), QUESTION.replace("S1 和 S2", "S1(VGA) 和 S2(VGA)"),
    QUESTION.replace("D2", "D2 2026 版"), "PRIVATE" + QUESTION, QUESTION.ljust(201),
)


def resolve(client, text, **headers):
    return client.post(PATH, content=text, headers={"Content-Type": "text/plain;charset=UTF-8", **headers})


def _idle(workbench):
    assert not workbench.client.cookies
    assert not workbench.planner.requests and not workbench.index.actual
    workbench.model.compute_score.assert_not_called()


def test_recognize_device_questions(workbench):
    for key, intent in cases().items():
        for text in (*VARIANTS[key], intent.question, intent.question.ljust(200, "　")):
            response = resolve(workbench.client, text)
            assert response.status_code == 200, (key, text)
            assert response.json() == {"case": key}
            assert "no-store" in response.headers["cache-control"]
    _idle(workbench)


def test_reject_non_equivalence(workbench):
    for text in REJECT:
        response = resolve(workbench.client, text)
        assert response.status_code == 422, repr(text)
        assert response.json() == {"detail": "unsupported_question"}
        assert "no-store" in response.headers["cache-control"]
    _idle(workbench)


def test_request_boundary(workbench):
    client = workbench.client
    for payload, code in ((b"\xff", 422), (b"", 422), (b"X" * 801, 413),
                          (iter((b"x" * 400, b"y" * 401)), 413)):
        response = resolve(client, payload)
        assert response.status_code == code and "no-store" in response.headers["cache-control"]
    for mime in ("application/json", "text/html", "text/plain;charset=latin1"):
        assert resolve(client, QUESTION, **{"Content-Type": mime}).status_code == 415
    assert resolve(client, QUESTION, **{"Content-Encoding": "gzip"}).status_code == 415
    assert client.get(PATH).status_code == 405
    assert resolve(client, QUESTION, Origin=ORIGIN + "0").status_code == 403
    assert resolve(client, QUESTION, Host="other.invalid").status_code == 400
    client.headers.pop("origin")
    assert resolve(client, QUESTION).status_code == 403
    _idle(workbench)


@pytest.mark.parametrize("stream", [False, True])
def test_confirmed_plans_and_direct_rejection(workbench, stream):
    """TEST-344 / SC-344 每份预检输入绕过确认直交时先被拒，随后只提交冻结原问。"""
    from knowledge.test.query.bge_terminal import submit
    from knowledge.test.query.qwen_planner import _frozen, scoped_prompt
    from knowledge.test.query.test_bge_live_preview import _send
    from knowledge.test.query.test_qwen_host import _failed

    answers = []
    with scoped_prompt():
        for name, variants in VARIANTS.items():
            text = variants[int(stream)]
            before = len(workbench.index.actual)
            _failed(_send(workbench.client, text, stream))
            key = resolve(workbench.client, text).json()["case"]
            assert key == name and len(workbench.planner.requests) == len(answers)
            assert len(workbench.index.actual) == workbench.model.compute_score.call_count == before
            answers.append(submit(workbench.client, key, stream))
            assert _frozen(workbench.planner.requests[-1])[:2] == (name, True)
    assert sum(len(row["citation_origins"]) for row in answers) == 18
    assert len(workbench.index.actual) == workbench.model.compute_score.call_count == 19
    assert len(workbench.planner.requests) == 5


def test_duplicate_identity_headers(workbench):
    for name, value in (("Origin", ORIGIN), ("Host", "127.0.0.1:18771"), ("Content-Type", "text/plain")):
        headers = [("Content-Type", "text/plain")] if name != "Content-Type" else []
        response = workbench.client.post(PATH, content=QUESTION, headers=headers + [(name, value)] * 2)
        assert response.status_code == (415 if name == "Content-Type" else 403)
    _idle(workbench)
