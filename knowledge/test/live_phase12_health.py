"""独立的短合成推理。检查完整回包，绝不保存请求、响应正文和异常文本。"""
import argparse
import asyncio
from datetime import datetime, timezone
import json
import os
from time import perf_counter

import httpx

from knowledge.evaluation import constraint_judge as scoring
from knowledge.evaluation.live_benchmark import billing, _metered
from knowledge.test.live_phase11_probe import now

TIMEOUT = 14
# 98 次开发诊断、2 次首次人工诊断已派发。每组提前占用两次，包括中断的组。
MAX_GROUPS = (600 - 98 - 2) // 2


def _unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("duplicate_key")
    return dict(pairs)


async def _one(client, timeout):
    started, clock = now(), perf_counter()
    issue, cost = None, billing([None])
    try:
        async with asyncio.timeout(timeout):
            response = await client.post("https://api.deepseek.com/chat/completions",
                json=dict(model="deepseek-flash", temperature=0, max_tokens=32,
                          response_format={"type":"json_object"}, thinking={"type":"disabled"},
                          messages=[dict(role="user",content='仅输出 JSON 对象 {"ready":true}')]),
                follow_redirects=False, timeout=timeout)
            if response.status_code != 200:
                issue = {401:"auth", 403:"forbidden", 402:"balance", 429:"rate"}.get(
                    response.status_code, "upstream" if response.status_code >= 500 else "status")
            else:
                data = json.loads(response.content, object_pairs_hook=_unique)
                cost = billing([data.get("usage")])
                choice, = data["choices"]
                message = choice["message"]
                value = json.loads(message["content"], object_pairs_hook=_unique)
                if (choice["finish_reason"] != "stop" or message["role"] != "assistant"
                        or type(choice["index"]) is not int or choice["index"] != 0
                        or type(value) is not dict or set(value) != {"ready"} or value["ready"] is not True):
                    issue = "invalid_json"
                elif cost["usd"] is None:
                    issue = "receipt"
    except (TimeoutError, httpx.TimeoutException):
        issue = "timeout"
    except httpx.HTTPError:
        issue = "transport"
    except (KeyError, ValueError, TypeError, AttributeError, RecursionError):
        issue = "invalid_json"
    elapsed = (perf_counter()-clock)*1000
    return dict(start=started, end=now(), ms=round(elapsed,3), billing=cost,
                issue="timeout" if elapsed > timeout*1000 else issue)


async def check(client, timeout=TIMEOUT):
    rows = []
    for _ in range(2):
        rows.append(await _one(client, timeout))
        if rows[-1]["issue"]:
            break
    return dict(model="deepseek-flash", ready=all(r["issue"] is None for r in rows), checks=rows)


def valid(data):
    stamp = datetime.now(timezone.utc)
    if (data["model"] != "deepseek-flash" or data["ready"] is not True
            or type(data["checks"]) is not list or len(data["checks"]) != 2):
        return False
    previous = None
    for row in data["checks"]:
        begin, end = (datetime.fromisoformat(row[k]) for k in ("start","end"))
        cost = row["billing"]
        if (row["issue"] is not None or type(row["ms"]) not in (int,float)
                or not 0 <= row["ms"] <= TIMEOUT*1000 or not 0 <= (end-begin).total_seconds() <= TIMEOUT+.1
                or not 0 <= (stamp-begin).total_seconds() <= 600 or end > stamp
                or previous is not None and begin < previous
                or "hit" not in cost or not _metered(cost,1) or cost["calls"] != 1):
            return False
        previous = end
    return True


def groups(root):
    paths = sorted((root/"health").glob("*.json"))
    if len(paths)>MAX_GROUPS or any(p.name != f"{n:03}.json" for n,p in enumerate(paths,1)):
        raise ValueError("health_budget")
    return paths


def run():
    key = os.environ.get("DEEPSEEK_API_KEY","").strip()
    if not key:
        raise ValueError("missing_credential")
    root = scoring.ROOT
    index = len(groups(root))+1
    if index > MAX_GROUPS or (root/"replica").exists():
        raise ValueError("health_closed")

    async def paid():
        async with httpx.AsyncClient(trust_env=False, follow_redirects=False, timeout=TIMEOUT,
                                     headers={"Authorization":"Bearer "+key}) as client:
            return await check(client)

    (root/"health").mkdir(exist_ok=True)
    with (root/"health"/f"{index:03}.json").open("x", encoding="utf8", newline="\n") as target:
        data = asyncio.run(paid())
        json.dump(data, target, indent=2, allow_nan=False)
        target.write("\n")
    print("health", index, data["ready"], [r["issue"] for r in data["checks"]])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--run-paid-live", action="store_true", required=True)
    parser.parse_args()
    try:
        run()
    except Exception as exc:
        raise SystemExit(type(exc).__name__) from None
