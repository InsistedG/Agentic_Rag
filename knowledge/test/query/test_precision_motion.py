"""SC-570 · 两个互斥断言是否在谈同一件事。"""
import pytest

from knowledge.services.precision_scope import motion_gap


@pytest.mark.parametrize("asked,described", [
    ("录音", "录像"), ("录像", "录音"), ("视频录制", "音频录制"), ("录制声音", "录制视频"),
    ("上传文件", "下载文件"), ("下载文件", "上传文件"),
    ("蓝牙音频输入", "蓝牙音频输出"), ("图像输出", "图像输入"),
])
@pytest.mark.parametrize("pattern", ["可以{}。", "不可以{}。", "允许{}。禁止{}。"])
def test_unrelated_action_pair(asked, described, pattern):
    """TEST-570 / SC-570 · 与所问功能不同的正反证不能构成当前问题的冲突。"""
    lines = tuple(t + "。" for t in pattern.format(described, described).split("。") if t)
    assert motion_gap(f"手册支持{asked}吗？", lines) == "action"


@pytest.mark.parametrize("q,t", [
    ("可以启动循环录音吗？", "不能启动循环录像。"),
    ("能否录制声音？", "支持录制视频。"),
    ("图像输入端子在机身哪一侧？", "图像输出端子位于机身右侧。"),
    ("可以下载附件吗？", "允许上传附件。"),
])
def test_unrelated_positive_or_negative(q,t):
    assert motion_gap(q, (t,)) == "action"


@pytest.mark.parametrize("q,t", [
    ("能否从移动硬盘读取附件？", "允许向移动硬盘复制附件。"),
    ("能否从移动硬盘读取附件？", "禁止向移动硬盘复制附件。"),
    ("是否可以把照片写入存储卡？", "允许从存储卡读取照片。"),
    ("允许从U盘导入文件吗？", "支持导出文件到U盘。"),
    ("可以往硬盘复制资料吗？", "从硬盘拷贝文件需要授权。"),
    ("可以从相机导出吗？", "可向相机写入数据。"),
    ("可以把资料传到电脑上吗？", "可从电脑传输资料。"),
])
def test_direction_binds_to_same_endpoint(q, t):
    assert motion_gap(q, (t,)) == "direction"


def test_apparent_conflict_not_about_reading():
    lines = ("允许向移动硬盘复制附件。", "禁止向移动硬盘复制附件。")
    assert motion_gap("能否从移动硬盘读取附件？", lines) == "direction"
    assert motion_gap("附件可以复制到移动硬盘里吗？", lines) is None
    assert motion_gap("从移动硬盘读取附件和向移动硬盘写入附件分别有什么限制？", lines) is None


@pytest.mark.parametrize("q,lines", [
    ("支持录音吗？", ("支持录音。", "不支持录音。")),
    ("如何上传文件？", ("允许上传。", "禁止上传。")),
    ("可以下载图片吗？", ("禁止上传图片。", "允许下载图片。")),
    ("能从移动硬盘读取数据吗？", ("可以从移动硬盘复制到电脑。",)),
    ("支持录音吗？", ("可以同时录音录像。",)),
    ("可以同时录音和录像吗？", ("单独录音不受影响。",)),
    ("播放录音文件吗？", ("录像功能受限。",)),
    ("支持录音吗？", ("无法播放录像文件。",)),
    ("可以从硬盘往相机拷照片吗？", ("备份模式下只允许从相机向硬盘复制照片。",)),
    ("可以从移动硬盘读取附件吗？", ("向相机复制附件时须开机。",)),
    ("可以从硬盘读取附件吗？", ("向移动硬盘复制附件时，主机必须接通电源。",)),
    ("支持向电脑传输吗？", ("可以从相机传到电脑。",)),
    ("可以向存储卡复制文件吗？", ("从存储卡读取后可写入存储卡。",)),
    ("可以向U盘导出文件吗？", ("无法读取主机数据。",)),
    ("录音是否可以上传？", ("允许下载录音。", "允许上传录音。")),
    ("可以从电脑导入附件吗？", ("可接入电脑。",)),
    ("支持图像输入吗？", ("带有图像输入和图像输出。",)),
    ("可以下载资料吗？", ()),
])
def test_do_not_erase_relevant_conflicts_or_infer_other_scope(q,lines):
    assert motion_gap(q, lines) is None
