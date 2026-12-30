"""在固定时钟、两个时区内运行正式页脚本，离线比对历史时间。"""
import json
import os
from pathlib import Path
import re
import subprocess

import pytest


_CASES = [
    # 传统秒数。0 是纪元，不能当作缺值。
    (0, "08:00", "19:00"),
    (-1, "07:59", "18:59"),
    ("1721491200", "00:00", "12:00"),
    (1721534400, "12:00", "00:00"),
    (1709230079.123, "02:07", "13:07"),
    ("1709230079.123", "02:07", "13:07"),
    # FastAPI 可返回 UTC 的无偏移文本、显式偏移或 Z。同一时刻只转换一次。
    ("2024-02-29T18:07:59.123456", "02:07", "13:07"),
    ("2024-02-29T18:07:59.123Z", "02:07", "13:07"),
    ("2024-02-29T18:07:59+00:00", "02:07", "13:07"),
    ("2024-03-01T02:07:59.123456+08:00", "02:07", "13:07"),
    ("2024-02-29T12:37:59-05:30", "02:07", "13:07"),
    ("2024-07-21T00:03:00", "08:03", "20:03"),
    ("2024-12-12T06:41:27Z", "14:41", "01:41"),
]
_INVALID = [
    None, "", "  ", False, True, [], [60], {}, "unknown", "0x3c", 10**16,
    "2024-03-02", "03/02/2024 01:02:03", "2024-03-02 01:02:03",
    "2024-02-30T18:07:59Z", "2023-02-29T18:07:59", "2024-04-31T18:07:59+08:00",
    "2024-13-01T18:07:59", "2024-03-02T25:07:59", "2024-03-02T18:60:59Z",
    "2024-03-02T18:07:59+25:00", "2024-03-02T18:07:59Zextra",
]


_NODE = r"""
const vm = require("node:vm");
const {script, values, timezone} = JSON.parse(require("node:fs").readFileSync(0, "utf8"));
process.env.TZ = timezone;
const fixed = Date.parse("2024-11-02T13:48:00Z");
class FixedDate extends Date {
  constructor(...args) { super(...(args.length ? args : [fixed])); }
  static now() { return fixed; }
}
const nodes = new Map();
const context = vm.createContext({
  Date: FixedDate, location:{origin:"http://example.invalid"},
  localStorage:{getItem:()=>null}, setTimeout(){},
  document:{
    getElementById(id) {
      if (!nodes.has(id)) nodes.set(id, {addEventListener(){}, focus(){}, value:""});
      return nodes.get(id);
    },
    querySelectorAll:()=>[]
  },
  values: [...values, undefined, NaN, Infinity, -Infinity]
});
vm.runInContext(script, context, {timeout:1000});
const results = vm.runInContext("values.map(v => formatTime(v))", context, {timeout:1000});
process.stdout.write(JSON.stringify(results));
"""


@pytest.fixture(scope="module", params=[("Asia/Shanghai", 1), ("America/New_York", 2)],
                ids=["shanghai", "new_york"])
def rendered(request):
    zone, column = request.param
    page = Path(__file__).resolve().parents[2] / "front" / "chat.html"
    script, = re.findall(r"<script>(.*?)</script>", page.read_text(encoding="utf-8"), re.S)
    values = [case[0] for case in _CASES] + _INVALID
    env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "WINDIR") if k in os.environ}
    result = subprocess.run(
        ["node", "-e", _NODE], check=True, capture_output=True, encoding="utf-8", env=env, timeout=10,
        input=json.dumps(dict(script=script, values=values, timezone=zone)),
    )
    return json.loads(result.stdout), column


@pytest.mark.parametrize("index", range(len(_CASES)), ids=[str(row[0]) for row in _CASES])
def test_chat_time_local(rendered, index):
    """TEST-222 / SC-222 兼容秒数和 ISO，按消息发生时的本地时区显示，含闰日、跨日及夏令时。"""
    results, column = rendered
    assert results[index] == _CASES[index][column]


@pytest.mark.parametrize("index", range(len(_INVALID) + 4),
                         ids=[repr(v) for v in _INVALID] + ["undefined", "NaN", "Infinity", "-Infinity"])
def test_chat_time_unknown(rendered, index):
    """TEST-222 / SC-222 缺失、伪秒值、无效日期与越界输入不显示时间，不能以当前时刻代替。"""
    results, _ = rendered
    assert results[len(_CASES) + index] == ""
