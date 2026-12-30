"""TEST-561 / SC-561 · 有界协议，不允许响应串单或让异常值进入检索。"""
from copy import deepcopy
import json

import pytest

from knowledge.tools import bge_protocol as p


def vector():
    return {"dense":[[.125] * 1024],"sparse":[{7:.8, 13:.6}]}


@pytest.mark.parametrize("action,data",[("embed",["汉字\n问题", "😀"]),("rank",[["问","答"]]),("embed",["证"]*64)])
def test_input_round_trip(action,data):
    raw = p.request(1, action, data)
    assert raw.endswith(b"\n") and raw.count(b"\n")==1
    assert p.unpack(raw) == (1,action,data)


@pytest.mark.parametrize("number,op,value",[
    (True,"embed",["a"]), (0,"embed",["a"]), (-1,"rank",[["a","b"]]),
    (1.0,"embed",["a"]), (2**53,"embed",["a"]), (1,"other",["a"]), (1,"ready",True),
    (1,"embed","a"), (1,"embed",[False]), (1,"embed",[""]), (1,"embed",[" \n"]),
    (1,"embed",["a"]*65), (1,"embed",[]), (1,"embed",["a"*65537]),
    (1,"embed",["\ud800"]), (1,"embed",["abc\x00secret"]), (1,"rank",[["a"]]),
    (1,"rank",["ab"]), (1,"rank",[["a",None]]), (1,"rank",[["a","b","c"]]),
    (1,"rank",[["a","  "]]), (1,"rank",[["a","b"]]*65)
])
def test_invalid_request_rejected_both_ways(number,op,value):
    """TEST-561 / SC-561 · 输入的两端都不得接收无效负载。"""
    with pytest.raises(ValueError):
        p.request(number,op,value)
    with pytest.raises(ValueError):
        p.unpack((json.dumps([number,op,value])+"\n").encode())


def test_reply_types():
    v = vector()
    assert p.response(p.packet(1,"embed",v),1,"embed",1) == v
    assert p.response(p.packet(2,"rank",[1.2,-2]),2,"rank",2) == [1.2,-2.]
    assert p.response(p.packet(0,"ready",True),0,"ready",0) is True


@pytest.mark.parametrize("value",[
    None, True, [True], [None], ["1"], [], [float("nan")], [float("inf")], [1e60], [1,1],
])
def test_invalid_scores(value):
    with pytest.raises(ValueError):
        p.response((json.dumps([1,"rank",value])+"\n").encode(),1,"rank",1)


@pytest.mark.parametrize("part,value",[
    ("extra",True),("dense",[]),("dense",[[.1]*1023]),("dense",[[.1]*1025]),("dense",[[True]*1024]),
    ("dense",[[1.]*1023+[float("inf")]]),("dense",[[1.]*1023+["1"]]),("sparse",[]),
    ("sparse",[{}]),("sparse",[{"01":1}]),("sparse",[{"1.0":1}]),("sparse",[{"-2":.5}]),
    ("sparse",[{"4000000000":.5}]),("sparse",[{"1":-1}]),("sparse",[{"1":True}]),
    ("sparse",[{"1":float("nan")}]),("sparse",[{"1":.1},{"1":.1}]),
])
def test_reject_vector_corruption(part,value):
    v = deepcopy(vector())
    v[part] = value
    with pytest.raises(ValueError):
        p.response((json.dumps([9,"embed",v])+"\n").encode(),9,"embed",1)


@pytest.mark.parametrize("frame",[
    b'[2,"rank",[0]]\n',b'[1,"embed",[0]]\n',b'[true,"rank",[0]]\n',b'[1,"rank",[1],true]\n',
    b'[1,"rank",[0]]',b'[1,"rank",[0]]\n\n',b'{"n":1,"n":2}\n',b'[]\n',b'\xff\n',b'['*1500+b']'*1500+b'\n'
])
def test_bad_reply_is_sanitized(frame):
    with pytest.raises(ValueError) as error:
        p.response(frame,1,"rank",1)
    assert str(error.value) == "invalid_frame"


def test_duplicate_numeric_key_and_wire_limit(monkeypatch):
    raw = p.packet(1,"embed",vector()).replace(b'"13"',b'"7"')
    with pytest.raises(ValueError):
        p.response(raw,1,"embed",1)
    monkeypatch.setattr(p,"MAX_FRAME",32)
    with pytest.raises(ValueError):
        p.request(1,"embed",["界"*20])
    with pytest.raises(ValueError):
        p.unpack(b" "*33+b'[1,"embed",["x"]]\n')
