"""仅在独立实验中生成计划，冻结消息和本机 Qwen2.5-1.5B-Instruct 权重。"""
from contextlib import contextmanager
from hashlib import file_digest, sha256
from pathlib import Path
from threading import Lock
from time import perf_counter
from types import SimpleNamespace
from unittest.mock import patch

from langchain_core.messages import HumanMessage, SystemMessage

from knowledge.processor.query_process.agent import model
from knowledge.processor.query_process.agent.planning import Plan


FILES = {
    "LICENSE": (11343, "832dd9e00a68dd83b3c3fb9f5588dad7dcf337a0db50f7d9483f310cd292e92e"),
    "config.json": (660, "98d2ff8cc47488d08a2b0b3acf4eb99ef210779b42bd48605f6b8e36acdbf670"),
    "generation_config.json": (242, "e558847a8b4402616f1273797b015104dc266fe4b520056fca88823ba8f8ebe6"),
    "merges.txt": (1671839, "599bab54075088774b1733fde865d5bd747cbcc7a547c5bc12610e874e26f5e3"),
    "model.safetensors": (3087467144, "dd924a11b4c220f385b51ffa522daea7c9f3d850e31b162bb5661df483c6d3ee"),
    "tokenizer.json": (7031645, "c0382117ea329cdf097041132f6d735924b697924d6f6fc3945713e96ce87539"),
    "tokenizer_config.json": (7305, "5b5d4f65d0acd3b2d56a35b56d374a36cbc1c8fa5cf3b3febbbfabf22f359583"),
    "vocab.json": (2776833, "ca10d7e9fb3ed18575dd1e277a2579c16d108e32f27439684afa0e10b1440910"),
}
HINT = (
    '当前宿主首轮只允许 embedding。'
    '请将输入 goals 逐项映射为 steps，每个目标恰好一步。'
    '每步的 goal 必须原样复制该目标的 key（如 "g1"），不要填写商品或描述。'
    '各检索独立，不需要依赖。'
    '每步只写 key 和 goal，tool 和 after 使用缺省值。'
    '例如只有一个目标 {"key":"g7","item":"X"} 时输出 {"version":1,"steps":[{"key":"s1","goal":"g7"}]}。'
    '严格输出单行 JSON，首字符是 {，末字符是 }。'
    '禁止 Markdown、反引号、解释或代码块。'
    '外层直接是对象，最后一个右花括号后立即结束，不要追加双引号。'
)

# 固定 make_plan 的原指令、JSON Schema 和五题载荷。变更消息须重新审查。
_SYSTEM = "7106933d2e9b234c22b32e6bcce295e3c197094653bb6a29bfbbab65a43b52fb"
_QUESTIONS = {
    "6c15b342a2aa61468cfc41504be05616e5ba7917b36319c0c3eac2c0998aa5ca": "D1",
    "484b2c66d6f81e26c595491413edd20f157e726486586b27950b8ceec851eb5e": "D2",
    "f655753dab20bfbe9f06b7f19128d2c43a09b4b2c7f3108dc03017cfc0c5837e": "D3",
    "2be4b50f6ae252951d01f8a84dbb4a32324953bc9e233c04d2a4b5ac6a0a4ec1": "D5",
    "baebb1890f2cb8e69bd54f55864b35d235e758243f7ffb99f9eb2693f02e38ac": "compare",
}
_EOS = 151645
_CAP = 256
_WINDOW = 2048


@contextmanager
def scoped_prompt():
    """独立进程中的规划对照。先构造真实消息，再由原 StructuredModel 预留预算。"""
    original = model.structured_messages

    def messages(task, data, schema):
        return original(HINT + task if schema is Plan else task, data, schema)

    with patch.object(model, "structured_messages", messages):
        yield


def _frozen(messages):
    if (len(messages) != 2 or type(messages[0]) is not SystemMessage
            or type(messages[1]) is not HumanMessage):
        raise ValueError("qwen_messages")
    system, question = (m.content for m in messages)
    if type(system) is not str or type(question) is not str:
        raise ValueError("qwen_messages")
    case = _QUESTIONS.get(sha256(question.encode()).hexdigest())
    if not case or sha256(system.removeprefix(HINT).encode()).hexdigest() != _SYSTEM:
        raise ValueError("qwen_messages")
    return case, system.startswith(HINT), [
        {"role": "system", "content": system}, {"role": "user", "content": question}]


def _check_files(root):
    if (not isinstance(root, Path) or not root.is_absolute() or root.drive.startswith("\\")
            or not root.is_dir() or root.resolve() != root or root.is_junction() or root.is_symlink()
            or {p.name for p in root.iterdir()} != FILES.keys()):
        raise ValueError("qwen_files")
    for name, (size, digest) in FILES.items():
        path = root / name
        if not path.is_file() or path.is_symlink() or path.stat().st_size != size:
            raise ValueError("qwen_files")
        with path.open("rb") as handle:
            if file_digest(handle, "sha256").hexdigest() != digest:
                raise ValueError("qwen_files")


class _Deadline:
    """按 token 复查宿主截止，避免外层 Future 到期后继续生成。"""
    def __call__(self, input_ids=None, scores=None, **kwargs):
        from knowledge.tools.milvus_utils import query_clock, query_deadline

        limit = query_deadline.get()
        if limit is not None and not query_clock.get()() < limit:
            raise TimeoutError("qwen_expired")
        return False


class QwenPlanner:
    def __init__(self, tokenizer, llm):
        self.tokenizer, self.llm = tokenizer, llm
        self.records = []
        self._lock = Lock()

    @classmethod
    def load(cls, root):
        _check_files(root)
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        if not torch.cuda.is_available() or not torch.cuda.is_bf16_supported():
            raise ValueError("qwen_device")
        options = dict(local_files_only=True, trust_remote_code=False)
        tokenizer = AutoTokenizer.from_pretrained(root, **options)
        if not tokenizer.chat_template or tokenizer.eos_token_id != _EOS:
            raise ValueError("qwen_template")
        llm = AutoModelForCausalLM.from_pretrained(
            root, **options, use_safetensors=True, device_map={"": "cuda:0"},
            dtype=torch.bfloat16, attn_implementation="sdpa").eval()
        return cls(tokenizer, llm)

    def invoke(self, messages):
        case, scoped, prompt = _frozen(messages)
        with self._lock:
            check = _Deadline()
            check()
            start = perf_counter()
            body, n_in, n_out = self._generate(prompt, check)
            check()
            self.records.append(dict(case=case, scoped=scoped, input_tokens=n_in,
                                     output_tokens=n_out, seconds=round(perf_counter() - start, 4)))
            return SimpleNamespace(content=body, response_metadata={"finish_reason": "stop"})

    def _generate(self, prompt, check):
        import torch

        tok = self.tokenizer
        text = tok.apply_chat_template(prompt, tokenize=False, add_generation_prompt=True)
        batch = tok(text, return_tensors="pt", add_special_tokens=False)
        rows, width = batch.input_ids.shape
        if rows != 1 or not 1 <= width <= _WINDOW - _CAP:
            raise ValueError("qwen_input")
        prefix, = batch.input_ids.tolist()
        check()
        with torch.inference_mode():
            output = self.llm.generate(
                **batch.to("cuda:0"), max_new_tokens=_CAP, do_sample=False,
                temperature=None, top_k=None, top_p=None, num_beams=1, num_return_sequences=1,
                forced_eos_token_id=None, stopping_criteria=[check])
        check()
        sequence, = output.tolist()
        ids = sequence[width:]
        if (sequence[:width] != prefix or not 2 <= len(ids) <= _CAP or ids[-1] != _EOS
                or any(type(i) is not int or i < 0 or i in tok.all_special_ids for i in ids[:-1])):
            raise ValueError("qwen_completion")
        # 只移除唯一的结束标记。包括围栏在内的文本原样提交给 StructuredModel。
        body = tok.decode(ids[:-1], skip_special_tokens=False, clean_up_tokenization_spaces=False)
        if type(body) is not str or not body.strip():
            raise ValueError("qwen_empty")
        return body, width, len(ids)
