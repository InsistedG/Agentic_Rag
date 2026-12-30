"""SC-574 / TEST-574 · 只用独立算术和明确条件生成变换。历史分数与变换结果分开。"""
from collections import Counter
from fractions import Fraction
from hashlib import sha256
from itertools import product
import json
import operator

import pytest

from knowledge.evaluation import precision_replay as replay


@pytest.mark.parametrize("sign,compare", [
    ("大于",operator.gt), ("至少",operator.ge), ("小于",operator.lt), ("不超过",operator.le),
])
def test_independent_integer_boundaries(sign,compare):
    """TEST-574 / SC-574 · 独立有理数判定临界前后和等号。"""
    # 这里使用独立有理数。只检查当前支持的四种界限及三种换算。
    for limit,units in ((Fraction(45,1000),"45毫秒"),(Fraction(90),"1.5分钟"),(Fraction(1800),"半小时")):
        for k in (-1,0,1):
            amount = limit * 1000 + k
            assert amount.denominator == 1
            value = (f"{amount}毫秒" if amount < 1_000_000 else
                     f"{int(amount)//1000}.{int(amount)%1000:03}秒")
            q = f"等待{value}符合规定吗？"
            text = f"等待时间{sign}{units}。"
            actual = replay.inspect_slots(q, (((text,"supports","fact"),),))
            assert actual == ("supports" if compare(amount/1000,limit) else "refutes",)


@pytest.mark.parametrize("value", [1799999,1800000,1800001])
def test_sensitive_run_of_digits_never_reaches_review(value):
    with pytest.raises(ValueError,match="matrix_review"):
        replay.inspect_slots(f"等待{value}毫秒合规吗？", ((("等待至少半小时。","supports","fact"),),))


def test_matrix_covers_independent_families():
    rows = list(replay.matrix_inputs())
    counts = Counter()
    ids = set()
    for category,q,slots,wanted in rows:
        assert (q,slots) not in ids and len(slots) == len(wanted)
        ids.add((q,slots))
        counts[category] += 1
        assert replay.inspect_slots(q,slots) == wanted, (q,slots,wanted)
    assert len(ids) >= 500 and all(n >= 4 for n in counts.values())
    assert set(counts) == {"duration","scope","motion","certainty","conflict","dual"}


@pytest.mark.parametrize("remove", ["motion","duration","scope","conflict"])
def test_removing_each_constraint_has_a_witness(remove):
    assert any(replay.inspect_slots(q,slots,rules=replay._RULES-{remove}) != expected
               for category,q,slots,expected in replay.matrix_inputs()
               if category == remove)


@pytest.mark.parametrize("left,right,reverse", product(("allow","outside","block"),("block","outside","allow"),(True,False)))
def test_same_action_never_publishes_one_side(left,right,reverse):
    pair = (("允许录音。","supports",left),("禁止录音。","supports",right))
    expected = "conflict" if (left,right) == ("allow","block") else "rejected"
    assert replay.inspect_slots("能否录音？",(pair[::-1] if reverse else pair,)) == (expected,)


@pytest.fixture(scope="module")
def full_bundle():
    return replay.build()


def test_complete_record(full_bundle):
    raw = full_bundle
    assert set(raw) == {"protocol.json","replay.json","matrix.jsonl","seal.json"}
    protocol,table = (json.loads(raw[name+".json"]) for name in ("protocol","replay"))
    rows = [json.loads(line) for line in raw["matrix.jsonl"].splitlines()]
    assert len(rows) == len(list(replay.matrix_inputs())) == protocol["count"] >= 500
    assert len({r["digest"] for r in rows}) == len(rows)
    assert [r["position"] for r in rows] == list(range(1,len(rows)+1))
    assert set(table["matrix"]) == set(protocol["arms"]) == {"base","full","no_motion","no_scope","no_conflict","no_duration"}
    assert table["matrix"]["full"]["correct"] == len(rows)
    for key, group in table["matrix"].items():
        assert group["correct"] == sum(r["results"][key] == r["expected"] for r in rows)
        assert sum(group["failures"].values()) + group["correct"] == len(rows)
    assert set(table["groups"]) == {"15","17"}
    for batch, data in table["groups"].items():
        assert data["full"] == replay.load(int(batch))
        assert set(data["ablation"]) == set(protocol["arms"])
        assert data["full"]["after"] == data["ablation"]["full"]
        assert data["full"]["before"] == data["ablation"]["base"]
    assert json.loads(raw["seal.json"]) == {name:sha256(payload).hexdigest() for name,payload in raw.items()
                                            if name!="seal.json"}
    assert all(b"\r" not in value and value.endswith(b"\n") for value in raw.values())


def test_save_refuses_overwrites_and_incomplete_input(tmp_path, full_bundle):
    folder = tmp_path/"output"
    assert replay.save(folder,full_bundle) == "generated"
    assert replay.save(folder,full_bundle) == "identical"
    previous = {path.name:path.read_bytes() for path in folder.iterdir()}
    assert previous == full_bundle
    with pytest.raises(ValueError):
        replay.save(folder,dict(previous, **{"protocol.json":b"{}"}))
    assert previous == {path.name:path.read_bytes() for path in folder.iterdir()}


@pytest.mark.parametrize("name",["seal.json","protocol.json","matrix.jsonl","replay.json"])
@pytest.mark.parametrize("case",["remove","edit","extra","reorder"])
def test_wrong_record_rejected(tmp_path, full_bundle, name, case):
    altered = full_bundle.copy()
    value = altered[name]
    if case=="remove":
        del altered[name]
    if case=="edit":
        altered[name] = value.replace(b'"',b" ",1)
    if case=="extra":
        altered[name] += value
    if case=="reorder":
        altered[name] = value[10:]+value[:10]
    folder = tmp_path/"attempt"
    with pytest.raises(ValueError):
        replay.save(folder,altered)
    assert not folder.exists()


def test_existing_incomplete_delivery_untouched(tmp_path, full_bundle):
    (tmp_path/"matrix.jsonl").write_bytes(b"partial")
    with pytest.raises(ValueError):
        replay.save(tmp_path,full_bundle)
    assert list(tmp_path.iterdir()) == [tmp_path/"matrix.jsonl"]
    assert (tmp_path/"matrix.jsonl").read_bytes() == b"partial"


def test_frozen_outputs_exact(full_bundle):
    assert sha256(full_bundle["seal.json"]).hexdigest() == "18305eb88e0ea199f977a9184ab40a8b6a4a69fe8523bc6d3f6f679ada11b1b5"
    for name,raw in full_bundle.items():
        assert (replay.ROOT/"phase19"/name).read_bytes().replace(b"\r\n",b"\n") == raw
