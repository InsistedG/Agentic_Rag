"""无模型预览。只从公开的合成手册生成临时内存索引，不加载 BGE 或数据库。"""
from collections import deque

from . import bge_live_preview as live


def create(patch, origin):
    if type(origin) is not str or origin != live.GUIDE_ORIGIN:
        raise ValueError("invalid_guide_host")

    from .bge_live_index import LiveIndex
    from .bge_markdown import corpus, delivery_goals
    from .bge_milvus_probe import verify

    class GuideIndex(LiveIndex):
        def _take_search(self, options):
            memory = super()._take_search(options)
            self.search_log.append(memory.text)
            return memory

    def unit(i):
        return [0.] * i + [1.] + [0.] * (1023 - i)

    # 仅使用确定性的替身向量。真实工具的型号过滤、图、预算和引用核验保持不变。
    data = dict(documents=[dict(row, dense_vector=unit(i), sparse_vector={str(i): 1.})
                           for i, row in enumerate(corpus())],
                queries={text: dict(dense=unit(i), sparse={str(i): 1.})
                         for i, text in enumerate(delivery_goals())})
    index = GuideIndex(data, modes=True, markdown_delivery=True)
    index.search_log = []
    model = GuideRanking()
    result = verify(index, model, markdown_delivery=True)
    if result.get("ok") is not True or len(index.search_log) != 78:
        raise RuntimeError("guide_not_eligible")
    index.search_log = deque(maxlen=0)
    return live._markdown_host(patch, origin, index, model, live.GUIDE_ORIGIN)


class GuideRanking:
    @staticmethod
    def compute_score(pairs):
        return [.95 if "Hz" in text else .12 for _, text in pairs]


if __name__ == "__main__":
    from .agent_preview import serve

    serve(create, live.GUIDE_PORT, 28800)
