"""本机 BGE 管道协议。每次只接收一行、一个编号和一种操作。"""
import json
import math

MAX_FRAME = 8 * 1024 * 1024
MAX_BATCH = 64
DIMENSION = 1024


def _require(ok):
    if not ok:
        raise ValueError("invalid_frame")


def _unique(items):
    data = dict(items)
    _require(len(data) == len(items))
    return data


def packet(number, action, data):
    try:
        frame = json.dumps([number, action, data], ensure_ascii=False, allow_nan=False,
                           separators=(",", ":")).encode("utf8") + b"\n"
    except (TypeError, ValueError, OverflowError, RecursionError):
        raise ValueError("invalid_frame") from None
    _require(len(frame) <= MAX_FRAME)
    return frame


def _read(frame):
    _require(type(frame) is bytes and len(frame) <= MAX_FRAME
             and frame.endswith(b"\n") and frame.count(b"\n") == 1)
    try:
        row = json.loads(frame.decode("utf8"), object_pairs_hook=_unique)
    except (ValueError, RecursionError):
        raise ValueError("invalid_frame") from None
    _require(type(row) is list and len(row) == 3 and type(row[0]) is int and 0 <= row[0] < 2**53)
    return row


def _inputs(number, action, data):
    _require(type(number) is int and 0 < number < 2**53 and action in ("embed", "rank"))
    _require(type(data) is list and 1 <= len(data) <= MAX_BATCH)
    for row in data:
        if action == "rank":
            _require(type(row) is list and len(row) == 2)
        for text in ([row] if action == "embed" else row):
            _require(type(text) is str and 0 < len(text) <= 65536 and text.strip() and "\0" not in text)
            try:
                text.encode("utf8")
            except UnicodeError:
                raise ValueError("invalid_frame") from None


def request(number, action, data):
    _inputs(number, action, data)
    return packet(number, action, data)


def unpack(frame):
    row = _read(frame)
    _inputs(*row)
    return tuple(row)


def _finite(value):
    return type(value) in (int, float) and abs(value) <= 3.4e38 and math.isfinite(value)


def response(frame, number, action, size):
    seq, kind, data = _read(frame)
    _require(type(number) is int and seq == number and kind == action and type(size) is int)
    if action == "ready":
        _require(not number and not size and data is True)
        return True
    _require(number > 0 and 1 <= size <= MAX_BATCH)
    if action == "rank":
        _require(type(data) is list and len(data) == size and all(_finite(v) for v in data))
        return data
    _require(action == "embed" and type(data) is dict and data.keys() == {"dense","sparse"})
    for matrix in data.values():
        _require(type(matrix) is list and len(matrix) == size)
    for row in data["dense"]:
        _require(type(row) is list and len(row) == DIMENSION and all(_finite(v) for v in row))
    result = []
    for row in data["sparse"]:
        _require(type(row) is dict and 1 <= len(row) <= 8192)
        vector = {}
        for index, weight in row.items():
            _require(1 <= len(index) <= 10 and index.isascii() and index.isdecimal()
                     and str(int(index)) == index and int(index) <= 2**31-1 and _finite(weight) and weight >= 0)
            vector[int(index)] = weight
        result.append(vector)
    return {"dense":data["dense"], "sparse":result}
