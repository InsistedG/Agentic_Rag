"""仅传递可验证的检索数据，权限与客户端由图外的运行实例持有。"""
import unicodedata
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator

Channel = Literal["embedding", "hyde", "kg", "web"]
CHANNELS: tuple[Channel, ...] = ("embedding", "hyde", "kg", "web")
Status = Literal["ok", "empty", "skipped", "timeout", "error"]
Ref = Annotated[str, Field(pattern=r"^[A-Za-z0-9_.:-]{1,128}$")]
Reason = Literal[
    "", "web_not_allowed", "budget", "cancelled", "expired", "capacity",
    "submit_failed", "tool_error", "invalid_response", "cleanup_failed",
    "invalid_scope", "conflict", "invalid_call", "in_progress",
]


class Contract(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True,
                              allow_inf_nan=False, hide_input_in_errors=True)


class RetrievalRequest(Contract):
    schema_version: int = Field(default=1, ge=1, le=1)
    run_ref: Ref = Field(default_factory=lambda: uuid4().hex)
    task: Ref = "root"
    round: int = Field(default=1, ge=1)
    snapshot: str = ""
    deadline: float = Field(ge=0)
    grants: dict[Channel, Ref] = Field(default_factory=dict)


class Attempt(Contract):
    run_ref: Ref
    task: Ref
    round: int = Field(ge=1)
    channel: Channel
    attempt: Ref
    status: Status
    started: bool
    elapsed_ms: float = Field(ge=0)
    reason: Reason = ""
    warnings: dict[Literal["invalid", "missing", "blank", "cleanup_failed", "unbound_relations"],
                   Annotated[int, Field(gt=0)]] = Field(default_factory=dict, exclude_if=lambda value: not value)
    tokens: int | None = Field(default=None, ge=0)
    cost: float | None = Field(default=None, ge=0)

    @classmethod
    def receive(cls, raw: dict, request: RetrievalRequest, channel: Channel) -> "Attempt":
        row = cls.model_validate(raw)
        if (row.run_ref, row.task, row.round, row.channel, row.attempt) != (
            request.run_ref, request.task, request.round, channel, request.grants.get(channel)
        ):
            raise ValueError("event_scope")
        return row


class ToolSpec(Contract):
    name: Channel
    input_type: Ref
    output_type: Ref
    read_only: bool
    permission: Ref
    destination: Ref
    cost_kind: Ref


class ToolCall(Contract):
    channel: Channel
    original_query: str
    rewritten_query: str
    item_names: tuple[str, ...] = ()
    limit: int | None = None

    @model_validator(mode="after")
    def validate_items(self):
        if self.channel != "web" and (not self.item_names or any(
            not name.strip() or '"' in name or "\\" in name
            or any(unicodedata.category(c) == "Cc" for c in name)
            for name in self.item_names
        )):
            raise ValueError("invalid_items")
        return self

    def node_state(self) -> dict:
        view = {"original_query": self.original_query, "rewritten_query": self.rewritten_query}
        if self.channel != "web":
            view["item_names"] = list(self.item_names)
        return view


def decimal_id(value) -> str:
    """只接受原生整数与 ASCII 十进制串，浮点数不尝试恢复。"""
    digits = str(value).removeprefix("-")
    if (type(value) not in (str, int) or len(digits) > 19 or not digits.isascii()
            or not digits.isdecimal() or not -(2**63) <= int(value) < 2**63):
        raise ValueError("invalid_id")
    return str(int(value))


class Candidate(Contract):
    rank: int = Field(ge=1)
    score: float | None = None
    content: str
    chunk_id: str = ""
    integer_id: bool = False  # 仅用于兼容旧的向量 SDK 列表，证据及入模 ID 始终为字符串。
    title: str = ""
    item_name: str = ""
    url: str = ""
    snapshot: str = ""
    version: str = ""


class ToolResult(Contract):
    attempt: Attempt
    candidates: tuple[Candidate, ...] = ()
    counts: dict[Literal["invalid", "valid", "missing", "blank", "cleanup_failed", "unbound_relations"],
                 Annotated[int, Field(ge=0)]] = Field(default_factory=dict)
    extras: dict[str, JsonValue] = Field(default_factory=dict)
    retryable: Literal[False] = False

    @model_validator(mode="after")
    def validate_result(self):
        attempt = self.attempt
        if ((attempt.status == "ok") != bool(self.candidates)
                or attempt.status in ("ok", "empty") and (not attempt.started or attempt.reason)
                or attempt.status == "skipped" and attempt.started):
            raise ValueError("invalid_status")
        allowed = {
            "hyde": {"hyde_doc"},
            "kg": {"kg_triples", "kg_seed_nodes", "kg_entities", "kg_aligned_entities", "kg_alignments"},
        }
        if self.extras.keys() - allowed.get(attempt.channel, set()):
            raise ValueError("invalid_patch")
        for c in self.candidates:
            if not c.content.strip() or (attempt.channel == "web") == bool(c.chunk_id):
                raise ValueError("invalid_candidate")
            if attempt.channel != "web" and (c.url or c.chunk_id != decimal_id(c.chunk_id)):
                raise ValueError("invalid_source")
        return self


class Evidence(Contract):
    source: Literal["local", "web"]
    chunk_id: str
    content: str
    title: str = ""
    item_name: str = ""
    url: str = ""
    snapshot: str = ""
    version: str = ""


class Hit(Contract):
    key: str
    query_ref: Ref
    channel: Channel
    task: Ref
    round: int = Field(ge=1)
    attempt: Ref
    rank: int = Field(ge=1)
    score: float | None
    digest: str


class EvidencePool(Contract):
    run_ref: Ref
    evidence: dict[str, Evidence] = Field(default_factory=dict)
    hits: tuple[Hit, ...] = ()
    conflicts: dict[str, tuple[str, ...]] = Field(default_factory=dict)
    variants: dict[str, tuple[str, ...]] = Field(default_factory=dict)
    missing_snapshot: int = 0
