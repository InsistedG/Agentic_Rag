"""SC-578 / TEST-578 · 固定两批开发题和可复算位置。"""
from collections import Counter
from hashlib import sha256
import json

import pytest

from knowledge.evaluation import individual_benchmark as bench, inference_cases, trial_cases
from knowledge.services.individual_query import split_questions


PAIRS = {"R01","R07","R08","U04","U08","U09"}


def test_preplanned_positions():
    """TEST-578 / SC-578 · 36 原题、12 等价变换，两轮完全平衡。"""
    jobs = bench.schedule()
    assert len(jobs) == 132
    assert jobs[:66] == list(reversed(jobs[66:]))
    assert Counter(arm for _,arm in jobs) == {"whole":36,"split":36,"common":60}
    for pos,(key,arm) in enumerate(jobs,1):
        assert key[:3] in PAIRS if arm!="common" else key[:3] not in PAIRS
        if pos<=66:
            assert jobs[:66].count((key,arm)) == 1
    assert len({key for key,_ in jobs}) == 48


def test_blind_input_and_slot_transform():
    cases = bench.cases()
    known = [c for m in (inference_cases,trial_cases) for c in m.load_cases()[:18]]
    assert len(cases) == 48 and [cases[c["id"]] for c in known] == known
    assert sum(len(c["gold"]) for c in known) == 36
    assert {c["id"] for c in known if split_questions(c["question"])} == PAIRS
    for key,c in cases.items():
        request = bench.blind(c)
        assert set(request) == {"items","question"} and request["items"] == c["items"]
        assert request["question"] == c["question"] and request["items"] is not c["items"]
        if len(key)==3:
            continue
        origin = cases[key[:3]]
        reverse = key.endswith("-swap")
        parts = split_questions(origin["question"])
        assert parts is not None and c["question"]!=origin["question"]
        assert split_questions(c["question"]) == (parts[::-1] if reverse else parts)
        for field in ("items","gold","phrases","directions"):
            values=origin[field]
            assert c[field] == (values[::-1] if reverse else values)
        assert "reference" not in c
    assert cases == bench.cases()


def test_reject_changes_to_case_file(tmp_path,monkeypatch):
    path = tmp_path/"unaligned.json"
    path.write_bytes(trial_cases.DATA.read_bytes()+b" ")
    monkeypatch.setattr(trial_cases,"DATA",path)
    with pytest.raises(ValueError):
        bench.cases()


@pytest.fixture
def environment(tmp_path,monkeypatch):
    root = tmp_path/"phase20"
    monkeypatch.setattr(bench,"ROOT",root)
    monkeypatch.setattr(bench,"BASE",tmp_path)
    for key in bench.FILES:
        path = tmp_path/key
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(key.encode()+b"\r\n")
    return root


def test_no_file_before_approval(environment):
    assert not environment.exists()
    with pytest.raises((FileNotFoundError,ValueError)):
        with bench.reserve():
            pytest.fail("unfrozen")
    assert not environment.exists()


def test_frozen_protocol_no_content(environment):
    bench.freeze()
    doc = (environment/"protocol.json").read_bytes()
    protocol = json.loads(doc)
    assert protocol["files"] == {name:sha256((name+"\n").encode()).hexdigest() for name in bench.FILES}
    assert protocol["calls"] == 0 and protocol["targets"] == 36 and protocol["paired"] == 18
    assert protocol["positions"] == [list(x) for x in bench.schedule()]
    assert len(protocol["inputs"]) == 48
    assert protocol["snapshot"]["original"] == 616
    assert not any(k in str(protocol) for k in ("phrases","question","gold","reference","华为","HUAWEI"))
    with pytest.raises((ValueError,FileExistsError)):
        bench.freeze()
    assert (environment/"protocol.json").read_bytes() == doc


@pytest.mark.parametrize("case", ["algorithm","manifest","rows","order","unknown","missing"])
def test_frozen_drift_unusable(environment,case):
    bench.freeze()
    path=environment/"protocol.json"
    data=json.loads(path.read_bytes())
    if case=="algorithm":
        (bench.BASE/"services/individual_query.py").write_bytes(b"different")
    elif case=="missing":
        (bench.BASE/"services/individual_query.py").unlink()
    else:
        if case=="order": data["positions"].reverse();data["positions"][0],data["positions"][1]=data["positions"][1],data["positions"][0]
        if case=="unknown": data["extra"]=True
        if case=="rows": data["inputs"].pop("U06")
        if case=="manifest": data["calls"]=False
        path.write_bytes(bench.canonical(data))
    with pytest.raises((ValueError,FileNotFoundError)):
        with bench.reserve():
            pytest.fail("drift")
    assert not (environment/"run-1").exists() and not (environment/".active").exists()


def test_reservation_excludes_parallel_and_implicit_retry(environment):
    bench.freeze()
    with bench.reserve() as first:
        assert first == environment/"run-1"
        with pytest.raises(ValueError):
            with bench.reserve():
                pytest.fail("parallel")
        assert (environment/".active").exists()
    assert not (environment/".active").exists()
    for retry in (None,"x","0"*64):
        with pytest.raises(ValueError):
            with bench.reserve(previous=retry):
                pytest.fail("unverified retry")
    assert not (environment/"run-2").exists()


def test_manifest_includes_transitive_decision_and_snapshot_inputs():
    required={"processor/query_process/agent/answer.py","processor/query_process/agent/telemetry.py",
              "processor/query_process/retrieval/merge.py","processor/query_process/state.py",
              "evaluation/split_audit.py","evaluation/agent_benchmark.py","evaluation/live_benchmark.py",
              "evaluation/decision_benchmark.py","evaluation/constraint_benchmark.py","evaluation/bound_cases.py",
              "evaluation/clause_benchmark.py","services/live_health.py","services/clause_limits.py",
              "services/clause_review.py","services/constraint_review.py","tools/model_response.py"}
    assert not required.difference(bench.FILES)
    assert len(set(bench.FILES))==len(bench.FILES)
