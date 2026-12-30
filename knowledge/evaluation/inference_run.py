"""单实例串行评测的派发账本和负载预检。导入不联网。"""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import math
from pathlib import Path
from threading import Condition

from knowledge.processor.query_process.agent.model import _unique, bounded_chat
from knowledge.services.live_transport import InferenceTransport, TIMEOUT, receipt
from . import inference_cases as cases
from . import inference_judge as scoring
from . import inference_metrics as metrics
from .inference_pins import PINNED

ROOT = Path(__file__).resolve().parent / "reports" / "phase13"
LIMITS = {"dev":240, "pairs":48, "controls":12, "facts":1440, "judge":48}
FATAL = {"auth", "quota", "request_blocked", "budget_blocked", "redirect"}


class Book:
    """在传输层逐次预扣。只授予当前测量位置的额度，未开始和结算后不能派发。"""
    def __init__(self, model, limit):
        if type(limit) is not int or not 1 <= limit <= 1440:
            raise ValueError("invalid_limit")
        self.transport = model.root_client._client._transport
        if not isinstance(self.transport, InferenceTransport):
            raise ValueError("unguarded_transport")
        self.limit = limit
        self._lock = Condition()
        self._allowance = self._inflight = self.sent = 0
        self._active = False
        self.records = []
        self._events = []
        self.halt = None
        self.pause = False
        self._streak = 0
        self._paused_at = None
        self.recoveries = 0

    def __enter__(self):
        if self.transport.admit is not None or self.transport.record is not None:
            raise ValueError("already_metered")
        self.transport.admit, self.transport.record = self._admit, self._record
        return self

    def __exit__(self, *_):
        self.transport.admit = self.transport.record = None

    def suspend(self):
        with self._lock:
            self.pause = True
            self._paused_at = datetime.now(timezone.utc)

    def resume(self, group):
        with self._lock:
            if (not self.pause or self.halt or self._active or self.recoveries >= 2
                    or not self._paused_at or not valid(group)
                    or datetime.fromisoformat(group["checks"][0]["events"][0]["start"])
                    < self._paused_at + timedelta(seconds=60)):
                raise ValueError("recovery_denied")
            self.pause = False
            self.recoveries += 1
            self._streak = 0

    def begin(self, reserve):
        with self._lock:
            if (type(reserve) is not int or not 1 <= reserve <= 12 or self.sent + reserve > self.limit
                    or self._active or self._inflight or self.halt or self.pause):
                raise ValueError("reserve_denied")
            self._allowance, self._active, self._events = reserve, True, []

    def _admit(self):
        with self._lock:
            if not self._active or self._allowance <= 0 or self.halt or self.pause:
                return False
            self._allowance -= 1
            self.sent += 1
            self._inflight += 1
            return True

    def _record(self, event):
        with self._lock:
            if event["sent"]:
                self._inflight -= 1
                self.records.append(event["usage"])
                self._streak = 0 if event["outcome"] == "ok" else self._streak + 1
                if self._streak >= 2 or event["outcome"] == "rate_limit":
                    self.pause = True
            self._events.append(event)
            if event["outcome"] == "circuit_open":
                self.pause = True
            if not self._active or (event["outcome"] in FATAL
                                    and not (self.pause and event["outcome"] == "budget_blocked")):
                self.halt = self.halt or event["outcome"]
            self._lock.notify_all()

    def finish(self):
        with self._lock:
            self._allowance = 0
            if (not self._active or not self._lock.wait_for(lambda: self._inflight == 0, timeout=TIMEOUT+1)
                    or self.sent != len(self.records)):
                raise ValueError("incomplete_accounting")
            self._active = False
            if self.pause:
                self.suspend()
            return self._events


# 合成题分别验证 JSON、较长上下文中的精确选取和条件方向。参数与业务客户端共用。
CHECKS = (
    ("short", '只返回 JSON 对象 {"ready":true}', {"ready":True}),
    ("window", "以下是合成设备手册。仅按原文返回编号 47 的记录，以 JSON 对象输出。"
     '格式为 {"slot":整数,"mode":"原始模式"}。\n'
     + "\n".join(f"编号 {i} 仅在模式 M{(i*17)%97:02} 允许输出。其余模式下开关禁用。" for i in range(1,81)),
     {"slot":47, "mode":"M23"}),
    ("conditions", '只返回 JSON 对象 {"enabled":[允许的编号],"blocked":[禁止的编号]}，数组元素是整数。'
     "手册明确规定外接电源可录像，电池供电时禁止录像。1 号外接电源，2 号电池供电。判断录像能力。",
     {"enabled":[1], "blocked":[2]}),
)


def health(model):
    rows = []
    with Book(model, 3) as book:
        for name, prompt, target in CHECKS:
            book.begin(1)
            correct = False
            try:
                answer = bounded_chat(model, TIMEOUT, lambda: None, output_tokens=128).invoke(prompt)
                data = json.loads(answer.content, object_pairs_hook=_unique)
                correct = json.dumps(data, sort_keys=True) == json.dumps(target, sort_keys=True)
            except Exception:
                pass
            events = book.finish()
            ok = (correct and len(events) == 1 and events[0]["outcome"] == "ok"
                  and events[0]["ms"] <= TIMEOUT * 1000)
            rows.append(dict(name=name, correct=correct, events=events))
            if not ok:
                break
    return dict(model="deepseek-flash", ready=ok and len(rows)==3, checks=rows)


def _duration(value):
    return type(value) in (int, float) and math.isfinite(value) and 0 <= value <= TIMEOUT*1000


def valid(report, *, now=None):
    try:
        if (report["model"] != "deepseek-flash" or report["ready"] is not True
                or type(report["checks"]) is not list or len(report["checks"]) != len(CHECKS)):
            return False
        previous = None
        now = now or datetime.now(timezone.utc)
        for (name, _, _), row in zip(CHECKS, report["checks"], strict=True):
            event, = row["events"]
            start = datetime.fromisoformat(event["start"])
            if (row["name"] != name or row["correct"] is not True or event["outcome"] != "ok"
                    or event["sent"] is not True or event["status"] != 200 or not receipt(event["usage"])
                    or not _duration(event["ms"]) or not _duration(event["head_ms"])
                    or event["head_ms"] > event["ms"] or not 0 <= (now-start).total_seconds() <= 300
                    or previous and start <= previous):
                return False
            previous = start
        return True
    except (ValueError, TypeError, KeyError, OverflowError):
        return False


def available():
    """仅判断能否使用，不记录账户内容。不把余额读请求作为推理验证。"""
    import asyncio
    import os
    import httpx

    async def read():
        async with asyncio.timeout(10), httpx.AsyncClient(trust_env=False, follow_redirects=False,
                                                        timeout=8) as client:
            headers = {"Authorization":"Bearer " + os.environ["DEEPSEEK_API_KEY"].strip()}
            async with client.stream("GET","https://api.deepseek.com/user/balance",headers=headers) as response:
                if response.status_code != 200:
                    return None
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    if len(body)+len(chunk) > 16384:
                        return None
                    body.extend(chunk)
                value = json.loads(body, object_pairs_hook=_unique)["is_available"]
                return value if type(value) is bool else None
    try:
        return asyncio.run(read())
    except Exception:
        return None


def preflight(model):
    path = ROOT / "health"
    if (ROOT.is_symlink() or path.is_symlink() or path.resolve().parent != ROOT.resolve()
            or ROOT.resolve() != ROOT.absolute()):
        raise ValueError("invalid_destination")
    path.mkdir(parents=True, exist_ok=True)
    paths = sorted(path.iterdir())
    if len(paths) >= 20 or any(p.is_symlink() or not p.is_file() or p.name != f"{i:03}.json"
                               for i, p in enumerate(paths,1)):
        raise ValueError("health_budget")
    if available() is not True:
        raise ValueError("account_unavailable")
    name = f"{len(paths)+1:03}.json"
    with (path/name).open("x", encoding="utf8", newline="\n") as target:
        report = health(model)
        json.dump(report, target, allow_nan=False, indent=2)
        target.write("\n")
    print("preflight", name, *(r["events"][0]["outcome"] if r["events"] else "local"
                               for r in report["checks"]), "ready" if valid(report) else "closed", flush=True)
    return name, report


# 真实裁判和离线展示共用一份核验逻辑，避免发生原始行一致但放行依据不一致的情况。
def _decode(raw):
    return json.loads(raw,object_pairs_hook=_unique)


def _read(root, name, pin=None):
    file = root/name
    if file.resolve()!=file.absolute() or not file.is_file():
        raise ValueError("invalid_path")
    payload = file.read_bytes().replace(b"\r\n",b"\n")
    if name not in PINNED and pin is None:
        raise ValueError("unregistered_evidence")
    digest = sha256(payload).hexdigest()
    if digest!=PINNED.get(name,digest) or pin is not None and digest!=pin:
        raise ValueError("modified_evidence")
    if name.endswith(".jsonl"):
        return [_decode(line) for line in payload.splitlines()]
    return _decode(payload)


def _health(root):
    directory = root/"health"
    observed = []
    files = sorted(directory.iterdir())
    if not 1<=len(files)<=20:
        raise ValueError("invalid_health")
    for number,file in enumerate(files,1):
        if file.name!=f"{number:03}.json":
            raise ValueError("missing_health")
        report = _read(root,"health/"+file.name)
        checks = report["checks"]
        if (report["model"]!="deepseek-flash" or type(report["ready"]) is not bool
                or not 1<=len(checks)<=3 or set(report)!={"model","ready","checks"}):
            raise ValueError("invalid_health")
        for i,row in enumerate(checks):
            if (set(row)!={"name","correct","events"} or row["name"]!=CHECKS[i][0]
                    or type(row["correct"]) is not bool or not isinstance(row["events"],list)
                    or len(row["events"])>1):
                raise ValueError("invalid_check")
            metrics.expenses(row["events"])
            passed = bool(row["correct"] and row["events"] and row["events"][0]["outcome"]=="ok"
                          and row["events"][0]["ms"]<=TIMEOUT*1000)
            if passed != (i<len(checks)-1 or report["ready"]):
                raise ValueError("invalid_probe_result")
        if report["ready"] and not valid(report,now=datetime.fromisoformat(checks[-1]["events"][0]["start"])):
            raise ValueError("invalid_preflight")
        observed.append(report)
    return observed


def _planned(stage):
    if stage=="pairs":
        return [(j["id"],j["method"],None) for j in scoring.counterfactuals()]
    if stage=="controls":
        return [(j["id"],None,None) for j in scoring.calibration()]
    group = cases.development() if stage=="dev" else cases.load_cases()
    return [(c["id"],m,n) for c,m,n in cases.schedule(group,1 if stage=="dev" else 2)
            if stage!="judge" or c["id"] in scoring.TARGETS]


def _utc(stamp):
    if type(stamp) is not str:
        raise ValueError("invalid_stamp")
    dt = datetime.fromisoformat(stamp)
    if dt.utcoffset()!=timedelta(0):
        raise ValueError("invalid_zone")
    return dt


def _batch(root,stage,checks,identity,facts_digest,*,used=None,stopped=None):
    directory = root/stage
    if not directory.exists() and not directory.is_symlink():
        return [],None
    meta = _read(root,stage+"/manifest.json")
    digest = meta["sha256"]
    if not isinstance(digest,str):
        raise ValueError("missing_digest")
    rows = _read(root,stage+"/rows.jsonl",digest)
    plan = _planned(stage)
    required = len(plan)
    reserve = 12 if stage in ("facts","dev") else 1
    binding = dict(identity,facts=facts_digest) if stage=="judge" else identity
    if (meta["identity"]!=binding or meta["stage"]!=stage or meta["model"]!="deepseek-flash"
            or any(type(meta[k]) is not int for k in ("sent","expected","positions","limit"))
            or (meta["stop"] is None and len(rows)!=required)
            or meta["expected"]!=required or meta["positions"]!=len(rows) or len(rows)>required
            or meta["limit"]!=LIMITS[stage] or meta["complete"] is not (meta["stop"] is None and len(rows)==required)
            or not 1<=len(meta["preflight"])<=3 or meta["preflight"][0]["before"]!=0
            or stage=="judge" and not facts_digest):
        raise ValueError("invalid_manifest")
    # 费用按派发时段复算。只信同一行内、且落在本批次的 UTC 原始时间。
    previous_end,deadline = _utc(meta["start"]),_utc(meta["end"])
    if previous_end>deadline:
        raise ValueError("invalid_batch_time")
    for row in rows:
        start,end = _utc(row["start"]),_utc(row["end"])
        if (not previous_end<=start<=end<=deadline
                or any(not start<=_utc(e["start"])<=end for e in row["events"])):
            raise ValueError("invalid_row_time")
        previous_end=end
    used = set() if used is None else used
    previous,prior_name = -1,""
    for entry in meta["preflight"]:
        name,offset=entry["name"],entry["before"]
        if (name not in {f"{n:03}.json" for n in range(1,len(checks)+1)}
                or name in used or name<=prior_name or type(offset) is not int or not previous<offset<=len(rows)
                or offset==len(rows) and meta["stop"]!="recovery_failed"):
            raise ValueError("invalid_check")
        if offset<len(rows):
            group=checks[int(name[:3])-1]
            if not valid(group,now=datetime.fromisoformat(rows[offset]["start"])):
                raise ValueError("stale_health")
            if (offset and datetime.fromisoformat(group["checks"][0]["events"][0]["start"])
                    < datetime.fromisoformat(rows[offset-1]["end"])+timedelta(seconds=60)):
                raise ValueError("early_recovery")
        used.add(name)
        previous,prior_name=offset,name
    ledger = metrics.expenses(e for r in rows for e in r["events"])
    if ledger["calls"]!=meta["sent"] or ledger["calls"]>meta["limit"]:
        raise ValueError("different_ledger")
    for r,position in zip(rows,plan):
        if ((r["id"],r.get("method"),r.get("repeat"))!=position
                or type(r.get("repeat")) is not type(position[2])):
            raise ValueError("invalid_schedule")
        bill = metrics.billing([e["usage"] for e in r["events"] if e["sent"]])
        if bill["calls"]>reserve or any(type(r[k]) is not type(v) or r[k]!=v for k,v in bill.items()):
            raise ValueError("different_ledger")
    if stopped is not None and not meta["complete"]:
        stopped[stage]=meta["stop"]
    return rows,digest if meta["complete"] else None
