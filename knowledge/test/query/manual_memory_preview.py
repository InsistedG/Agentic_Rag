"""独立多轮手册页。只复用本机合成分块和进程内检索替身。"""
from collections import Counter

from knowledge.processor.query_process.retrieval.contracts import decimal_id

from . import memory_preview
from .bge_markdown import corpus
from .decision_samples import DecisionLab
from .memory_samples import preview_chapters
from .session_manual_page import render


PORT = 18776
ORIGIN = f"http://127.0.0.1:{PORT}"
_MODELS = ("H1", "D1", "D2", "D3", "D5", "S1", "S2")


class ManualLab(DecisionLab):
    def __init__(self):
        super().__init__(self._chapters)
        # 整个资料集由现有分块器产生。每个型号均回填五片，不根据所问频率挑选。
        docs = corpus()
        if (Counter(row["item_name"] for row in docs) != {name: 5 for name in _MODELS}
                or len({row["chunk_id"] for row in docs}) != 35):
            raise ValueError("invalid_manual_catalog")
        self._books = {name: {} for name in _MODELS}
        for row in docs:
            name, text = row["item_name"], row["content"]
            if (decimal_id(row["chunk_id"]) != row["chunk_id"] or text in self._books[name]
                    or row["title"] != f"# {name} 手册"
                    or not text.startswith(row["title"] + "\n\n")):
                raise ValueError("invalid_manual_catalog")
            self._books[name][text] = dict(row, chunk_id=int(row["chunk_id"]))

    def _chapters(self, name, channel):
        if name in self._books:
            return list(self._books[name])
        return preview_chapters(name, channel)

    def entry(self, name, text):
        if name not in self._books:
            return super().entry(name, text)
        if text not in self._books[name]:
            raise ValueError("unknown_manual_chunk")
        return self._books[name][text].copy()


def page():
    return render(memory_preview.page())


def create_preview(patch, origin):
    if type(origin) is not str or origin != ORIGIN:
        raise ValueError("invalid_manual_memory_origin")
    return memory_preview._create_preview(patch, origin, ManualLab, page,
                                          read_mode_paragraphs=True)


if __name__ == "__main__":
    from .agent_preview import serve

    serve(create_preview, PORT, 28800)
