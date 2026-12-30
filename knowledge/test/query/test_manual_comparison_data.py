"""TEST-305 / SC-305 两份实测快照仅来自同目录的冻结合成结果。"""
import hashlib
import json
from pathlib import Path

import pytest


pytestmark = pytest.mark.usefixtures("isolated")
_FILE = Path(__file__).with_name("manual_comparison.json")
_SHA = {
    "original": "160e25dd2649597b3c8052b8560ae309b192a18a168ffe97eb149a416ca4cfc5",
    "tables": "db7c73baec5852363c381e0937529da7c342da3397514e3b546e14f2a5ef3dbe",
}


def _dump(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def test_frozen_manual_reports():
    assert _FILE.is_file(), "缺少已复核的两组手册报告"
    from knowledge.test.query.manual_comparison_data import load_reports

    reports = load_reports()
    assert reports.keys() == _SHA.keys()
    for name, report in reports.items():
        assert hashlib.sha256(_dump(report).encode()).hexdigest() == _SHA[name]
        assert set(report["delivery"]) == {"sync", "sse"}
        modes = report["delivery"]
        assert _dump(modes["sync"]) == _dump(modes["sse"])
        assert set(modes["sync"]) == {"D1", "D2", "D3", "D5", "compare"}
        assert report["release"] is False
        assert not {"encode_seconds", "rank_seconds"} & report.keys()


def _supply(monkeypatch, body):
    def read(path, *, encoding):
        assert path == _FILE and encoding == "utf-8"
        if isinstance(body, Exception):
            raise body
        return body

    monkeypatch.setattr(Path, "read_text", read)


def test_reports_are_fresh_and_path_cannot_be_overridden(monkeypatch, tmp_path):
    from knowledge.test.query.manual_comparison_data import load_reports

    monkeypatch.chdir(tmp_path)
    first = load_reports()
    first["tables"]["delivery"]["sse"].pop("compare")
    assert "compare" in load_reports()["tables"]["delivery"]["sse"]
    with pytest.raises(TypeError):
        load_reports("other.json")
    raw = json.loads(_FILE.read_text(encoding="utf-8"))
    _supply(monkeypatch, _dump(raw))
    assert load_reports() == raw


@pytest.mark.parametrize("fault", [
    "missing", "unknown", "swap", "duplicate_group", "duplicate_nested", "escaped_duplicate",
    "non_object", "empty", "truncated", "second_document", "nan", "infinite", "overflow", "deep",
    "unreadable", "absent", "encoding",
])
def test_invalid_report_file(monkeypatch, fault):
    from knowledge.test.query.manual_comparison_data import load_reports

    reports = json.loads(_FILE.read_text(encoding="utf-8"))
    raw = _dump(reports)
    supplied = {
        "missing": _dump({"original": reports["original"]}),
        "unknown": _dump(dict(reports, extra=1)),
        "swap": _dump({"original": reports["tables"], "tables": reports["original"]}),
        "duplicate_group": '{"tables":null,' + raw[1:],
        "duplicate_nested": raw.replace('"answer":', '"answer":"X","answer":', 1),
        "escaped_duplicate": raw.replace('"rounds":', '"roun\\u0064s":0,"rounds":', 1),
        "non_object": "[]",
        "empty": "",
        "truncated": raw[:-1],
        "second_document": raw + "{}",
        "nan": raw.replace('"rounds":0', '"rounds":NaN', 1),
        "infinite": raw.replace('"rounds":0', '"rounds":Infinity', 1),
        "overflow": raw.replace('"rounds":0', '"rounds":1e309', 1),
        "deep": "[" * 5000 + "]" * 5000,
        "unreadable": PermissionError("合成错误"),
        "absent": FileNotFoundError("合成错误"),
        "encoding": UnicodeDecodeError("utf8", b"\\xff", 0, 1, "合成错误"),
    }[fault]
    assert supplied != raw
    _supply(monkeypatch, supplied)
    with pytest.raises(ValueError, match="^invalid_manual_reports$"):
        load_reports()


@pytest.mark.parametrize("method,answer", [("is_symlink", True), ("is_file", False)])
def test_requires_local_regular_report(monkeypatch, method, answer):
    from knowledge.test.query.manual_comparison_data import load_reports

    monkeypatch.setattr(Path, method, lambda self: answer)
    monkeypatch.setattr(Path, "read_text", lambda *_args, **_kwargs: pytest.fail("不得读非普通文件"))
    with pytest.raises(ValueError, match="^invalid_manual_reports$"):
        load_reports()


@pytest.mark.parametrize("name", _SHA)
@pytest.mark.parametrize("fault", [
    "time", "metadata", "release", "missing_transport", "unexpected_transport", "single_mode",
    "swap_case", "missing_case", "extra_case", "same_drift", "numeric_id", "bool_round", "extra_key",
])
def test_report_drift(monkeypatch, name, fault):
    from knowledge.test.query.manual_comparison_data import load_reports

    reports = json.loads(_FILE.read_text(encoding="utf-8"))
    report = reports[name]
    modes = report["delivery"]
    if fault == "time":
        report["rank_seconds"] = 5
    elif fault == "metadata":
        report["device"] = "other"
    elif fault == "release":
        report["release"] = True
    elif fault == "missing_transport":
        del modes["sync"]
    elif fault == "unexpected_transport":
        modes["preview"] = modes["sse"]
    elif fault == "single_mode":
        modes["sse"]["D1"]["answer"] = "漂移"
    else:
        for data in modes.values():
            if fault == "swap_case":
                data["D1"], data["D2"] = data["D2"], data["D1"]
            elif fault == "missing_case":
                del data["D3"]
            elif fault == "extra_case":
                data["D4"] = data["D5"]
            elif fault == "same_drift":
                data["compare"]["answer"] = "漂移"
            elif fault == "numeric_id":
                first = data["D2"]["origins"][0]
                first["chunk_id"] = int(first["chunk_id"])
            elif fault == "bool_round":
                data["D5"]["rounds"] = False
            elif fault == "extra_key":
                data["D5"]["other"] = []
    _supply(monkeypatch, _dump(reports))
    with pytest.raises(ValueError, match="^invalid_manual_reports$"):
        load_reports()
