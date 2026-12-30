"""TEST-563 / SC-563 · 真实系统管道，替换的仅是子进程模型。"""
from concurrent.futures import ThreadPoolExecutor
import subprocess
import sys
import time

import pytest

from knowledge.tools import bge_process as bp
from knowledge.test.query.test_bge_worker import sample


SCRIPT = r"""
import sys, os, json, time, pathlib
mode, path = sys.argv[1:]
pathlib.Path(path + ".pid").write_text(str(os.getpid()))
if mode == 'no_ready':
    sys.exit(1)
if mode == 'slow_ready':
    time.sleep(.6)
print('[0,"ready",true]' if mode != 'bad_ready' else 'worker diagnostic')
if mode == 'blocked':
    time.sleep(.9)
for line in sys.stdin.buffer:
    i, action, rows = json.loads(line)
    with pathlib.Path(path).open("a") as file:
        print(i, file=file)
    if mode == 'exit':
        sys.exit(3)
    if mode == 'oversize':
        print(" " * (8 * 1024 * 1024 + 1))
        continue
    if mode == 'late':
        time.sleep(.65)
    if mode == 'slow' and i == 1:
        time.sleep(.28)
    if mode == 'malformed':
        print('sensitive-marker')
        continue
    if mode == 'wrong':
        i += 1
    if mode == 'repeat':
        i = 1
    print(json.dumps([i, action, [float(row[0]) for row in rows]]))
"""


@pytest.fixture
def worker(monkeypatch, tmp_path):
    popen = subprocess.Popen
    children = []
    clients = []
    log = tmp_path / "sequences"
    def launch(mode="normal", **args):
        def spawn(argv, **kwargs):
            assert argv == [sys.executable, "-B", "-u", "-s", "-m", "knowledge.tools.bge_worker"]
            assert kwargs["stderr"] == subprocess.DEVNULL
            assert "PYTHONPATH" not in kwargs["env"] and "DEEPSEEK_API_KEY" not in kwargs["env"]
            assert not kwargs.get("shell", False)
            child = popen([sys.executable, "-I", "-u", "-c", SCRIPT, mode, str(log)], **kwargs)
            children.append(child)
            return child
        monkeypatch.setattr(subprocess, "Popen", spawn)
        client = bp.LocalProcess(sample(tmp_path), **args)
        clients.append(client)
        return client
    yield launch, children, log
    for client in clients:
        client.close()
    for child in children:
        if child.poll() is None:
            child.kill()
            child.wait(3)


PAIR = [["1", "显示器"]]


def test_popen_owns_model_process_not_a_venv_launcher(worker):
    launch, children, log = worker
    process = launch()
    process.start()
    assert int(log.with_suffix(".pid").read_text()) == children[0].pid
    process.close()
    released(children[0])


def test_exit_before_next_call_is_sanitized_and_reaped(worker):
    """TEST-563 / SC-563 · 退出后的第一问报受控错误，两个管道都关闭。"""
    launch, children, log = worker
    process = launch()
    process.start()
    children[0].kill()
    children[0].wait(3)
    with pytest.raises(bp.Unavailable):
        process.call("rank", PAIR, timeout=1)
    released(children[0])
    assert not log.exists()


def dispatched(log):
    until = time.monotonic() + 2
    while not (log.exists() and log.stat().st_size):
        assert time.monotonic() < until
        time.sleep(.005)


def released(child):
    assert child.poll() is not None and child.stdin.closed and child.stdout.closed


def test_serialized_and_bound_pair_response(worker):
    launch, children, log = worker
    process = launch()
    process.start()
    with ThreadPoolExecutor(6) as pool:
        answers = list(pool.map(lambda i: process.call("rank", [[str(i), "内容"]]), range(24)))
    assert answers == [[i] for i in range(24)]
    assert log.read_text().splitlines() == list(map(str, range(1, 25)))
    process.close()
    process.close()
    released(children[0])
    with pytest.raises(bp.Unavailable):
        process.call("rank", PAIR)
    with pytest.raises(bp.Unavailable):
        process.start()
    assert len(children) == 1


@pytest.mark.parametrize("mode", ["no_ready", "bad_ready", "slow_ready"])
def test_bad_boot_or_timeout_reaped(worker, mode):
    launch, children, log = worker
    process = launch(mode, startup=.12 if mode == "slow_ready" else 3)
    with pytest.raises(bp.Unavailable):
        process.start()
    released(children[0])
    assert not log.exists()


@pytest.mark.parametrize("mode", ["wrong", "exit", "malformed", "oversize", "repeat"])
def test_invalidated_after_bad_reply(worker, mode):
    launch, children, log = worker
    process = launch(mode)
    process.start()
    if mode == "repeat":
        assert process.call("rank", PAIR) == [1]
    with pytest.raises(bp.Unavailable) as error:
        process.call("rank", PAIR)
    assert "sensitive" not in str(error.value)
    released(children[0])
    with pytest.raises(bp.Unavailable):
        process.call("rank", PAIR)
    assert len(log.read_text().splitlines()) == (2 if mode == "repeat" else 1)


@pytest.mark.parametrize("mode", ["late", "blocked"])
def test_deadline_bounds_write_and_read(worker, mode):
    launch, children, log = worker
    process = launch(mode)
    process.start()
    pairs = PAIR if mode == "late" else [["1", "z" * 60000] for _ in range(20)]
    start = time.monotonic()
    with pytest.raises(bp.Unavailable):
        process.call("rank", pairs, timeout=.10)
    assert time.monotonic() - start < .55
    released(children[0])


@pytest.mark.parametrize("timeout", [-1, 0, True, "1", float("inf"), float("nan")])
def test_invalid_or_empty_budget_never_dispatched(worker, timeout):
    launch, children, log = worker
    process = launch()
    process.start()
    with pytest.raises((TimeoutError, ValueError)):
        process.call("rank", PAIR, timeout)
    assert not log.exists()
    assert process.call("rank", PAIR) == [1]
    assert log.read_text().strip() == "1"


def test_invalid_data_can_continue_without_losing_queue(worker):
    launch, children, log = worker
    process = launch()
    process.start()
    with pytest.raises(ValueError):
        process.call("rank", [[""]])
    assert process.call("rank", PAIR) == [1]
    assert log.read_text().strip() == "1"


def test_queue_timeout_does_not_cancel_active_request(worker):
    launch, children, log = worker
    process = launch("slow")
    process.start()
    with ThreadPoolExecutor(1) as pool:
        pending = pool.submit(process.call, "rank", PAIR)
        dispatched(log)
        with pytest.raises(TimeoutError):
            process.call("rank", PAIR, timeout=.02)
        assert pending.result(2) == [1]
    assert process.call("rank", PAIR) == [1]
    assert log.read_text().splitlines() == ["1", "2"]


def test_close_interrupts_blocked_inference(worker):
    launch, children, log = worker
    process = launch("late")
    process.start()
    with ThreadPoolExecutor(2) as pool:
        pending = pool.submit(process.call, "rank", PAIR)
        dispatched(log)
        second = pool.submit(process.call, "rank", PAIR)
        process.close()
        for item in (pending, second):
            with pytest.raises(bp.Unavailable):
                item.result(2)
    released(children[0])
    assert log.read_text().splitlines() == ["1"]


def test_start_failure_does_not_print_settings(monkeypatch, tmp_path):
    def fail(*args, **kwargs):
        raise OSError("private-marker")
    monkeypatch.setattr(subprocess, "Popen", fail)
    process = bp.LocalProcess(sample(tmp_path))
    with pytest.raises(bp.Unavailable) as error:
        process.start()
    assert "marker" not in str(error.value)
    process.close()
