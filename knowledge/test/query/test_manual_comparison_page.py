"""TEST-306 / SC-306、TEST-308 / SC-308 对照展示与阅读入口。"""
import json
from pathlib import Path

from bs4 import BeautifulSoup
import pytest


@pytest.fixture
def page(isolated):
    from knowledge.test.query.manual_comparison_page import render
    return render, json.loads(Path(__file__).with_name("manual_comparison.json").read_text(encoding="utf8"))


@pytest.mark.parametrize("case", ["D1", "D2", "D3", "D5", "compare"])
def test_comparison_actual_delivery(page, case):
    render, reports = page
    soup = BeautifulSoup(render(reports, case), "html.parser")
    assert soup.html["lang"] == "zh-CN"
    assert soup.select_one("meta[name=viewport]")
    assert not soup.select("script, link, img, input, iframe, form, object")
    assert soup.h1 and case.replace("compare", "A1") in soup.h1.get_text()
    assert len(soup.select("article")) == 2
    for name in ("original", "tables"):
        data = reports[name]["delivery"]["sync"][case]
        region = soup.select_one(f"article#{name}")
        assert region["data-verdict"] == data["outcome"]
        assert region.select_one("pre").get_text() == data["answer"]
        assert region.select_one("details summary").get_text(strip=True)
        values = [dd.get_text(strip=True) for dd in region.select("dd")]
        assert values == list(map(str, [data["attempts"], data["rounds"], len(data["origins"])]))
        for origin in data["origins"]:
            assert region.get_text().count(origin["chunk_id"]) == 1
        assert ("没有新增依据" in region.get_text()) == (data["stop"] == "no_progress")
    body = soup.get_text()
    assert "BGE-M3" in body and "合成手册" in body and "实测回放" in body and "2026-12-27" in body
    assert "同步" in body and "SSE" in body and "实时" in body
    assert "注意：" not in body and "hypothesis" not in body


@pytest.mark.parametrize("case", ["D1", "D2", "D3", "D5", "compare"])
def test_comparison_navigation_and_scope(page, case):
    render, reports = page
    soup = BeautifulSoup(render(reports, case), "html.parser")
    links = soup.select("nav a")
    assert [a["href"] for a in links] == ["?case=" + key for key in ("D2", "D1", "D3", "D5", "compare")]
    assert [a["href"] for a in soup.select('a[aria-current="page"]')] == ["?case=" + case]
    assert soup.select_one("a[href='#main']") and soup.select_one("main#main")
    assert ":focus-visible" in soup.style.string and "@media" in soup.style.string
    assert not any(k.startswith("on") for node in soup.find_all() for k in node.attrs)
    why = soup.select_one("#reason").get_text()
    assert {"D1": "相反", "D2": "相反", "D3": "同时", "D5": "冲突", "compare": "清单"}[case] in why


def test_comparison_escapes_text_and_preserves_zero_origins(page):
    render, reports = page
    text = "</pre><img src=x onerror='fail()'>"
    reports["tables"]["delivery"]["sync"]["compare"]["answer"] = text
    soup = BeautifulSoup(render(reports, "compare"), "html.parser")
    assert not soup.select("img")
    assert soup.select_one("#tables pre").get_text() == text
    assert "原片 " not in soup.select_one("#tables").get_text()


@pytest.mark.parametrize("case", ["", None, "compare ", "D4", "d1", "<script>", 0])
def test_comparison_rejects_unlisted_input(page, case):
    render, reports = page
    with pytest.raises(ValueError):
        render(reports, case)


def test_full_comparison_host_with_frozen_data(isolated):
    from fastapi.testclient import TestClient
    from knowledge.test.query.manual_comparison_data import load_reports
    from knowledge.test.query.manual_comparison_preview import create_preview

    reports = load_reports()
    origin = "http://127.0.0.1:18769"
    path = "/front/compare.html"
    with TestClient(create_preview(None, origin), base_url=origin) as client:
        default = client.get(path)
        assert default.status_code == 200
        links = BeautifulSoup(default.content, "html.parser").select("nav a")
        assert len(links) == 5
        for link in links:
            suffix = link["href"]
            case = suffix.split("=")[-1]
            response = client.get(path + suffix, headers={"Sec-Fetch-Site": "same-origin"})
            assert response.status_code == 200
            assert (response.content == default.content) == (case == "D2")
            html = BeautifulSoup(response.content, "html.parser")
            for version in ("original", "tables"):
                actual = html.select_one(f"#{version} pre").get_text()
                assert actual == reports[version]["delivery"]["sse"][case]["answer"]
