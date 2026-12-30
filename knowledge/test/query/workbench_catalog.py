"""本机工作台的启动参数与公开目录。检查进程只导入标准库，不加载模型。"""
import json
from pathlib import Path


INTERFACES = ("A1", "B2", "C1", "T1")
LAYOUTS = (*(("H1", f"D{i}", "S1", "S2") for i in range(1, 6)), ("H1", "D2", "S5", "S6"))
LIVE_INTERFACES = ("A1", "B2")
LIVE_LAYOUTS = tuple(("H1", d, "S1", "S2") for d in ("D1", "D2", "D3", "D5"))


def _local_directory(root, filename):
    """只信任本工作树指定的一行本机目录，不接受附加启动选项。"""
    config = root / "knowledge/temp_data/preview" / filename
    lines = config.read_text(encoding="utf-8-sig").splitlines()
    if len(lines) != 1:
        raise ValueError("invalid_model_config")
    models = Path(lines[0])
    if not models.is_absolute() or models.drive.startswith("\\") or lines[0].startswith("//"):
        raise ValueError("invalid_model_directory")
    if models.drive:
        from ctypes import windll
        # Windows 的网络映射一样有盘符。仅允许可移动、本地固定、光盘或内存盘。
        if windll.kernel32.GetDriveTypeW(models.anchor) not in (2, 3, 5, 6):
            raise ValueError("invalid_model_drive")
    if not models.is_dir():
        raise ValueError("invalid_model_directory")
    return models


def live_arguments(root, *, validate=None):
    models = _local_directory(root, "bge.txt")
    if validate is not None:
        validate(models)
    return ["-I", "-B", "-X", "utf8", "knowledge/test/query/bge_live_preview.py",
            str(models), "--lifetime", "28800"]


def qwen_arguments(root, *, validate=None):
    """组装与复用共用同一命令。启动前只核对文件存在性，完整指纹由宿主校验。"""
    bge, qwen, packages = (_local_directory(root, f"{key}.txt") for key in ("bge", "qwen", "lite"))
    if any(path.resolve(strict=True) != path for path in (bge, qwen, packages)):
        raise ValueError("invalid_model_directory")
    if validate is not None:
        validate(bge)
        for file in (qwen / "model.safetensors", qwen / "config.json", qwen / "tokenizer.json",
                     packages / "milvus_lite/adapter/grpc/server.py", packages / "faiss/__init__.py"):
            if not file.is_file() or not file.stat().st_size:
                raise ValueError("missing_qwen_dependency")
    return ["-I", "-B", "-X", "utf8", "knowledge/test/query/qwen_lite_preview.py", str(bge),
            "--qwen", str(qwen), "--packages", str(packages), "--lifetime", "28800"]


def display_arguments(root, *, validate=None):
    """双频宿主使用绝对脚本路径和独立 Lite 插件，无需规划模型。"""
    bge, packages = (_local_directory(root, f"{key}.txt") for key in ("bge", "lite"))
    if any(path.resolve(strict=True) != path for path in (bge, packages)):
        raise ValueError("invalid_model_directory")
    if validate is not None:
        validate(bge)
        for file in (packages / "milvus_lite/adapter/grpc/server.py", packages / "faiss/__init__.py"):
            if not file.is_file() or not file.stat().st_size:
                raise ValueError("missing_display_dependency")
    script = root / "knowledge/test/query/scoped_preview.py"
    return ["-I", "-B", "-X", "utf8", str(script), str(bge),
            "--packages", str(packages), "--lifetime", "28800"]


def manual_arguments(root, *, validate=None):
    """沿用双频目录和参数，独立锁及端口由宿主的 --manual 模式选择。"""
    args = display_arguments(root, validate=validate)
    args.insert(args.index("--lifetime"), "--manual")
    return args


def expected_page(root, *, live=False):
    template = (root / "knowledge/api/agent_workbench.html").read_text(encoding="utf-8")
    marker = "__WORKBENCH_DATA__"
    if template.count(marker) != 1:
        raise ValueError("invalid_workbench_template")
    if live:
        data = json.dumps(dict(interfaces=LIVE_INTERFACES, layouts=LIVE_LAYOUTS, simulated=True, liveBge=True))
    else:
        data = json.dumps({"interfaces": INTERFACES, "layouts": LAYOUTS, "simulated": True})
    return template.replace(marker, data.replace("<", "\\u003c")).encode("utf-8")
