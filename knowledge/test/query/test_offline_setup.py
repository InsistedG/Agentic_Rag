"""只校验仓库的直接依赖契约，其他测试负责运行实际入口。"""
from pathlib import Path
import re

import pytest


_BASE = Path(__file__).with_name("requirements.txt")


def _pins(path):
    assert path.is_file(), f"缺少独立清单 {path.name}"
    pins = {}
    for i, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        # 只接受精确版本。拒绝索引指令、安装路径、嵌套清单、可选 extras 和条件分支。
        pin = re.fullmatch(r"([a-z0-9]+(?:[._-][a-z0-9]+)*)==([0-9]+(?:\.[0-9]+)+(?:b[0-9]+)?)",
                           line, re.ASCII | re.I)
        assert pin, f"{path.name} 第 {i} 行需写明包名和固定版本"
        name = re.sub(r"[_.]", "-", pin[1].lower())
        assert name not in pins, f"重复声明 {name}"
        pins[name] = pin[2]
    return pins


def test_offline_setup_direct():
    """TEST-162 / SC-162 查询、预览、主应用及独立评分所需的直接依赖齐备，排除模型和整机清单。"""
    host = {"pytest", "psutil", "fastapi", "starlette", "httpx", "uvicorn", "python-dotenv"}
    # 主应用挂载上传路由会初始化模板、检查表单支持并加载导入图。
    upload = {"jinja2", "python-multipart", "beautifulsoup4", "langchain-text-splitters",
              "cos-python-sdk-v5"}
    query = {"pydantic", "langchain-core", "langchain-openai", "langgraph", "langgraph-checkpoint",
             "langsmith", "openai", "numpy", "neo4j", "pymilvus", "pymongo"}
    evaluation = {"ragas", "appdirs", "langchain-community", "pandas", "pyarrow"}
    assert set(_pins(_BASE)) == host | upload | query | evaluation


def test_offline_setup_interfaces():
    """TEST-162 / SC-162 评分子进程与检索 SDK 内部类型使用已验证的接口版本。"""
    pins = _pins(_BASE)
    # TEST-203 / SC-203 pip check 无法发现 PyArrow 27 与 NumPy 1.26 的导入失败。
    assert (pins["numpy"], pins["pyarrow"]) == ("1.26.4", "23.0.1")
    assert pins["ragas"] == "0.4.3"
    assert pins["pymilvus"] == "2.6.12"


def test_offline_setup_plugins():
    """TEST-162 / SC-162 恢复插件复用相同的图与序列化版本，SQLite 和观测插件须单独装配。"""
    base = _pins(_BASE)
    recovery = _pins(_BASE.parents[1] / "recovery" / "requirements.txt")
    observation = _pins(_BASE.parents[1] / "observability" / "requirements.txt")
    shared = base.keys() & recovery.keys()
    assert shared == {"langgraph", "langgraph-checkpoint"}
    for name in shared:
        assert base[name] == recovery[name]
    assert base.keys().isdisjoint(observation)


@pytest.mark.parametrize("suite", ["query", "observability", "recovery"])
def test_offline_setup_legacy_encoding(suite):
    """TEST-203 / SC-203 pip 24.3 先查前两行的编码声明，未声明时走 Windows 本地编码。"""
    raw = (_BASE.parents[1] / suite / "requirements.txt").read_bytes()
    cookie = re.search(rb"(?m)^#.*?coding[:=]\s*([-\w.]+)", b"\n".join(raw.splitlines()[:2]))
    encoding = cookie[1].decode("ascii") if cookie else "cp936"
    assert raw.decode(encoding) == raw.decode("utf-8")
