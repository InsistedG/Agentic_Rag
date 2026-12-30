"""TEST-274 / SC-274 真实模型仅由显式运行的子进程加载。"""
from copy import deepcopy
import json
import subprocess
from types import SimpleNamespace

import pytest


def _dense():
    return [1.0] + [0.0] * 1023


@pytest.mark.parametrize("fault", [
    "", "short", "missing", "swap", "name", "zero", "infinity", "nan", "bool", "empty", "negative",
    "unnormalized", "bad_index", "wrong_count", "queries", "extra", "query_zero",
])
def test_bge_probe_vectors(fault):
    from knowledge.test.query.bge_probe import collect, restore

    docs = [dict(item_name="A1", content=s, chunk_id=str(i), title="说明") for i, s in enumerate(("甲", "乙"))]
    rows = [dict(row, dense_vector=_dense(), sparse_vector={1: 1.0}) for row in docs]
    query = dict(dense=[_dense()], sparse=[{9: 1.0}])
    row = rows[0]
    if fault == "short":
        row["dense_vector"].pop()
    if fault == "missing":
        del row["sparse_vector"]
    if fault == "swap":
        rows.reverse()
    if fault == "name":
        row["item_name"] = "B2"
    if fault == "zero":
        row["dense_vector"][0] = 0
    if fault == "infinity":
        row["dense_vector"][0] = float("inf")
    if fault == "nan":
        row["sparse_vector"][1] = float("nan")
    if fault == "bool":
        row["dense_vector"][0] = True
    if fault == "empty":
        row["sparse_vector"] = {}
    if fault == "negative":
        row["sparse_vector"][1] = -1.
    if fault == "unnormalized":
        row["sparse_vector"][1] = 2.
    if fault == "bad_index":
        row["sparse_vector"] = {-1: 1.0}
    if fault == "wrong_count":
        rows.pop()
    if fault == "queries":
        query["dense"] = []
    if fault == "extra":
        query["sparse"].append({1: 1.0})
    if fault == "query_zero":
        query["dense"][0][0] = 0

    def encode(texts):
        assert texts == ["A1 接口"]
        return query

    node = SimpleNamespace(process=lambda state: dict(chunks=rows))
    if fault:
        with pytest.raises(ValueError):
            collect(docs, ["A1 接口"], node, encode)
        return
    data = collect(docs, ["A1 接口"], node, encode)
    documents, queries = restore(json.loads(json.dumps(data)), docs, ["A1 接口"])
    assert documents == rows and queries["A1 接口"] == dict(dense=_dense(), sparse={9: 1.})
    for key in ("content", "chunk_id", "title", "item_name"):
        different = deepcopy(docs)
        different[0][key] = "其他"
        with pytest.raises(ValueError):
            restore(data, different, ["A1 接口"])
    with pytest.raises(ValueError):
        restore(data, docs, ["B2 接口"])


@pytest.mark.parametrize("missing", ["config.json", "tokenizer.json", "pytorch_model.bin", "sparse_linear.pt",
                                      "colbert_linear.pt", "model.safetensors", None])
def test_bge_probe_files(tmp_path, missing):
    from knowledge.test.query.bge_probe import check_models

    for sub, names in [("bge-m3", ["pytorch_model.bin", "sparse_linear.pt", "colbert_linear.pt"]),
                       ("bge-reranker-large", ["model.safetensors"])]:
        folder = tmp_path / sub
        folder.mkdir()
        for name in names + ["config.json", "tokenizer.json", "tokenizer_config.json", "sentencepiece.bpe.model"]:
            if name != missing:
                (folder / name).write_bytes(b"local")
    if missing:
        with pytest.raises(ValueError):
            check_models(tmp_path)
    else:
        check_models(tmp_path)
        with pytest.raises(ValueError):
            check_models(tmp_path.relative_to(tmp_path.parent))


@pytest.mark.parametrize("fault", ["timeout", "exit", "malformed", ""])
def test_bge_probe_process(monkeypatch, tmp_path, fault):
    from knowledge.test.query.bge_probe import worker

    monkeypatch.setenv("PRIVATE_SYNTHETIC", "hidden")

    def capture(args, **kw):
        env = kw["env"]
        assert "PRIVATE_SYNTHETIC" not in env and "PYTHONPATH" not in env
        assert env["BGE_DEVICE"] == env["BGE_RERANKER_DEVICE"] == "cpu"
        assert env["PYTHON_DOTENV_DISABLED"] == env["HF_HUB_OFFLINE"] == "1"
        assert kw["timeout"] > 0 and "-I" in args and "-B" in args
        if fault == "timeout":
            raise subprocess.TimeoutExpired(args, 1)
        return SimpleNamespace(returncode=int(fault == "exit"), stderr="hidden",
                               stdout="bad" if fault == "malformed" else '{"ok": true}')

    monkeypatch.setattr(subprocess, "run", capture)
    if fault:
        with pytest.raises(RuntimeError) as caught:
            worker("encode", tmp_path, tmp_path)
        assert "hidden" not in str(caught.value)
    else:
        assert worker("encode", tmp_path, tmp_path) == {"ok": True}


def test_bge_probe_real_normalizer():
    """TEST-274 / SC-274 导入和查询侧归一化工具保留了 NumPy 双精度权重。"""
    from knowledge.test.query.bge_probe import collect, restore
    from knowledge.tools.normalize_sparse_vector import normalize_sparse_vector

    docs = [dict(item_name="D1", title="手册", content="样例", chunk_id="9007199254740999")]
    sparse = normalize_sparse_vector({4: .3, 9: .4})
    encoded = dict(docs[0], dense_vector=_dense(), sparse_vector=sparse)
    node = SimpleNamespace(process=lambda state: dict(chunks=[encoded]))
    data = collect(docs, ["D1"], node, lambda q: dict(dense=[_dense()], sparse=[sparse]))
    documents, queries = restore(json.loads(json.dumps(data, allow_nan=False)), docs, ["D1"])
    assert documents == [encoded]
    assert queries["D1"]["sparse"] == pytest.approx({4: .6, 9: .8})


@pytest.mark.parametrize("event,args", [
    ("socket.connect", ()), ("socket.sendto", ()), ("socket.getaddrinfo", ()),
    ("open", (".env",)), ("open", (b".ENV",)), ("os.system", ()), ("subprocess.Popen", ()),
])
def test_bge_probe_offline(event, args):
    """TEST-274 / SC-274 进程不能派生联网下载工具或读取环境文件。"""
    from knowledge.test.query.bge_probe import _offline

    with pytest.raises(PermissionError if event == "subprocess.Popen" else RuntimeError):
        _offline(event, args)


@pytest.mark.parametrize("declared,actual,dtype", [
    (["cpu"], "cpu", "torch.float32"), (["cuda:0"], "cpu", "torch.float32"),
    (["cpu"], "cuda", "torch.float32"), (["cpu"], "cpu", "torch.float16"),
])
def test_bge_probe_device(declared, actual, dtype):
    """TEST-274 / SC-274 除了请求设备，还要核对实际权重设备和精度。"""
    from knowledge.test.query.bge_probe import check_runtime

    param = SimpleNamespace(device=SimpleNamespace(type=actual), dtype=dtype)
    handle = SimpleNamespace(target_devices=declared, model=SimpleNamespace(parameters=lambda: iter([param])))
    if declared == ["cpu"] and actual == "cpu" and dtype == "torch.float32":
        check_runtime(handle)
    else:
        with pytest.raises(RuntimeError):
            check_runtime(handle)


def test_bge_probe_filtered_error(monkeypatch, tmp_path):
    from knowledge.test.query.bge_probe import worker

    monkeypatch.setattr(subprocess, "run", lambda *a, **k: SimpleNamespace(
        returncode=1, stderr="PROBE_ERROR ValueError hidden detail", stdout=""))
    with pytest.raises(RuntimeError) as error:
        worker("rank", tmp_path, tmp_path)
    assert "hidden" not in str(error.value)


def test_bge_probe_cpu_detection():
    """TEST-274 / SC-274 NumPy 的 CPU 探测仅在系统调用失败时回退。"""
    from knowledge.test.query.bge_probe import _offline

    with pytest.raises(PermissionError):
        _offline("subprocess.Popen", (None, "lscpu", None, None))
