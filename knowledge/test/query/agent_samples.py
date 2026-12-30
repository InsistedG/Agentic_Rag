"""手工编写的虚构资料和确定性客户端。独立于标签文件，不在业务代码导入。"""
import json
import re
from collections import deque
from types import SimpleNamespace

from knowledge.processor.query_process.agent.routing import Entity, Goal, Intent
from knowledge.test.query.phase1_preview import _SAMPLES
from knowledge.test.query.phase2_fixtures import Lab

BOOKS = {
    **_SAMPLES,
    "H1": "H1 支持通过兼容扩展坞同时输出两路 1080p 75Hz 信号。",
    "D1": "D1 的 HDMI 与 VGA 不能同时输出。",
    "S1": "S1 在 VGA 输入下支持 1080p 75Hz。",
    "S2": "S2 在 HDMI 输入下支持 1080p 75Hz。",
}
KEYS = {name: 9007199254740993 + i for i, name in enumerate(BOOKS)}
DUAL = "H1 通过 D1 同时连接 S1 和 S2，1080p 75Hz 可行吗？"


def resolve(text: str) -> Intent:
    """预览仅识别样本目录，不会访问真实型号索引。"""
    names = list(dict.fromkeys(re.findall(r"(?<![A-Z0-9])[A-Z]\d{1,3}(?![A-Z0-9])", text.upper())))
    entities, goals, missing = [], [], []
    if re.search(r"B\s*系列", text, re.I):
        entities.append(Entity(mention="B系列", status="ambiguous", options=("B1", "B2")))
    if "扩展坞" in text and not any(n.startswith("D") for n in names):
        missing.append("扩展坞")
    dual = "同时" in text or "双屏" in text
    for name in names:
        known = name in BOOKS or name == "C1"
        entities.append(Entity(mention=name, name=name if known else None,
                               status="confirmed" if known else "missing"))
        if known:
            attr = {"D": "端口并用", "S": "显示模式", "H": "双路输出"}.get(name[0], "接口")
            goals.append(Goal(key=f"g{len(goals)+1}", item=name, attribute=attr,
                              condition="1080p 75Hz" if dual else ""))
    return Intent(question=text, entities=tuple(entities), missing=tuple(missing), goals=tuple(goals),
                  conditions=("同时",) if dual else ())


class SampleLab(Lab):
    def __init__(self):
        super().__init__()
        self.pairs = deque(maxlen=0)
        self.limits = deque(maxlen=0)
        self.prompts = deque(maxlen=0)

    def hybrid_search(self, **options):
        if options["collection_name"] != "chunks":
            return super().hybrid_search(**options)
        req = options["reqs"][0]
        with self.lock:
            is_hyde = self.codes.get("hypothesis") == req.data[0][0]
        self.count("hyde" if is_hyde else "embedding")
        names = re.findall(r'"([^"]+)"', req.expr)
        return [[{"entity": self.local(name), "distance": .95} for name in names if name in BOOKS]]

    @staticmethod
    def local(name):
        return {"chunk_id": KEYS[name], "item_name": name, "title": name + " 模拟手册",
                "content": BOOKS[name]}


class SamplePlanner:
    def invoke(self, messages):
        body = json.loads(messages[-1].content)
        if "goals" not in body:
            result = {"path": "agentic", "confidence": .9}
        elif "allowed" in body:
            # 增量规划只收到剩余目标与获准动作，原任务键交给控制器复核。
            result = {"version": 1, "steps": body["allowed"]}
        else:
            steps = [{"goal": g["key"], "key": f"t{i}", "tool": "embedding"}
                     for i, g in enumerate(body["goals"])]
            if "模拟非法计划" in body["question"] and steps:
                steps[-1]["tool"] = "web"
            result = {"version": 1, "steps": steps}
        return SimpleNamespace(content=json.dumps(result), response_metadata={"finish_reason": "stop"})
