"""仅限回环演示和离线测试。合成手册和模型替身均不读取金标。"""
import re

from knowledge.processor.query_process.agent.routing import Entity, Goal, Intent
from knowledge.test.query.agent_samples import SampleLab
from knowledge.test.query.phase1_preview import _SAMPLES

MODE = "1080p 75Hz"
DOCK = "HDMI 与 VGA 同时输出"
ATTR = {"H1": "双路输出", "S1": "VGA 输入", "S2": "HDMI 输入",
        **{f"D{i}": DOCK for i in range(1, 6)}}
ITEMS = (*_SAMPLES, *ATTR, "C1", "T1")
DOCK_OPTIONS = frozenset(item for item, attr in ATTR.items() if attr == DOCK)


def chain(dock="D1", mode=MODE):
    names = ("H1", dock, "S1", "S2")
    return Intent(
        question=f"H1 通过 {dock} 同时连接 S1 和 S2，{mode} 可行吗？",
        entities=tuple(Entity(mention=n, name=n, role="accessory" if n == dock else "product")
                       for n in names),
        conditions=("同时", mode),
        goals=tuple(Goal(key=f"g{i}", item=n, attribute=ATTR[n], condition=mode)
                    for i, n in enumerate(names, 1)),
    )


def chapters(name, channel):
    if name in _SAMPLES:
        return [_SAMPLES[name]]
    if name == "T1":
        raise TimeoutError("SYNTHETIC_PRIVATE")
    if name not in ATTR:
        return []
    positive = f"{name} 在 {MODE} 下支持 {ATTR[name]}。"
    negative = f"{name} 在 {MODE} 下不支持 {ATTR[name]}。"
    if name == "D3" or (name == "D4" and channel == "embedding"):
        return [f"{name} 配有 HDMI 和 VGA 接口。"]
    if name == "D5":
        return [positive, negative]
    return [negative if name in ("D1", "D4") else positive]


class DecisionLab(SampleLab):
    def __init__(self, catalog=chapters):
        super().__init__()
        self.catalog = catalog
        self.originals = {}

    @staticmethod
    def entry(name, text):
        # 同一原片跨渠道保留同一 ID。用精确的十进制字符串检查前端精度。
        from hashlib import sha256
        cid = 9007199254740993 + int(sha256((name + "\n" + text).encode()).hexdigest()[:12], 16)
        return {"chunk_id": cid, "item_name": name, "title": name + " 模拟手册", "content": text}

    def hybrid_search(self, **options):
        if options["collection_name"] != "chunks":
            return super().hybrid_search(**options)
        req = options["reqs"][0]
        with self.lock:
            channel = "hyde" if self.codes.get("hypothesis") == req.data[0][0] else "embedding"
        self.count(channel)
        names = re.findall(r'"([^"]+)"', req.expr)
        return [[{"entity": self.entry(n, text), "distance": .95}
                 for n in names for text in self.catalog(n, channel)][:options["limit"]]]

    def run(self, statement, **params):
        from types import SimpleNamespace

        if "nodes" in params:
            self.count("kg_refs")
            docs = [self.entry(node["item_name"], text) for node in params["nodes"]
                    for text in self.catalog(node["item_name"], "kg")]
            with self.lock:
                self.originals.update({str(doc["chunk_id"]): doc for doc in docs})
            rows = [dict(doc, score=1.) for doc in docs]
        elif "seed" in params:
            rows = []
        else:
            rows = [{"name": "接口", "item_name": n} for n in params["item_names"]]
        return SimpleNamespace(data=lambda: rows)

    def query(self, **kwargs):
        self.count("kg_load")
        with self.lock:
            return [self.originals[n] for n in re.findall(r"-?[0-9]+", kwargs["filter"]) if n in self.originals]


def resolve_decision(text):
    """只解析演示目录可解释的问法。新条件不可静默替换为演示默认值。"""
    from knowledge.processor.query_process.agent.routing import broken_b1_token, route

    text = text.strip()
    if broken_b1_token(text):
        return Intent(question=text, missing=("连续书写的设备型号和模式数值",))
    q = re.sub(r"\s+", "", text).upper().rstrip("?？。")
    pair = re.fullmatch(r"H1(?:通过|经)(D[1-5])同时(?:连接|接)S1和S2[，,]?([1-9][0-9]{2,3})P([1-9][0-9]{1,2})HZ(?:可行吗|可以吗)?", q)
    if pair:
        return chain(pair[1], f"{pair[2]}p {pair[3]}Hz")
    names = r"(?:A1|B1|B2|T1|C1)"
    spec = re.fullmatch(rf"(?:请问|对比)?({names})(?:(?:和|与|、)({names}))?(?:的|有哪些|有什么|有几个)?(?:接口|端口)", q)
    if spec:
        if spec[1] == spec[2]:
            return Intent(question=text, missing=("要对比的另一款型号",))
        names_found = tuple(n for n in spec.groups() if n)
        return Intent(question=text, entities=tuple(Entity(mention=n, name=n) for n in names_found),
                      goals=tuple(Goal(key=f"g{i}", item=n, attribute="接口")
                                  for i, n in enumerate(names_found, 1)))
    standalone = Intent(question=text)
    if route(standalone).path == "direct":
        return standalone

    # 待追问的输入也只用本页目录。旧影子目录缺 D2 至 D5，且会默认补齐目标模式。
    entities, missing, conditions = [], [], []
    if "B系列" in q:
        entities.append(Entity(mention="B系列（B1 或 B2）", status="ambiguous", options=("B1", "B2")))
    tokens = dict.fromkeys(re.findall(r"(?<![A-Z0-9])[A-Z]\d{1,3}(?![A-Z0-9])", text.upper()))
    for token in tokens:
        if token in ITEMS:
            entities.append(Entity(mention=token, name=token,
                                   role="accessory" if token.startswith("D") else "product"))
        else:
            entities.append(Entity(mention=token, status="missing"))
    if "扩展坞" in q and not any(n.startswith("D") for n in tokens):
        missing.append("扩展坞型号")
        if not re.match(r"H1(?:通过|经)扩展坞同时(?:连接|接)S1和S2", q):
            missing.append("演示目录内的双屏接法")
    if "同时" in q or "双屏" in q:
        conditions.append("同时")
        for pattern, label in [(r"(?<!\d)\d{3,4}P", "目标分辨率"), (r"(?<!\d)\d{2,3}HZ", "刷新率")]:
            matches = re.findall(pattern, q)
            if len(matches) != 1:
                missing.append(label)
            else:
                conditions.append(matches[0])
    if not missing and all(e.status == "confirmed" for e in entities):
        missing.append("双屏接法及附加条件" if conditions else "演示目录内的查询目标（如 A1 有哪些接口）")
    return Intent(question=text, entities=tuple(entities), missing=tuple(missing),
                  conditions=tuple(conditions))
