"""单轮候选的受信型号与角色目录。接法只限定检索范围，不能代替手册证据。"""
from dataclasses import dataclass
import re

from .routing import (
    CATALOG_MODEL as _MODEL, DISPLAY_ATTRIBUTES, Entity, Goal, Intent, consistent_request,
    display_parts, interface_items, route,
)


CATALOG_FALLBACK = "目录内的型号与完整查询条件"
DISPLAY_MISSING = ("扩展坞型号", "目标分辨率", "刷新率")

_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028-\u202e\u2066-\u2069]")


def _valid_names(names):
    return (type(names) is tuple
            and all(type(name) is str and re.fullmatch(_MODEL, name) for name in names)
            and len(set(names)) == len(names))


@dataclass(frozen=True, slots=True)
class B1Catalog:
    interfaces: tuple[str, ...] = ()
    layouts: tuple[tuple[str, str, str, str], ...] = ()

    def __post_init__(self):
        if (not _valid_names(self.interfaces) or type(self.layouts) is not tuple
                or not (self.interfaces or self.layouts)
                or any(not _valid_names(layout) or len(layout) != 4 for layout in self.layouts)
                or len(set(self.layouts)) != len(self.layouts)):
            raise ValueError("invalid_catalog")

    def display_options(self, question: str, choices: tuple[Intent, ...]) -> tuple[Intent, ...]:
        """只缩小宿主提供的完整意图范围。单个可选值也须由调用方确认。"""
        if CATALOG_FALLBACK in self.resolve(question).missing:
            return ()
        parts = display_parts(question)
        if not parts:
            return ()
        (host, dock, left, right), resolution, rate = parts
        matches = []
        for candidate in choices:
            if (not candidate.conditions or not candidate.goals or candidate.missing
                    or self.resolve(candidate.question) != candidate):
                continue
            h, d, l, r = candidate.items
            mode, hz = candidate.conditions[1].split()
            if ((h, l, r) == (host, left, right) and dock in ("扩展坞", d)
                    and (not resolution or mode == resolution + "p")
                    and (not rate or hz == rate + "Hz")):
                matches.append(candidate)
        return tuple(matches)

    def resolve(self, question: str) -> Intent:
        if type(question) is not str or not 1 <= len(question) <= 2000 or not question.strip():
            raise ValueError("invalid_question")
        unknown = Intent(question=question, missing=(CATALOG_FALLBACK,))
        if _CONTROL.search(question):
            return unknown
        standalone = Intent(question=question)
        if route(standalone).path == "direct":
            return standalone

        if items := interface_items(question):
            if not all(item in self.interfaces for item in items):
                return unknown
            mode = ""
            attributes = ("接口",) * len(items)
        elif parts := display_parts(question):
            items, resolution, rate = parts
            host, dock, left, right = items
            if dock == "扩展坞":
                if not any((h, l, r) == (host, left, right) for h, _, l, r in self.layouts):
                    return unknown
            elif items not in self.layouts:
                return unknown
            absent = (dock == "扩展坞", not resolution, not rate)
            if any(absent):
                missing = tuple(name for name, flag in zip(DISPLAY_MISSING, absent, strict=True) if flag)
                return Intent(question=question, missing=missing)
            mode = f"{resolution}p {rate}Hz"
            attributes = DISPLAY_ATTRIBUTES
        else:
            return unknown

        intent = Intent(
            question=question,
            entities=tuple(Entity(mention=item, name=item, role="accessory" if mode and i == 2 else "product")
                           for i, item in enumerate(items, 1)),
            conditions=("同时", mode) if mode else (),
            goals=tuple(Goal(key=f"g{i}", item=item, attribute=attribute, condition=mode)
                        for i, (item, attribute) in enumerate(zip(items, attributes, strict=True), 1)),
        )
        return intent if consistent_request(intent) else unknown
