"""核验身份与写入来源后才触达存储。"""
import re
from time import time

from .contracts import Access, Source, Target, qualifies
from .provider import Provider, Receipt


class MemoryManager:
    def __init__(self, provider: Provider, *, clock=time, ttl=3600, pending_ttl=300):
        for length, maximum in ((ttl, 86400), (pending_ttl, 300)):
            if type(length) is not int or not 1 <= length <= maximum:
                raise ValueError("invalid_memory_ttl")
        self.provider, self.clock = provider, clock
        self.ttl, self.pending_ttl = ttl, pending_ttl

    def read(self, access, *, layer="session"):
        if not isinstance(access, Access):
            raise PermissionError("invalid_access")
        with access.guard(layer) as scope:
            return self.provider.read(scope, int(self.clock()))

    def suspend(self, scope):
        """本机发生故障后禁止回退到已被用户切走的旧配置。"""
        self.provider.suspend(scope)

    def claim(self, access, key, *, layer="session"):
        if not isinstance(access, Access):
            raise PermissionError("invalid_access")
        if not isinstance(key, str) or not re.fullmatch("[0-9a-f]{64}", key):
            raise ValueError("invalid_turn_key")
        with access.guard(layer) as scope:
            return self.provider.claim(scope, key)

    def forget(self, access, expected, key, *, layer="session"):
        check_version(expected)
        if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", key):
            raise ValueError("invalid_forget_key")
        if not isinstance(access, Access):
            raise PermissionError("invalid_access")
        with access.guard(layer) as scope:
            return self.provider.forget(scope, expected, key)

    def write(self, access, expected, source, target, result, *, explicit, layer="session"):
        check_version(expected)
        if not isinstance(source, Source) or not isinstance(target, Target):
            raise ValueError("invalid_memory")
        source = Source.model_validate(source.model_dump())
        target = Target.model_validate(target)
        if not isinstance(access, Access):
            raise PermissionError("invalid_access")
        with access.guard(layer) as scope:
            if not qualifies(target, result, explicit=explicit, layer=layer):
                return Receipt("rejected", expected)
            ttl = min(self.pending_ttl, self.ttl) if target.is_pending else self.ttl
            return self.provider.write(scope, expected, source, target, int(self.clock()), ttl)


def check_version(value):
    if type(value) is not int or not 0 <= value < 2 ** 63 - 1:
        raise ValueError("invalid_memory_version")
