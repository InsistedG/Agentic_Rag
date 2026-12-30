"""Windows 本机预览。各宿主使用独立进程，默认双页、模拟和本机模型工作台分开启动。"""
from contextlib import contextmanager, nullcontext
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[3]
LOCAL = ROOT / "knowledge/temp_data/preview"
PORTS = {18765: "memory_preview", 18766: "recovery_preview", 18767: "workbench_preview"}
_DEFAULT_PAGES = {18765: "多轮记忆", 18766: "任务恢复"}
_WORKBENCH = {18767: "设备核验"}
_LIVE = {18770: "本机 BGE"}
_QWEN = {18771: "本机 Qwen 联合核验"}
_DISPLAY = {18772: "本机双屏刷新率核验"}
_MANUAL = {18773: "本机手册原文核验"}
_SESSION = {18776: "双频手册会话核验"}
_CATALOG_SESSION = {18777: "双屏目录会话核验"}
_PAIRED_DISPLAY = {18778: "双屏扩展坞对比"}
_B1_LAB = {18780: "双屏会话实验室"}
_MODEL_PORTS = _LIVE.keys() | _QWEN.keys() | _DISPLAY.keys() | _MANUAL.keys()
_HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)


def environment(port):
    names = ("SYSTEMROOT", "WINDIR", "PATH", "PATHEXT", "COMSPEC", "TEMP", "TMP",
             "LOCALAPPDATA", "APPDATA", "USERPROFILE", "PROGRAMDATA", "PROGRAMFILES")
    env = {k: os.environ[k] for k in names if k in os.environ}
    env.update(PYTHON_DOTENV_DISABLED="1", PYTHONDONTWRITEBYTECODE="1", PYTHONNOUSERSITE="1",
               PYTHONUTF8="1", HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
               LANGSMITH_TRACING="false", LANGCHAIN_TRACING_V2="false", LANGCHAIN_TRACING="false",
               RAGAS_DO_NOT_TRACK="true", DO_NOT_TRACK="1", PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
    if port in _MODEL_PORTS:
        env["TRANSFORMERS_OFFLINE"] = "1"
    if port == 18766:
        env["PYTHONPATH"] = str(LOCAL / "sqlite")
    return env


def launch(port, python, *, check, inspect, start, probe, sleep):
    """状态不明确时不接管。首次启动后只等候一次，不循环派生子进程。"""
    if type(port) is not int or port not in (PORTS.keys() | _MODEL_PORTS | _SESSION.keys() | _CATALOG_SESSION.keys()
                                               | _PAIRED_DISPLAY.keys() | _B1_LAB.keys()):
        return "blocked"
    status = inspect(port, ROOT, python)
    process = None
    if status == "free" and not check:
        env = environment(port)
        if port == 18766 and not probe(python, env):
            return "missing_plugin"
        if port in _MODEL_PORTS:
            if __package__:
                from .bge_probe import check_models
                from .workbench_catalog import display_arguments, live_arguments, manual_arguments, qwen_arguments
            else:
                from bge_probe import check_models
                from workbench_catalog import display_arguments, live_arguments, manual_arguments, qwen_arguments
            arguments, failure, lock = {
                18770: (live_arguments, "missing_models", None),
                18771: (qwen_arguments, "missing_qwen", "qwen-service.lock"),
                18772: (display_arguments, "missing_display", "scoped-service.lock"),
                18773: (manual_arguments, "missing_display", "manual-service.lock"),
            }[port]
            try:
                args = arguments(ROOT, validate=check_models)
            except (ValueError, OSError):
                return failure
            if lock:
                # 前一次启动器可能已退出，而服务仍在预热。只探测，释放后由宿主接管。
                with single_start(LOCAL / lock) as free:
                    if not free:
                        return "starting"
            print("正在预编码手册并预热本机模型，请稍候。", flush=True)
        elif port in _CATALOG_SESSION or port in _PAIRED_DISPLAY or port in _B1_LAB:
            module = {18777: "catalog_session_preview", 18778: "paired_display_preview",
                      18780: "b1_lab_preview"}[port]
            args = ["-B", "-X", "utf8", "-m", "knowledge.test.query." + module]
        elif port in _SESSION:
            if __package__:
                from .session_manual_page import ARGUMENTS
            else:
                from session_manual_page import ARGUMENTS
            args = ARGUMENTS
        else:
            args = ["-B", "-m", "knowledge.test.query." + PORTS[port],
                    "--port", str(port), "--lifetime", "86400"]
        process = start([str(python), *args],
                        env=env, cwd=ROOT, creationflags=_HIDDEN, stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    elif check or status != "starting":
        return status
    # 预编码及预热完成前端口仍空闲，本机模型只派生一次。
    seconds = 360 if port in _MODEL_PORTS else 45
    deadline = time.monotonic() + seconds
    for _ in range(seconds * 4):
        if time.monotonic() >= deadline:
            break
        if process is not None and process.poll() is not None:
            return "exited"
        sleep(.25)
        status = inspect(port, ROOT, python)
        if status != "starting" and (status != "free" or process is None):
            return status
    return "timeout"


def choose_python(root):
    config = root / "knowledge/temp_data/preview/python.txt"
    python = (Path(config.read_text(encoding="utf8").strip()) if config.exists()
              else root / "knowledge/.venv/Scripts/python.exe")
    return _validate_python(python)


def session_python(root):
    config = root / "knowledge/temp_data/preview/session-python.txt"
    if not config.exists():
        return choose_python(root)
    return _validate_python(Path(config.read_text(encoding="utf-8-sig").strip()))


def _validate_python(python):
    if (not python.is_absolute() or python.drive.startswith("\\")
            or python.name.lower() != "python.exe" or not python.is_file()):
        raise ValueError("runtime_unavailable")
    return python


def sqlite_ok(python, env):
    """使用与宿主一致的 Python 和插件路径，执行真实内存建表，不写入用户库。"""
    if env.get("PYTHONPATH") != str(LOCAL / "sqlite"):
        return False
    script = """
import os
import sys
from importlib import import_module
from importlib.metadata import distribution
from importlib.util import find_spec
from pathlib import Path
from sysconfig import get_path

# -I 禁止从继承路径自动加载模块。只将本次指定的目录放在基础库前。
plugin = Path(os.environ["PYTHONPATH"])
base = Path(get_path("purelib")).resolve(strict=True)
if plugin.resolve(strict=True) != plugin or plugin == base:
    raise SystemExit(1)
sys.path.insert(0, str(plugin))
modules = {
    "langgraph": (base, "langgraph.graph"),
    "langgraph-checkpoint": (base, "langgraph.checkpoint.base"),
    "langgraph-checkpoint-sqlite": (plugin, "langgraph.checkpoint.sqlite"),
    "aiosqlite": (plugin, "aiosqlite"),
    "sqlite-vec": (plugin, "sqlite_vec"),
}
requirements = Path("knowledge/test/recovery/requirements.txt").read_text(encoding="utf8")
pins = dict(line.split("==") for line in requirements.splitlines() if line and not line.startswith("#"))
if pins.keys() != modules.keys():
    raise SystemExit(1)

# 两层共享命名空间没有 __file__。先核对搜索范围，再检查各实际子包。
for name in ("langgraph", "langgraph.checkpoint"):
    spec = find_spec(name)
    expected = {root.joinpath(*name.split(".")) for root in (base, plugin)}
    paths = {Path(p).resolve(strict=True) for p in spec.submodule_search_locations}
    if spec.origin is not None or paths != expected:
        raise SystemExit(1)
entries = {}
for name, (root, module) in modules.items():
    dist = distribution(name)
    if (dist.name.lower().replace("_", "-") != name or dist.version != pins[name]
            or Path(dist.locate_file("")).resolve(strict=True) != root):
        raise SystemExit(1)
    entry = module.replace(".", "/") + "/__init__.py"
    metadata = name.replace("-", "_") + "-" + pins[name] + ".dist-info/METADATA"
    files = {str(f) for f in dist.files or ()}
    for relative in (entry, metadata):
        if relative not in files or (root / relative).resolve(strict=True) != root / relative:
            raise SystemExit(1)
    entries[module] = root / entry
    if Path(find_spec(module).origin).resolve(strict=True) != entries[module]:
        raise SystemExit(1)
for module, expected in entries.items():
    if Path(import_module(module).__file__).resolve(strict=True) != expected:
        raise SystemExit(1)

from langgraph.checkpoint.sqlite import SqliteSaver
with SqliteSaver.from_conn_string(":memory:") as saver:
    saver.setup()
"""
    try:
        result = subprocess.run([str(python), "-I", "-B", "-X", "utf8", "-c", script],
                                cwd=ROOT, env=env, timeout=15, creationflags=_HIDDEN,
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


@contextmanager
def single_start(path):
    import msvcrt

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as handle:
        handle.seek(0)
        try:
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            yield False
            return
        try:
            yield True
        finally:
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)


_MESSAGES = {
    "not_listening": "尚未监听，可能仍在预热。可稍后再检查。",
    "free": "尚未启动", "starting": "仍在加载", "blocked": "端口占用或页面不匹配，已保留原服务",
    "timeout": "启动等待超时，可稍后再试", "exited": "未能启动，请检查本机环境",
    "missing_models": "请核对本机 bge.txt 目录与两套模型文件。",
    "missing_display": "请核对本机 bge.txt、lite.txt 目录和双频工作台依赖。",
    "missing_qwen": "请核对本机 bge.txt、qwen.txt、lite.txt 目录与模型、插件文件。",
    "missing_plugin": "恢复插件未就绪，多轮页可独立使用", "error": "无法确认本机服务",
}


def deliver(mode, *, inspect, opener, acquire, workbench=False, live=False, qwen=False, display=False,
            manual=False, session_manual=False, catalog_session=False, paired_display=False, b1_lab=False):
    python = Path(sys.executable)
    check = mode == "check"
    with nullcontext(True) if check else acquire() as acquired:
        if not acquired:
            print("已在启动，请稍后重试。")
            return 1
        failed = False
        pages = (_B1_LAB if b1_lab else _PAIRED_DISPLAY if paired_display else _CATALOG_SESSION if catalog_session
                 else _SESSION if session_manual
                 else _MANUAL if manual else _DISPLAY if display
                 else _QWEN if qwen else _LIVE if live else _WORKBENCH if workbench else _DEFAULT_PAGES)
        for port, name in pages.items():
            try:
                status = launch(port, python, check=check, inspect=inspect,
                                start=subprocess.Popen, probe=sqlite_ok, sleep=time.sleep)
                if status == "ready" and mode == "open":
                    status = inspect(port, ROOT, python)
            except Exception:
                status = "error"
            if port in _MODEL_PORTS and status == "free":
                status = "not_listening"
            if status != "ready":
                print(name, _MESSAGES.get(status, _MESSAGES["error"]))
                failed = True
                continue
            url = f"http://127.0.0.1:{port}/front/chat.html"
            print(name, url, flush=True)
            if mode == "open":
                try:
                    opener(url)
                except OSError:
                    print("无法打开默认浏览器，可使用上面的本机链接。")
                    failed = True
        return int(failed)


def main():
    import argparse

    parser = argparse.ArgumentParser(description="掌柜智库 · 本机合成体验", allow_abbrev=False)
    page = parser.add_mutually_exclusive_group()
    page.add_argument("--workbench", action="store_true", help="仅启动或检查单轮设备核验工作台")
    page.add_argument("--live-bge", action="store_true", help="仅启动或检查本机 BGE 工作台")
    page.add_argument("--live-qwen", action="store_true", help="仅启动或检查本机 Qwen 联合工作台")
    page.add_argument("--b1-lab", action="store_true", help="仅启动或检查双屏会话实验室")
    page.add_argument("--paired-display", action="store_true", help="仅启动或检查双屏扩展坞对比页")
    page.add_argument("--catalog-session", action="store_true", help="仅启动或检查双屏目录会话页")
    page.add_argument("--session-manual", action="store_true", help="仅启动或检查合成双频手册会话页")
    page.add_argument("--live-manual", action="store_true", help="仅启动或检查手册原文核验页")
    page.add_argument("--live-display", action="store_true", help="仅启动或检查双频工作台")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true")
    group.add_argument("--no-open", action="store_true")
    opts = parser.parse_args()
    use_session = opts.session_manual or opts.catalog_session or opts.paired_display or opts.b1_lab
    python = session_python(ROOT) if use_session else choose_python(ROOT)
    if python != Path(sys.executable):
        if os.environ.get("SHOPKEEPER_PREVIEW_CHILD") == "1":
            print("本机解释器不匹配，已停止重复启动。")
            return 1
        child = environment(18765)
        child["SHOPKEEPER_PREVIEW_CHILD"] = "1"
        return subprocess.run([str(python), "-I", "-B", "-X", "utf8", str(Path(__file__).resolve()),
                               *sys.argv[1:]], cwd=ROOT, env=child).returncode
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from preview_owner import inspect_preview

    mode = "check" if opts.check else "no-open" if opts.no_open else "open"
    lock = ("start-b1-lab.lock" if opts.b1_lab else "start-paired-display.lock" if opts.paired_display
            else "start-catalog-session.lock" if opts.catalog_session
            else "start-session.lock" if opts.session_manual else "start-manual.lock" if opts.live_manual
            else "start-display.lock" if opts.live_display
            else "start-qwen.lock" if opts.live_qwen
            else "start-bge.lock" if opts.live_bge else "start.lock")
    return deliver(mode, workbench=opts.workbench, live=opts.live_bge, qwen=opts.live_qwen,
                   display=opts.live_display, manual=opts.live_manual, session_manual=opts.session_manual,
                   catalog_session=opts.catalog_session, paired_display=opts.paired_display, b1_lab=opts.b1_lab,
                   inspect=inspect_preview, opener=os.startfile, acquire=lambda: single_start(LOCAL / lock))


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:
        print("请检查本机 Python 环境及预览依赖。未修改任何已运行服务。")
        raise SystemExit(1)
