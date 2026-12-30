"""显式启用的双屏条件对照题，保留原有题序。"""
from .bge_cases import cases
from .decision_samples import chain


def mode_cases():
    return {**cases(), **{f"{dock}-60": chain(dock, "1080p 60Hz") for dock in ("D1", "D2", "D3", "D5")}}
