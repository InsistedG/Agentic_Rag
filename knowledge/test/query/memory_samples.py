"""本机记忆对照。提供独立单轮查询和本机资料目录。"""
import re
from typing import NamedTuple

from knowledge.processor.query_process.agent.catalog import B1Catalog
from knowledge.processor.query_process.agent.routing import (
    DISPLAY_ATTRIBUTES, INTERFACE_PREDICATE, Entity, Goal, Intent, broken_b1_token, display_parts,
)
from knowledge.processor.query_process.agent.service import DecisionService
from knowledge.processor.query_process.memory.contracts import Target
from knowledge.processor.query_process.memory.dialog import Dialog
from .agent_samples import SamplePlanner
from .decision_samples import DOCK_OPTIONS, chapters, resolve_decision


_INTERFACES = B1Catalog(interfaces=("A1", "B1", "B2", "C1", "T1"))
_SERIES = re.compile(
    r"(?:请问|对比)? ?(?:A1 ?[和与、] ?B ?系列|B ?系列 ?[和与、] ?A1) ?"
    + INTERFACE_PREDICATE, re.ASCII | re.I,
)


def preview_chapters(name, channel):
    """仅多轮页增加两份手册，其他设备沿用单轮目录。"""
    if name == "S5":
        return ["S5 在 1080p 75Hz 下支持 VGA 输入。"] if channel == "hyde" else []
    if name == "S6":
        return ["S6 在 1080p 75Hz 下支持 HDMI 输入。"] if channel == "kg" else []
    return chapters(name, channel)


class _Display(NamedTuple):
    dock: str
    left: str
    right: str
    mode: str

    @property
    def question(self):
        return f"H1 通过 {self.dock} 同时连接 {self.left} 和 {self.right}，{self.mode} 可行吗？"

    @property
    def missing_parameter(self):
        if " " in self.mode:
            return None
        return "刷新率" if self.mode.endswith("p") else "目标分辨率"


def _display(text):
    """只接受成对的两组屏幕及至多一个缺项，首问、补充和更正共用此语法。"""
    parts = display_parts(text)
    if not parts:
        return None
    (host, dock, left, right), resolution, rate = parts
    if host != "H1" or (left, right) not in {("S1", "S2"), ("S5", "S6")}:
        return None
    if dock != "扩展坞" and dock not in DOCK_OPTIONS:
        return None
    if not (resolution or rate) or (dock == "扩展坞" and not (resolution and rate)):
        return None
    mode = " ".join(value + unit for value, unit in ((resolution, "p"), (rate, "Hz")) if value)
    return _Display(dock, left, right, mode)


def _series_question(text):
    return _SERIES.fullmatch(re.sub(r"[ \u3000]+", " ", text).strip(" "))


def _interface_or_clarify(text):
    """只有明确的系列选择可转入待补，不能把解析失败的双屏句再交给旧解析器。"""
    if _series_question(text):
        return resolve_decision(text)
    intent = _INTERFACES.resolve(text)
    if not intent.missing:
        return intent
    if "同时" in text or "扩展坞" in text or "双屏" in text:
        # 仅识别需要哪种提示，标注残缺时也不能猜测设备角色。
        if re.search(r"S[0-9]+[ 　]*(?:[（(]|(?:VGA|HDMI)[ 　]*[）)])", text, re.ASCII | re.I):
            prompt = "双屏接法和目标模式。请核对屏幕端口，一台标注（VGA），另一台标注（HDMI）"
            return Intent(question=text, missing=(prompt,))
        return Intent(question=text, missing=("双屏接法及完整条件，请用逗号分隔屏幕型号和分辨率",))
    if "接口" in text or "端口" in text:
        names = re.findall(r"[A-Z0-9_-]+", text, re.ASCII | re.I)
        unique = {name.upper() for name in names}
        if (len(unique) == 1 and unique.issubset(_INTERFACES.interfaces)
                and (len(names) == 2 or re.search(r"对比|区别|不同|分别|各", text))):
            return Intent(question=text, missing=("要对比的另一款型号，请把两个型号和接口问题一起发来",))
    return intent


def resolve_preview(text):
    """仅为原问能够完整解释的设备组合绑定条件与角色。"""
    pair = _display(text)
    if not pair:
        return _interface_or_clarify(text)
    names = ("H1", pair.dock, pair.left, pair.right)
    entities = tuple(Entity(mention=n, name=n, role="accessory" if n == pair.dock else "product")
                     for n in names if n != "扩展坞")
    if pair.dock == "扩展坞":
        return Intent(question=pair.question, entities=entities, missing=("扩展坞型号",),
                      conditions=("同时", pair.mode))
    if pair.missing_parameter:
        return Intent(question=pair.question, entities=entities, missing=(pair.missing_parameter,),
                      conditions=("同时", pair.mode.upper()))
    goals = tuple(Goal(key=f"g{i}", item=n, attribute=attr, condition=pair.mode)
                  for i, (n, attr) in enumerate(zip(names, DISPLAY_ATTRIBUTES, strict=True), 1))
    return Intent(question=pair.question, entities=entities, conditions=("同时", pair.mode), goals=goals)


def _preview_pending(intent):
    """只接受目录能完整解释、恰好差一个条件的问句。不能从模糊词直接推断接法。"""
    if intent.failed or intent.goals or broken_b1_token(intent.question):
        return None
    compare = _series_question(intent.question)
    if compare and not intent.missing and not intent.conditions and intent.items == ("A1",):
        options = [e.options for e in intent.entities if e.status == "ambiguous"]
        if len(intent.entities) == 2 and options == [("B1", "B2")]:
            return Target(kind="pending_compare", item="A1", options=options[0])
    pair = _display(intent.question)
    if (pair and pair.missing_parameter and len(intent.entities) == 4
            and intent.items == ("H1", pair.dock, pair.left, pair.right)
            and intent.missing == (pair.missing_parameter,) and intent.conditions == ("同时", pair.mode.upper())):
        return Target(kind="pending_mode", host="H1", item=pair.dock, left=pair.left,
                      right=pair.right, mode=pair.mode)
    return None


def respond(manager, access, source, text, run, *, progress=None, layer="session", dock_options=(),
            followups=False, collect_origins=False, read_mode_paragraphs=False):
    enabled = followups is True and manager is not None and layer == "session"
    service = DecisionService(run, SamplePlanner(), progress=progress, collect_origins=enabled and collect_origins,
                              read_mode_paragraphs=enabled and read_mode_paragraphs)
    if enabled and (pair := _display(text)):
        text = pair.question
    dialog = Dialog(manager, resolve_preview if enabled else resolve_decision, dock_options=dock_options,
                    pending_target=_preview_pending if enabled else None)
    return dialog.respond(access, source, text, service, layer=layer)
