"""只读两次本机实验的冻结结果，不依赖业务、模型或外部配置。"""
import hashlib
import json
from pathlib import Path


_REPORTS = Path(__file__).with_name("manual_comparison.json")
_SHA256 = {
    "original": "160e25dd2649597b3c8052b8560ae309b192a18a168ffe97eb149a416ca4cfc5",
    "tables": "db7c73baec5852363c381e0937529da7c342da3397514e3b546e14f2a5ef3dbe",
}
_CASES = {"D1", "D2", "D3", "D5", "compare"}


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError
    return result


def _canonical(value):
    # 与实测报告相同，按键排序并保留默认 ASCII 转义。区分 true、1 和 1.0。
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def load_reports():
    """每次从固定位置读取，任一组或任一传输异常都拒绝整页回放。"""
    try:
        if _REPORTS.is_symlink() or not _REPORTS.is_file():
            raise ValueError
        reports = json.loads(_REPORTS.read_text(encoding="utf-8"), object_pairs_hook=_unique)
        if not isinstance(reports, dict) or reports.keys() != _SHA256.keys():
            raise ValueError
        for name, expected in _SHA256.items():
            report = reports[name]
            modes = report.get("delivery") if isinstance(report, dict) else None
            if (not isinstance(modes, dict) or modes.keys() != {"sync", "sse"}
                    or not isinstance(modes["sync"], dict) or modes["sync"].keys() != _CASES
                    or _canonical(modes["sync"]) != _canonical(modes["sse"])
                    or hashlib.sha256(_canonical(report)).hexdigest() != expected):
                raise ValueError
        return reports
    except (OSError, ValueError, RecursionError):
        raise ValueError("invalid_manual_reports") from None
