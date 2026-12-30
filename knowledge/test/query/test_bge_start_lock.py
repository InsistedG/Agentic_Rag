"""TEST-319 / SC-319 本机 BGE 宿主从预热前到服务退出互斥，不加载模型或监听端口。"""
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import Mock

from fastapi.testclient import TestClient
import pytest

from knowledge.test.query import bge_live_preview as live, preview_launcher as launcher


@pytest.fixture
def local(isolated, tmp_path, monkeypatch):
    # CLI 会清空进程环境并调整模块目录，测试替换宿主持有的引用，不更改测试进程。
    root = tmp_path / "开发树"
    preview = root / "knowledge/temp_data/preview"
    monkeypatch.setattr(launcher, "LOCAL", preview)
    monkeypatch.setattr(live, "os", SimpleNamespace(environ={}))
    monkeypatch.setattr(live, "sys", SimpleNamespace(flags=SimpleNamespace(isolated=True),
                                                   path=[], stderr=sys.stderr))
    monkeypatch.setattr(live, "run", Mock(side_effect=AssertionError("禁止意外加载")))
    return preview / "bge-service.lock"


def test_busy_skips_all_model_work(local, monkeypatch, capsys):
    temp = Mock(side_effect=AssertionError("不得建立临时模型目录"))
    monkeypatch.setattr(live, "TemporaryDirectory", temp)
    with launcher.single_start(local) as acquired:
        assert acquired
        assert live.main(["SYNTH_PRIVATE"]) == 1
    temp.assert_not_called()
    live.run.assert_not_called()
    output = capsys.readouterr()
    assert "SYNTH_PRIVATE" not in output.out + output.err


@pytest.mark.parametrize("fault", ["", "environment", "model", "interrupt"])
def test_host_lock_releases_after_exit(local, monkeypatch, capsys, fault):
    steps = []
    original = live.offline_environment

    def observe(stage):
        with launcher.single_start(local) as acquired:
            steps.append((stage, acquired))
        if fault == stage:
            raise RuntimeError("SYNTH_PRIVATE")
        if stage == "model" and fault == "interrupt":
            raise KeyboardInterrupt

    def environment(*args):
        observe("environment")
        return original(*args)

    def run(root, temp, lifetime):
        assert root == local.parent and Path(temp).is_dir() and lifetime == 70
        observe("model")

    monkeypatch.setattr(live, "offline_environment", environment)
    monkeypatch.setattr(live, "run", run)
    args = [str(local.parent), "--lifetime", "70"]
    with launcher.single_start(local.with_name("start.lock")) as independent:
        assert independent
        if fault == "interrupt":
            with pytest.raises(KeyboardInterrupt):
                live.main(args)
        else:
            assert live.main(args) == int(bool(fault))
    assert steps == ([("environment", False)] if fault == "environment"
                     else [("environment", False), ("model", False)])
    output = capsys.readouterr()
    assert "SYNTH_PRIVATE" not in output.out + output.err
    with launcher.single_start(local) as released:
        assert released
    fault = ""
    assert live.main(args) == 0
    assert steps[-2:] == [("environment", False), ("model", False)]


def test_host_lock_cross_process(local, monkeypatch):
    """第二个隔离解释器只竞争一次临时文件锁，先验证加载中被阻止，再验证退出后可重入。"""
    code = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from knowledge.test.query.preview_launcher import single_start
with single_start(Path(sys.argv[2])) as acquired:
    print(int(acquired))
"""

    def compete():
        result = subprocess.run(
            [sys.executable, "-I", "-B", "-X", "utf8", "-c", code,
             str(Path(__file__).resolve().parents[3]), str(local)],
            cwd=local.parents[3], timeout=15, check=True, capture_output=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return result.stdout.strip()

    local.parent.mkdir(parents=True, exist_ok=True)
    local.write_bytes(b"existing")
    seen = []
    monkeypatch.setattr(live, "run", lambda *_: seen.append(compete()))
    assert live.main([str(local.parent)]) == 0
    assert seen == [b"0"] and compete() == b"1"
    assert local.read_bytes() == b"existing"


def test_failed_lock_never_starts(local, monkeypatch, capsys):
    unavailable = Mock(side_effect=PermissionError("SYNTH_PRIVATE"))
    monkeypatch.setattr(launcher, "single_start", unavailable)
    assert live.main([str(local.parent)]) == 1
    unavailable.assert_called_once_with(local)
    live.run.assert_not_called()
    output = capsys.readouterr()
    assert "SYNTH_PRIVATE" not in output.out + output.err


def test_shared_live_catalog_and_exact_page_bytes(isolated, monkeypatch):
    from knowledge.test.query import workbench_catalog

    # 改动共享目录和模板，防止宿主的手写副本碰巧与当前页面相同。
    interfaces = ("A3", "B6")
    layouts = (("H1", "D3", "S1", "S2"),)
    raw = "手册对照\r\n预览\r\n".encode("utf-8")
    page = Mock(return_value=raw)
    monkeypatch.setattr(workbench_catalog, "LIVE_INTERFACES", interfaces, raising=False)
    monkeypatch.setattr(workbench_catalog, "LIVE_LAYOUTS", layouts, raising=False)
    monkeypatch.setattr(workbench_catalog, "expected_page", page)
    runner = Mock(wraps=live.LiveRunner)
    monkeypatch.setattr(live, "LiveRunner", runner)
    forbidden = Mock(side_effect=AssertionError("不得请求模型"))
    index = SimpleNamespace(embed=forbidden, invoke=forbidden)
    app = live.create_preview(monkeypatch, live.ORIGIN, index, SimpleNamespace(compute_score=forbidden))
    with TestClient(app, base_url=live.ORIGIN) as client:
        result = client.get("/front/chat.html")
    assert result.status_code == 200 and result.content == raw
    page.assert_called_once_with(Path(__file__).resolve().parents[3], live=True)
    catalog = runner.call_args.args[0].catalog
    assert catalog.interfaces == interfaces and catalog.layouts == layouts
    forbidden.assert_not_called()


def test_host_page_matches_launcher(isolated, monkeypatch):
    from knowledge.test.query.workbench_catalog import expected_page

    forbidden = Mock(side_effect=AssertionError("页面检查无需加载模型"))
    index = SimpleNamespace(embed=forbidden, invoke=forbidden)
    app = live.create_preview(monkeypatch, live.ORIGIN, index, SimpleNamespace(compute_score=forbidden))
    with TestClient(app, base_url=live.ORIGIN) as client:
        response = client.get("/front/chat.html")
    assert response.status_code == 200
    assert response.content == expected_page(launcher.ROOT, live=True)
    assert response.content != expected_page(launcher.ROOT)
    forbidden.assert_not_called()
