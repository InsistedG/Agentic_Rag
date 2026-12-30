"""TEST-562 / SC-562 · 模型进程只允许本地路径与固定命令。"""
from io import BytesIO
import json

import pytest

from knowledge.tools import bge_worker as worker, bge_protocol as p
from knowledge.test.query.test_bge_protocol import vector


def sample(tmp_path):
    return dict(BGE_M3_PATH=str(tmp_path),BGE_RERANKER_LARGE=str(tmp_path),BGE_DEVICE="cuda:0",
                BGE_RERANKER_DEVICE="cpu",BGE_FP16="True",BGE_RERANKER_FP16="0")


def test_worker_has_no_service_secrets_or_network_settings(monkeypatch,tmp_path):
    """TEST-562 / SC-562 · 只允许必要的本地模型及系统配置。"""
    names = ("DEEPSEEK_API_KEY","NEO4J_PASSWORD","MILVUS_URL","MONGO_URL","MINIO_SECRET_KEY",
             "SECRET","HTTPS_PROXY","HTTP_PROXY","ALL_PROXY","HF_TOKEN","PYTHONPATH","PYTHONSTARTUP",
             "LANGSMITH_API_KEY","OPENAI_API_KEY","BGE_UNKNOWN")
    for key in names:
        monkeypatch.setenv(key,"sensitive-marker")
    source = {**sample(tmp_path),"HF_HUB_OFFLINE":"0","MONGO_URL":"payload-marker"}
    settings = worker.environment(source)
    assert not set(names).intersection(k.upper() for k in settings)
    assert "marker" not in json.dumps(settings)
    assert all(settings[key]=="1" for key in ("HF_HUB_OFFLINE","TRANSFORMERS_OFFLINE","PYTHON_DOTENV_DISABLED",
                                             "DO_NOT_TRACK","HF_HUB_DISABLE_TELEMETRY"))
    assert settings["BGE_DEVICE"]=="cuda:0" and settings["BGE_RERANKER_DEVICE"]=="cpu"
    assert settings["BGE_M3_PATH"]==str(tmp_path)
    assert source["HF_HUB_OFFLINE"]=="0"


@pytest.mark.parametrize("key,value",[
    ("BGE_M3_PATH",None),("BGE_RERANKER_LARGE","model-name"),("BGE_M3_PATH","file"),
    ("BGE_RERANKER_LARGE","https://example.invalid/model"),("BGE_DEVICE","0;external"),
    ("BGE_DEVICE","cuda:-1"),("BGE_FP16","yes"),("BGE_RERANKER_DEVICE","\0"),("BGE_RERANKER_FP16","3")
])
def test_model_paths_and_options(tmp_path,key,value):
    settings = sample(tmp_path)
    if value=="file":
        f=tmp_path/"file"
        f.write_text("example",encoding="utf8")
        value=str(f)
    if value is None:
        del settings[key]
    else:
        settings[key]=value
    with pytest.raises(ValueError):
        worker.environment(settings)


def test_worker_warms_both_models_first():
    log=[]
    def embed(texts):
        log.append("embed")
        return vector()
    def rank(pairs):
        log.append("rank")
        return [1.] * len(pairs) if len(pairs)>1 else 1.
    sink=BytesIO()
    frames=p.request(1,"rank",[["one","two"]])+p.request(3,"embed",["x"])
    worker.serve(BytesIO(frames),sink,embed,rank)
    assert log==["embed","rank","rank","embed"]
    ready,score,emb=sink.getvalue().splitlines(keepends=True)
    assert p.response(ready,0,"ready",0)
    assert p.response(score,1,"rank",1)==[1.]
    assert p.response(emb,3,"embed",1)==vector()


@pytest.mark.parametrize("bad",["embed","rank","bad_vector","bad_rank"])
def test_no_ready_on_bad_warmup(bad):
    def embed(_):
        if bad=="embed":raise RuntimeError("opaque worker error")
        return {} if bad=="bad_vector" else vector()
    def rank(_):
        if bad=="rank":raise RuntimeError("opaque worker error")
        return [True] if bad=="bad_rank" else [1.,0.]
    sink=BytesIO()
    with pytest.raises((RuntimeError,ValueError)):
        worker.serve(BytesIO(),sink,embed,rank)
    assert not sink.getvalue()


@pytest.mark.parametrize("seq",[1,2])
def test_no_replay_or_reordered_execution(seq):
    log=[]
    frame=p.request(2,"embed",["x"])
    sink=BytesIO()
    with pytest.raises(ValueError):
        worker.serve(BytesIO(frame+p.request(seq,"embed",["late"])),sink,
                     lambda values: log.append(values) or vector(),lambda pairs:[1.,0.])
    assert log[-1]==["x"] and len(log)==2 and len(sink.getvalue().splitlines())==2


def test_model_exception_no_payload_or_second_dispatch():
    calls=[]
    def embed(values):
        calls.append(values)
        if len(calls)==2:raise RuntimeError("internal unsafe information")
        return vector()
    sink=BytesIO()
    with pytest.raises(RuntimeError):
        worker.serve(BytesIO(p.request(1,"embed",["private-text"])+p.request(2,"embed",["later"])),
                     sink,embed,lambda pairs:[1.,0.])
    assert sink.getvalue()==p.packet(0,"ready",True) and calls[-1]==["private-text"]
