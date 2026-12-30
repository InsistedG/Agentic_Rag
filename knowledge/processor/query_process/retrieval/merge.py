"""检索事件与账本。"""
import json

from .contracts import Attempt


def event_patch(event: Attempt, digest: str) -> dict:
    key = json.dumps([event.run_ref, event.task, event.round, event.channel,
                      event.attempt, "result"], separators=(",", ":"))
    return {key: [{"attempt": event.model_dump(), "digest": digest}]}


def merge_events(left: dict, right: dict) -> dict:
    """按键和规范载荷取并集，冲突不会被后续重放覆盖。"""
    merged = {}
    for key in sorted(left.keys() | right.keys()):
        values = {
            json.dumps(row, sort_keys=True, allow_nan=False, separators=(",", ":"))
            for group in (left, right) for row in group.get(key, ())
        }
        merged[key] = [json.loads(value) for value in sorted(values)]
    return merged


def usage(events: dict) -> dict:
    if any(len(rows) != 1 for rows in events.values()):
        raise ValueError("event_conflict")
    items = [v[0]["attempt"] for v in events.values() if v[0]["attempt"]["started"]]
    return {"attempts": len(items), **{
        key: sum(row[key] for row in items) if all(row[key] is not None for row in items) else None
        for key in ("tokens", "cost")
    }}
