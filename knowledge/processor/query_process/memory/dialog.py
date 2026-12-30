"""从已确认的目标解析指代，再次走完整商品核验链路。"""
from dataclasses import dataclass
from hashlib import sha256
import re
import sqlite3

from ..agent.routing import Intent, broken_b1_token, consistent_request, route
from ..agent.service import Outcome
from .contracts import Access, Source, Target, Working


@dataclass(frozen=True)
class Reply:
    outcome: Outcome
    memory: str = "off"
    inherited: bool = False
    version: int | None = None
    # 旧接法停用后其到期时间不再能从会话读出，延迟交付仍需遵守原期限。
    clarify_until: int | None = None


# 只重建已知语法中的设备和条件，不将旧问答拼进提示词。
_DEVICE = r"[A-Z0-9][A-Z0-9_-]{0,63}"
_PAIR = re.compile(
    rf"({_DEVICE})(?:通过|经)(扩展坞|{_DEVICE})同时(?:连接|接)({_DEVICE})和({_DEVICE})"
    r"[，,]?([1-9][0-9]{2,3})P([1-9][0-9]{1,2})HZ(?:可行吗|可以吗)?"
)
_FILL = re.compile(rf"(更正为|扩展坞是|型号是)?({_DEVICE})")
_DOCK_CHECK = re.compile(rf"(?:更正为|扩展坞是|型号是)?[ ]*({_DEVICE})[ ]*[?？]+[。]?")
_CHOICE = re.compile(
    rf"(?:(?:我?选(?:择)?|是|型号为)[ ]*({_DEVICE})|就[ ]*({_DEVICE})[ ]*吧)[ ]*([?？]*)。?"
)
_FORGET = r"忘记(?:这套)?设备"
# 只保护独立问句和否定。混有其他设备或条件的输入仍需按切题、歧义路径处理。
_KEEP = re.compile(
    rf"(?:(?:请|我)?(?:不要|不想|不用|别|先别){_FORGET}|"
    rf"{_FORGET}(?:了吗|吗|[。.!！]*[?？]))[?？。.!！]*"
)
# 本机多轮页的保留意愿与询问必须独立成句，避免吞掉新设备或其他条件。
_DEVICE_WORD = r"(?:我的?)?(?:这套)?设备"
_SPOKEN_KEEP = re.compile(
    rf"(?:(?:我|请)?(?:不要|不想|不用|别|先别)(?:忘记|忘了){_DEVICE_WORD}|"
    rf"你?(?:忘记|忘了|还?记得){_DEVICE_WORD}(?:了吗|吗|[?？]))[?？。.!！]*"
)


def _question(previous, item):
    if previous.kind == "single":
        return f"{item} 有哪些接口？"
    return (f"{previous.host} 通过 {item} 同时连接 {previous.left} 和 {previous.right}，"
            f"{previous.mode} 可行吗？")


def _spoken_choice(text, options):
    """只把当前候选中的独立答复转回短值，疑问标点交给原有试探分支。"""
    match = _CHOICE.fullmatch(text.strip().upper())
    if not match:
        return text
    item = match[1] or match[2]
    return item + match[3] if item in options else text


_CHANGE_DOCK = re.compile(
    rf"(?:(?:换成|改成|改为)|不是[ ]*({_DEVICE})[ ]*[,，][ ]*(?:而)?是)"
    rf"[ ]*({_DEVICE})[ ]*([?？]*)。?"
)


def _broken_reply(previous, text):
    """目录短答必须在原文里连续。不能由 upper 或去除空白拼装型号。"""
    if re.search(r"[\x00-\x1f\x7f-\x9f\u2028-\u202e\u2066-\u2069]", text):
        return True
    if any(not c.isascii() and c.upper().isascii() for c in text):
        return True
    if (previous.kind == "pending_mode"
            or previous.kind == "setup" and _REVISION.fullmatch(text.strip(" "))):
        return False  # 数值和单位间可以有空格，交由补充或更正语法校验。
    compact = re.sub(r"\s+", "", text).upper().rstrip("?？。")
    if not _FILL.fullmatch(compact):
        return False
    return not re.fullmatch(rf"(?:更正为|扩展坞是|型号是)?[ 　]*{_DEVICE}[ 　]*[?？。]*",
                            text.strip(" 　"), re.ASCII | re.I)


def _spoken_reply(previous, text, docks):
    """返回用于确认和试探的两份输入。助词只影响单值试探，不改写完整问句。"""
    if previous is None:
        return text, text
    trial = re.sub(r"[ ]*吗[ ]*[?？]*。?$", "？", text.strip())
    if previous.kind in ("pending", "pending_compare"):
        options = docks if previous.kind == "pending" else previous.options
        return _spoken_choice(text, options), _spoken_choice(trial, options)
    if previous.kind == "setup" and previous.item in docks:
        change = _CHANGE_DOCK.fullmatch(trial.upper())
        if change:
            old, new, question = change.groups()
            if new in docks and (not old or old == previous.item and old != new):
                corrected = "更正为 " + new + question
                return corrected, corrected
    return text, trial


def _mismatch(previous, text, intent):
    """只解释错位的单值答复，不把旧设备或模式重新引入问题。"""
    value = text.strip().upper()
    if (not previous or not previous.is_pending or route(intent).path != "clarify"
            or not (re.fullmatch(r"(?:型号是|扩展坞是|更正为)?[ ]*[A-Z][0-9]{1,3}。?", value)
                    or re.fullmatch(r"(?:刷新率[是为]|分辨率[是为])?[ ]*[0-9]{2,4}[ ]*(?:HZ|赫兹|P)。?", value)
                    or _CHOICE.fullmatch(value))):
        return intent
    label = {"pending": "扩展坞型号", "pending_compare": "对比型号",
             "pending_mode": "刷新率" if previous.mode.endswith("p") else "分辨率"}[previous.kind]
    return Intent(question=text, missing=(f"{label}。这次回复与待补项不符，已撤回旧条件，请重新发送完整问题",))


def _resolve(text, previous, resolver, *, dock_options=None):
    if broken_b1_token(text):
        return Intent(question=text, missing=("连续书写的设备型号和模式数值",)), None, False
    query = re.sub(r"\s+", "", text).upper().rstrip("?？。")
    inherited = False
    if previous and previous.kind in ("pending", "setup", "single"):
        if previous.kind != "pending" and (query == "再查一下" or (
                previous.kind == "single" and re.fullmatch(r"它(?:的|有哪些)?(?:接口|端口)", query))):
            return resolver(_question(previous, previous.item)), None, True
        fill = _FILL.fullmatch(query)
        # 目录启用时先核对角色，不能把其他商品或模式数值填成扩展坞。
        if (fill and dock_options is not None and previous.kind != "single"
                and fill[2] not in dock_options):
            fill = None
        if (fill and (previous.kind == "pending" or fill[1])
                and not (previous.kind == "single" and fill[1] == "扩展坞是")):
            if "?" in text or "？" in text:
                return Intent(question=text, missing=("本次设备型号",)), None, False
            # 待补型号时裸英文问候也能匹配设备语法，先服从既有直接路由。
            standalone = Intent(question=text)
            if route(standalone).path == "direct":
                return standalone, None, False
            text = _question(previous, fill[2])
            query = re.sub(r"\s+", "", text).upper().rstrip("?？。")
            inherited = True
    intent = resolver(text)
    pair = _PAIR.fullmatch(query)
    target = None
    if pair:
        host, dock, left, right, resolution, rate = pair.groups()
        missing = dock == "扩展坞"
        names = {host, left, right} | (set() if missing else {dock})
        if (len(names) == (3 if missing else 4) and names == set(intent.items)
                and (not missing or len(intent.missing) == 1)):
            target = Target(kind="pending" if missing else "setup", host=host,
                            item="" if missing else dock, left=left, right=right,
                            mode=f"{resolution}p {rate}Hz")
    elif (len(intent.goals) == 1 and intent.goals[0].attribute == "接口"
          and re.fullmatch(_DEVICE, intent.goals[0].item)):
        target = Target(kind="single", item=intent.goals[0].item)
    if dock_options is not None and inherited and not intent.goals:
        # 不适用于单品的更正没有形成任何可核验目标。
        return intent, None, False
    return intent, target, inherited


_REVISION = re.compile(
    r"(?:(刷新率|分辨率)[ ]*)?(?:改成|改为|换成|更正为)[ ]*"
    r"(?:([1-9][0-9]{1,2})[ ]*(?:Hz|赫兹)|([1-9][0-9]{2,3})[ ]*p)[ ]*([?？]*)。?",
    re.ASCII | re.I,
)


def _revision(previous, text, resolver, docks):
    """修改已确认接法的一个条件，不从旧回答借用资料。"""
    match = _REVISION.fullmatch(text.strip(" "))
    if not match or previous.item not in docks:
        return None
    label, rate, resolution, probe = match.groups()
    if label and label != ("刷新率" if rate else "分辨率"):
        return None
    old_resolution, old_rate = previous.mode.split()
    mode = f"{old_resolution} {rate}Hz" if rate else f"{resolution}p {old_rate}"
    expected = previous.model_copy(update={"mode": mode})
    question = _question(expected, expected.item)
    intent, target, _ = _resolve(question, None, resolver)
    if (target != expected or intent.question != question or intent.failed or intent.missing
            or intent.items != (previous.host, previous.item, previous.left, previous.right)
            or len(intent.entities) != 4 or len(intent.goals) != 4 or not consistent_request(intent)):
        return None
    if probe:
        prompt = f"新接法。原接法已停用。若条件无误，请重新发送“{question}”"
        if len(prompt) > 120:
            return None
        return Intent(question=text, missing=(prompt,)), None, True
    return intent, target, False


def _supplement(previous, text, resolver, docks):
    """只接收对应类型的一项补充，重新解析完整问题。问号只澄清，不执行取证。"""
    if previous and previous.kind == "setup":
        return _revision(previous, text, resolver, docks)
    if not previous or previous.kind not in ("pending_compare", "pending_mode"):
        return None
    value = text.strip().upper()
    if previous.kind == "pending_compare":
        match = re.fullmatch(r"(?:型号是[ ]*)?([A-Z0-9_-]+)[ ]*([?？]*)。?", value)
        if not match or match[1] not in previous.options:
            return None
        label, choice = "对比型号", match[1]
        probe = match[2]
        question = f"对比 {previous.item} 和 {choice} 的接口"
        items = (previous.item, choice)
    else:
        needs_rate = previous.mode.endswith("p")
        pattern = (r"(?:刷新率[是为][ ]*)?([1-9][0-9]{1,2})[ ]*(?:HZ|赫兹)" if needs_rate
                   else r"(?:分辨率[是为][ ]*)?([1-9][0-9]{2,3})[ ]*P")
        match = re.fullmatch(pattern + r"[ ]*([?？]*)。?", value)
        if not match:
            return None
        probe = match[2]
        if needs_rate:
            label, choice = "刷新率", match[1] + "Hz"
            mode = f"{previous.mode} {choice}"
        else:
            label, choice = "目标分辨率", match[1] + "p"
            mode = f"{choice} {previous.mode}"
        question = (f"{previous.host} 通过 {previous.item} 同时连接 {previous.left} 和 "
                    f"{previous.right}，{mode} 可行吗？")
        items = (previous.host, previous.item, previous.left, previous.right)
    intent, target, _ = _resolve(question, None, resolver)
    if (intent.question != question or intent.failed or intent.missing or intent.items != items
            or len(intent.goals) != len(items) or not consistent_request(intent)):
        return None
    if probe:
        prompt = f"{label}。如果是 {choice}，请直接回复“{choice}”，无需加问号"
        return Intent(question=text, missing=(prompt,)), None, True
    return intent, target, False


class Dialog:
    def __init__(self, manager, resolver, *, dock_options=(), pending_target=None, strict_replies=False):
        self.strict_replies = strict_replies is True
        self.pending_target = pending_target
        self.dock_options = frozenset(dock_options)
        self.manager, self.resolver = manager, resolver

    def _dock_check(self, previous, text):
        """仅在受信任的本地目录中生成澄清，试探本身没有事实目标。"""
        if not self.dock_options or not previous or previous.kind not in ("pending", "setup"):
            return None
        match = _DOCK_CHECK.fullmatch(text.strip().upper())
        if not match or match[1] not in self.dock_options:
            return None
        dock = match[1]
        question = _question(previous, dock)
        resolved = self.resolver(question)
        if (resolved.failed or resolved.missing or len(resolved.goals) != 4
                or resolved.items != (previous.host, dock, previous.left, previous.right)
                or not consistent_request(resolved) or resolved.question != question):
            return None
        if previous.kind == "pending":
            prompt = f"扩展坞型号。如果是 {dock}，请直接回复“{dock}”，无需加问号"
        else:
            prompt = f"新接法。原接法已停用。若条件无误，请重新发送“{question}”"
        return Intent(question=text, missing=(prompt,)) if len(prompt) <= 120 else None

    @staticmethod
    def _failed(status):
        return Reply(Outcome("failed", "会话已变化或记忆暂时不可用，请重试。", status), status)

    def respond(self, access, source, text, service, *, layer="session"):
        if self.manager is None:
            return Reply(service.respond(self.resolver(text)))
        if not isinstance(access, Access):
            raise PermissionError("invalid_access")
        if not isinstance(source, Source):
            raise ValueError("invalid_source")
        source = Source.model_validate(source.model_dump())
        with access.guard(layer) as scope:
            service.run.check()
        with Working(access.pin(scope)) as working:
            return self._turn(working, scope, source, text, service)

    def _turn(self, working, scope, source, text, service):
        access, layer = working.access, scope.layer
        key = sha256(source.model_dump_json().encode()).hexdigest()
        forget = re.fullmatch(_FORGET + r"[。.!！]?", text.strip()) is not None
        result, inherited, in_service = None, False, False
        probe = False
        try:
            if not self.manager.claim(access, key, layer=layer):
                return self._failed("conflict")
            previous = self.manager.read(access, layer=layer)
            working.value = previous.target
            if forget:
                receipt = self.manager.forget(access, previous.version, key, layer=layer)
                if receipt.status == "pending":
                    return Reply(Outcome("pending", "设备已停止使用，旧记录仍待清理。", "forget"),
                                 "pending", version=receipt.version)
                if receipt.status != "forgotten":
                    return self._failed("conflict")
                return Reply(Outcome("forgotten", "已忘记这套设备。", "forget"),
                             receipt.status, version=receipt.version)

            enabled = layer == "session" and self.pending_target is not None
            trial = text
            if enabled and self.strict_replies and working.value and _broken_reply(working.value, text):
                working.value = None  # 仍按独立问题解析，禁止沿用上轮条件。
            if enabled:
                text, trial = _spoken_reply(working.value, text, self.dock_options)
            filled = (_supplement(working.value, trial, self.resolver, self.dock_options)
                      if enabled else None)
            dock_check = self._dock_check(working.value, trial) if layer == "session" else None
            if filled is not None:
                intent, target, probe = filled
                inherited, unchanged = not probe, probe and working.value.is_pending
            elif dock_check is not None:
                intent, target, probe = dock_check, None, True
                unchanged = working.value.kind == "pending"
            elif _KEEP.fullmatch(text.strip()) or (enabled and _SPOKEN_KEEP.fullmatch(text.strip())):
                if enabled:
                    # 只陈述这条消息的效果，不披露有无目标，也不承诺延长保存期限。
                    result = Outcome("clarify", "本次未更改设备记忆。可在“当前设备”查看，如需撤回请单独发送“忘记设备”。",
                                     "keep")
                else:
                    intent = Intent(question=text, missing=("是否要撤回设备。如需撤回，请单独发送“忘记设备”",))
                target, unchanged = None, True
            else:
                intent, target, inherited = _resolve(text, working.value, self.resolver,
                                                     dock_options=self.dock_options if enabled else None)
                if enabled and target is None and not inherited:
                    target = self.pending_target(intent)
                    if target is None:
                        intent = _mismatch(working.value, text, intent)
                unchanged = route(intent).path == "direct" or bool(inherited and target is None and intent.goals)
            version = previous.version
            if not unchanged:
                # 先撤销再取证。每一轮使用独立事件，重放不得越过新的确认。
                reset = self.manager.forget(access, version, "change:" + key, layer=layer)
                if reset.status != "forgotten":
                    return self._failed(reset.status)
                version = reset.version

            in_service = True
            if result is None:
                result = service.respond(intent)
            service.run.check()
            in_service = False
            with access.guard(layer) as fresh:
                # 先观察存储中的过期水位，避免只拦截这次响应、回拨后再次沿用。
                current = self.manager.read(access, layer=layer)
                # 过期或撤销属于运行自身，不能落入下方存储异常的降级分支。
                in_service = True
                service.run.check()
                in_service = False
                if (fresh != scope or current.version != version or
                        ((probe or (inherited and not unchanged))
                         and self.manager.clock() >= previous.expires)):
                    return self._failed("conflict")
                if unchanged or not target:
                    return Reply(result, "unchanged" if unchanged else "forgotten", inherited, version,
                                 clarify_until=previous.expires if probe or filled is not None else None)
                saved = self.manager.write(access, version, source, target, result,
                                           explicit=True, layer=layer)
                if saved.status not in ("written", "rejected"):
                    return self._failed(saved.status)
                # 未形成已确认配置时，流式交付仍受消费前的短期限约束。
                until = previous.expires if filled is not None and saved.status == "rejected" else None
                return Reply(result, saved.status, inherited, saved.version, clarify_until=until)
        except (sqlite3.Error, TimeoutError, ConnectionError):
            if in_service:
                raise
            self.manager.suspend(scope)
            # 禁止失败后重试已开始的工具调用。仅独立问题可以走无记忆路径。
            if forget or inherited or probe:
                return self._failed("unavailable")
            service.run.check()
            if result is None:
                result = service.respond(self.resolver(text))
            with access.guard(layer) as fresh:
                if scope != fresh:
                    return self._failed("conflict")
            return Reply(result, "unavailable")
