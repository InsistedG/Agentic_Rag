"""TEST-331 仅用小文件和生成替身，无需安装推理依赖。"""
from contextlib import nullcontext
from hashlib import sha256
import sys
from types import SimpleNamespace as NS
from unittest.mock import Mock

import pytest

from knowledge.processor.query_process.agent import model as structured
from knowledge.processor.query_process.agent.context import Budget
from knowledge.processor.query_process.agent.planning import make_plan
from knowledge.test.query import qwen_planner as q
from knowledge.test.query.bge_cases import cases
from knowledge.tools.milvus_utils import query_clock, query_deadline


@pytest.fixture
def files(tmp_path, monkeypatch):
    short = {}
    assert len(q.FILES) == 8
    for name in q.FILES:
        data = name.encode()
        (tmp_path / name).write_bytes(data)
        short[name] = (len(data), sha256(data).hexdigest())
    monkeypatch.setattr(q, "FILES", short)
    return tmp_path


@pytest.mark.parametrize("fault", ["missing", "extra", "length", "hash", "folder", "relative", "absent"])
def test_frozen_directory(files, fault):
    target = files / "model.safetensors"
    if fault == "missing":
        target.unlink()
    if fault == "folder":
        target.unlink()
        target.mkdir()
    if fault == "length":
        target.write_bytes(b"")
    if fault == "hash":
        target.write_bytes(b"x" * target.stat().st_size)
    if fault == "extra":
        (files / "chat_template.jinja").write_text("unexpected")
    if fault == "relative":
        files = type(files)(".")
    if fault == "absent":
        files = files / "missing"
    with pytest.raises(ValueError, match="qwen_files"):
        q.QwenPlanner.load(files)


class Tensor:
    def __init__(self, rows):
        self.rows = rows
        self.shape = (len(rows), len(rows[0]))

    def tolist(self):
        return self.rows


@pytest.fixture
def backend(monkeypatch, files, isolated):
    batch = Mock()
    batch.input_ids = Tensor([[4, 5]])
    batch.to.return_value = {"input_ids": batch.input_ids}
    tok = Mock(return_value=batch, eos_token_id=151645, chat_template="local",
               all_special_ids=[151643, 151644, 151645, 151646])
    tok.apply_chat_template.return_value = "prompt"
    tok.decode.return_value = ' {"version":1} \n'
    model = Mock()
    model.eval.return_value = model
    model.generate.return_value = Tensor([[4, 5, 7, 8, 151645]])
    cuda = NS(is_available=Mock(return_value=True), is_bf16_supported=Mock(return_value=True))
    torch = NS(cuda=cuda, bfloat16=object(), inference_mode=nullcontext)
    hf = NS(AutoTokenizer=NS(from_pretrained=Mock(return_value=tok)),
            AutoModelForCausalLM=NS(from_pretrained=Mock(return_value=model)))
    monkeypatch.setitem(sys.modules, "torch", torch)
    monkeypatch.setitem(sys.modules, "transformers", hf)
    return NS(files=files, hf=hf, torch=torch, tok=tok, model=model, batch=batch)


def messages(case="D1"):
    captured = []
    def record(rows):
        captured.extend(rows)
        raise ValueError
    with pytest.raises(ValueError, match="model_invalid"):
        make_plan(cases()[case], "agentic", structured.StructuredModel(NS(invoke=record)), 12)
    return captured


@pytest.mark.parametrize("fault", ["cuda", "bf16", "template", "end"])
def test_incompatible_runtime(backend, fault):
    if fault == "cuda":
        backend.torch.cuda.is_available.return_value = False
    if fault == "bf16":
        backend.torch.cuda.is_bf16_supported.return_value = False
    if fault == "template":
        backend.tok.chat_template = None
    if fault == "end":
        backend.tok.eos_token_id = 151643
    with pytest.raises(ValueError):
        q.QwenPlanner.load(backend.files)
    backend.hf.AutoModelForCausalLM.from_pretrained.assert_not_called()


@pytest.mark.parametrize("case", cases())
@pytest.mark.parametrize("scoped", [True, False])
def test_exact_envelope_and_token_counts(backend, case, scoped):
    planner = q.QwenPlanner.load(backend.files)
    options = dict(local_files_only=True, trust_remote_code=False)
    backend.hf.AutoTokenizer.from_pretrained.assert_called_once_with(backend.files, **options)
    backend.hf.AutoModelForCausalLM.from_pretrained.assert_called_once_with(
        backend.files, **options, use_safetensors=True, device_map={"": "cuda:0"},
        dtype=backend.torch.bfloat16, attn_implementation="sdpa")
    with q.scoped_prompt() if scoped else nullcontext():
        request = messages(case)
        result = planner.invoke(request)
    backend.tok.apply_chat_template.assert_called_once_with(
        [{"role": "system", "content": request[0].content}, {"role": "user", "content": request[1].content}],
        tokenize=False, add_generation_prompt=True)
    backend.tok.assert_called_once_with("prompt", return_tensors="pt", add_special_tokens=False)
    backend.batch.to.assert_called_once_with("cuda:0")
    params = backend.model.generate.call_args.kwargs
    assert params["max_new_tokens"] == 256 and params["do_sample"] is False
    assert params["num_return_sequences"] == params["num_beams"] == 1
    assert params["forced_eos_token_id"] is None
    assert params["stopping_criteria"] and backend.model.generate.call_count == 1
    backend.tok.decode.assert_called_once_with([7, 8], skip_special_tokens=False,
                                               clean_up_tokenization_spaces=False)
    assert result.content == ' {"version":1} \n' and result.response_metadata == {"finish_reason": "stop"}
    row, = planner.records
    assert row["seconds"] >= 0
    assert row == dict(case=case, scoped=scoped, input_tokens=2, output_tokens=3, seconds=row["seconds"])


@pytest.mark.parametrize("fault", ["system", "text", "order", "third", "block", "empty"])
def test_reject_unfrozen_input_before_tokenization(backend, fault):
    planner = q.QwenPlanner.load(backend.files)
    request = messages()
    if fault == "text":
        request[1].content += " "
    if fault == "system":
        request[0].content += " "
    if fault == "order":
        request.reverse()
    if fault == "third":
        request.append(request[-1])
    if fault == "block":
        request[-1].content = ["hello"]
    if fault == "empty":
        request.clear()
    with pytest.raises(ValueError):
        planner.invoke(request)
    backend.tok.apply_chat_template.assert_not_called()
    assert not planner.records


@pytest.mark.parametrize("ids", [[], [151645], [7], [7, 151643], [7, 151645, 151645],
                                 [151646, 7, 151645], [7] * 256 + [151645], [True, 151645], [-1, 151645]])
def test_no_silent_truncation_or_special_tokens(backend, ids):
    planner = q.QwenPlanner.load(backend.files)
    backend.model.generate.return_value = Tensor([[4, 5, *ids]])
    with pytest.raises(ValueError):
        planner.invoke(messages())
    backend.tok.decode.assert_not_called()
    assert not planner.records


@pytest.mark.parametrize("fault", ["long", "empty", "multiple", "swapped", "two_outputs", "blank"])
def test_invalid_shape_and_empty_decode(backend, fault):
    planner = q.QwenPlanner.load(backend.files)
    if fault in ("long", "empty", "multiple"):
        backend.batch.input_ids = Tensor({"long": [[1] * 1793], "empty": [[]], "multiple": [[4], [5]]}[fault])
    if fault == "swapped":
        backend.model.generate.return_value = Tensor([[4, 9, 7, 151645]])
    if fault == "two_outputs":
        backend.model.generate.return_value = Tensor([[4, 5, 7, 151645]] * 2)
    if fault == "blank":
        backend.tok.decode.return_value = " "
    with pytest.raises(ValueError):
        planner.invoke(messages())
    if fault in ("long", "empty", "multiple"):
        backend.model.generate.assert_not_called()
    assert not planner.records


@pytest.mark.parametrize("when", ["before", "step", "return"])
def test_deadline_aborts_without_record(backend, when):
    planner = q.QwenPlanner.load(backend.files)
    now = [int(when == "before")]
    def expire(**kwargs):
        now[0] = 1
        if when == "step":
            kwargs["stopping_criteria"][0](None, None)
            pytest.fail("deadline ignored")
        return Tensor([[4, 5, 7, 151645]])
    backend.model.generate.side_effect = expire
    clock = query_clock.set(lambda: now[0])
    token = query_deadline.set(1)
    try:
        with pytest.raises(TimeoutError):
            planner.invoke(messages())
        assert not planner.records
        assert backend.model.generate.call_count == int(when != "before")
    finally:
        query_deadline.reset(token)
        query_clock.reset(clock)


@pytest.mark.parametrize("case", cases())
def test_host_hint_charged_before_invoke_and_restored(case):
    original = structured.structured_messages
    client = Mock()
    limit = 3429 if case == "compare" else 3698
    intent = cases()[case]
    with q.scoped_prompt():
        budget = Budget(window=limit)
        with pytest.raises(ValueError, match="model_budget_exhausted"):
            make_plan(intent, "agentic", structured.StructuredModel(client, budget=budget), 12)
        client.invoke.assert_not_called()
        assert not budget.calls
        budget = Budget()
        with pytest.raises(ValueError, match="model_invalid"):
            make_plan(intent, "agentic", structured.StructuredModel(client, budget=budget), 12)
        assert budget.calls == 1 and budget.used == limit + len(q.HINT.encode())
        assert budget.chat_usage()["reported"] == 0
        assert q.HINT not in structured.structured_messages("x", {}, type(intent))[0].content
    assert original is structured.structured_messages


def test_reject_extra_quote_from_first_scoped_trial(backend):
    """真实对比题首版提示多出一个引号。不能在规划器内剥离。"""
    planner = q.QwenPlanner.load(backend.files)
    backend.tok.decode.return_value = '{"version":1,"steps":[{"key":"s1","goal":"g1"},{"key":"s2","goal":"g2"}]}"'
    with q.scoped_prompt():
        with pytest.raises(ValueError, match="model_invalid"):
            make_plan(cases()["compare"], "agentic", structured.StructuredModel(planner), 12)
    assert len(planner.records) == 1
    assert backend.model.generate.call_count == 1
