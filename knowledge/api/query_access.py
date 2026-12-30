"""查询身份和会话控制记录。仅在可信请求到达时访问存储。"""
import hashlib
import hmac
import os
import secrets
import time
import re
from collections import OrderedDict
from time import monotonic
from itertools import islice
from threading import Lock, RLock
from contextlib import contextmanager
from dataclasses import dataclass

from fastapi import HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.datastructures import MutableHeaders

from knowledge.tools import mongo_history_utils as history
from knowledge.processor.query_process.config import get_config

COOKIE = "kb_anon"
WORKBENCH_COOKIE = "kb_workbench"
TTL = 86400
_locks = [RLock() for _ in range(128)]


def _now():
    return int(time.time())


def subject(request: Request, response: Response | None = None) -> str:
    key = os.getenv("QUERY_SIGNING_KEY", "").encode()
    if len(key) < 32:
        raise HTTPException(503, "identity_unavailable")

    def sign(payload):
        return hmac.digest(key, payload.encode(), "sha256").hex()

    cookie = getattr(request.app.state, "query_cookie", COOKIE)
    token = request.cookies.get(cookie)
    if token:
        try:
            actor, expires, signature = token.split(".")
            if hmac.compare_digest(sign(f"{actor}.{expires}"), signature) and int(expires) > _now():
                return actor
        except (ValueError, TypeError):
            pass
    if response is None:
        raise HTTPException(401, "identity_required", headers={
            "Set-Cookie": f"{cookie}=; Max-Age=0; Path=/; HttpOnly; SameSite=Strict"})
    # 只有显式新建才允许重新签发，旧会话永不改绑。
    actor = secrets.token_hex(24)
    payload = f"{actor}.{_now() + TTL}"
    response.set_cookie(cookie, f"{payload}.{sign(payload)}", max_age=TTL, httponly=True,
                        secure=request.url.scheme == "https", samesite="strict")
    return actor


@dataclass(frozen=True)
class Session:
    actor: str
    sid: str
    generation: int

    @property
    def lock(self):
        return _locks[hash(self.sid) % len(_locks)]

    @contextmanager
    def guard(self):
        with self.lock:
            if not self.is_current():
                raise HTTPException(404, "not_found")
            yield

    def is_current(self):
        return session_for(self.actor, self.sid) == self

    @property
    def scope(self):
        return hashlib.sha256(f"v1:{self.actor}:{self.sid}:{self.generation}".encode()).hexdigest()


@dataclass(frozen=True)
class _WorkbenchSession(Session):
    directory: "WorkbenchSessions"
    retain_answer = False

    def is_current(self):
        return self.directory.current(self)


class WorkbenchSessions:
    """工作台无历史和换代。按提交时间顺序只保留本实例的临时归属。"""
    CAPACITY = 1024
    IDLE_SECONDS = 1800

    def __init__(self, *, on_expire=None, max_turns=None):
        if max_turns is not None and (type(max_turns) is not int or max_turns < 1):
            raise ValueError("invalid_turn_limit")
        self._max_turns = max_turns
        self._lock = RLock()
        self._on_expire = on_expire
        self._sweep = Lock()
        self._retired: OrderedDict[str, _WorkbenchSession] = OrderedDict()
        self._rows: OrderedDict[str, tuple[_WorkbenchSession, float, int]] = OrderedDict()

    def _retire(self, sid):
        session, _, _ = self._rows.pop(sid)
        if self._on_expire is not None:
            self._retired[sid] = session

    def _expire(self, now):
        while self._rows:
            sid, (_, deadline, _) = next(iter(self._rows.items()))
            if deadline > now:
                break
            self._retire(sid)

    def _reclaim(self):
        # 只有调用方显式装配会话回收时才启用。一次只尝试一个小批次。
        if self._on_expire is None or not self._sweep.acquire(blocking=False):
            return
        try:
            with self._lock:
                self._expire(monotonic())
                expired = tuple(islice(self._retired.values(), 32))
            for session in expired:
                # 会话守卫也会查目录。必须先释放目录锁，再尝试取得旧会话锁。
                done = False
                if session.lock.acquire(blocking=False):
                    try:
                        self._on_expire(session.scope)
                        done = True
                    except Exception:
                        # 仍占用席位、禁止同号复用，移至末尾等待下次解析。
                        pass
                    finally:
                        session.lock.release()
                with self._lock:
                    if done:
                        del self._retired[session.sid]
                    else:
                        self._retired.move_to_end(session.sid)
        finally:
            self._sweep.release()

    def __len__(self):
        with self._lock:
            self._expire(monotonic())
            return len(self._rows)

    def resolve(self, actor, sid):
        self._reclaim()
        with self._lock:
            now = monotonic()
            self._expire(now)
            if sid is None:
                if len(self._rows) + len(self._retired) >= self.CAPACITY:
                    raise HTTPException(503, "session_unavailable")
                sid = secrets.token_hex(24)
                if sid in self._rows or sid in self._retired:
                    raise HTTPException(503, "session_unavailable")
                session = _WorkbenchSession(actor, sid, 1, self)
            else:
                row = self._rows.get(sid)
                if row is None or row[0].actor != actor:
                    raise HTTPException(404, "not_found")
                return row[0]
            self._rows[sid] = session, now + self.IDLE_SECONDS, 0
            return session

    @contextmanager
    def one_shot(self, actor):
        """仅供无会话记忆、无后续取流的同步请求，始终计入在途容量。"""
        if self._on_expire is not None:
            raise ValueError("session_cleanup_required")
        session = self.resolve(actor, None)
        try:
            yield session
        finally:
            with session.lock, self._lock:
                row = self._rows.get(session.sid)
                if row and row[0] is session:
                    del self._rows[session.sid]

    def renew(self, session):
        with self._lock:
            now = monotonic()
            self._expire(now)
            row = self._rows.get(session.sid)
            if row is None or row[0] is not session:
                raise HTTPException(404, "not_found")
            # 调用方已完成版本检查和独占登记。满额后的下一次提交才撤销，
            # 这样最后一次获准的任务仍可完成核验和取流。
            turns = row[2]
            if self._max_turns is not None:
                if turns >= self._max_turns:
                    self._retire(session.sid)
                    raise HTTPException(404, "not_found")
                turns += 1
            self._rows[session.sid] = session, now + self.IDLE_SECONDS, turns
            self._rows.move_to_end(session.sid)

    def remaining(self, session):
        """只读剩余授权时间，不能通过查看当前目标续期。"""
        with self._lock:
            now = monotonic()
            self._expire(now)
            row = self._rows.get(session.sid)
            if row is None or row[0] is not session:
                raise HTTPException(404, "not_found")
            return min(row[1] - now, self.IDLE_SECONDS)

    def current(self, session):
        # 取流和每次工具调用均重检，不能让内部轮询延长会话。
        with self._lock:
            self._expire(monotonic())
            row = self._rows.get(session.sid)
            return row is not None and row[0] is session


def _controls():
    return history._get_client()[get_config().mongo_db_name]["query_sessions"]


def session_for(actor: str, sid: str | None) -> Session:
    try:
        store = _controls()
        if sid is None:
            sid = secrets.token_hex(24)
            store.insert_one({"_id": sid, "actor": actor, "generation": 1, "clears": {}})
            return Session(actor, sid, 1)
        doc = store.find_one({"_id": sid, "actor": actor})
        if doc:
            return Session(actor, sid, doc["generation"])
    except Exception:
        raise HTTPException(503, "session_unavailable") from None
    raise HTTPException(404, "not_found")


def authorize_task(request: Request, task_id: str) -> Session:
    from knowledge.utils.task_utils import owned_query_session
    # 工作台与原站同主机时浏览器可能同时带回两种 Cookie。
    # 只有异站凭据时一律隐藏任务，不检查其签名、任务存在性或触碰原站身份。
    cookie = getattr(request.app.state, "query_cookie", COOKIE)
    if cookie not in request.cookies and (COOKIE in request.cookies or WORKBENCH_COOKIE in request.cookies):
        raise HTTPException(404, "not_found")
    actor = subject(request)
    session = owned_query_session(task_id, getattr(request.app.state, "query_owner", None))
    if not session or session.actor != actor or not session.is_current():
        raise HTTPException(404, "not_found")
    return session


class QueryOrigin(CORSMiddleware):
    """仅对查询相关路径执行同源策略，导入保留既有 CORS。"""

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "")
        if scope["type"] != "http" or not path.startswith(("/query", "/stream/", "/history/", "/status/q_")):
            return await super().__call__(scope, receive, send)
        request = Request(scope)
        expected = os.getenv("QUERY_ORIGIN", "").rstrip("/")
        origin = request.headers.get("origin")
        trusted = f"{request.url.scheme}://{request.url.netloc}"
        secure = request.url.scheme == "https" or request.url.hostname in ("localhost", "127.0.0.1", "::1")
        if (not secure or expected != trusted or origin not in (None, expected)
                or (request.method != "GET" and origin != expected)):
            return await JSONResponse({"detail": "origin_denied"}, 403)(scope, receive, send)

        async def private(message):
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message)["Cache-Control"] = "private, no-store"
            await send(message)
        return await self.app(scope, receive, private)


def clear_session(session: Session, request: Request, clear_messages, read_messages):
    """先原子撤销，再按原代次补偿。已成功的请求只读已有收据。"""
    from knowledge.tools.chat_memory_utils import clear_summary, clear_fragments
    from knowledge.utils.task_utils import revoke_queues

    key = request.headers.get("Idempotency-Key", "")
    match = request.headers.get("If-Match", "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", key) or not re.fullmatch(r'[1-9][0-9]{0,17}|"[1-9][0-9]{0,17}"', match):
        raise HTTPException(400, "clear_precondition_required")
    expected = int(match.strip('"'))
    request_id = hashlib.sha256(key.encode()).hexdigest()
    where = {"_id": session.sid, "actor": session.actor}
    with session.lock:
        try:
            store = _controls()
            doc = store.find_one(where)
            if not doc:
                raise HTTPException(404, "not_found")
            generation = doc["generation"]
            clears = doc["clears"]

            def persist(previous):
                result = store.update_one({**where, "generation": previous}, {
                    "$set": {"generation": generation, "clears": clears}})
                if not result.matched_count:
                    raise HTTPException(409, "generation_conflict")

            receipt = clears.get(request_id)
            if receipt is None and expected != generation:
                raise HTTPException(409, "generation_conflict")
            if receipt is not None and expected != receipt["from"]:
                raise HTTPException(409, "key_conflict")

            # 控制表可能已提交却丢失确认。先停发旧流，重试也仅撤销原代次。
            target = Session(session.actor, session.sid, expected)
            revoke_queues(target)
            if receipt is None:
                receipt = clears[request_id] = {"from": generation, "deleted_count": 0,
                                                "pending": ["messages", "summary", "fragments"]}
                generation += 1
                persist(expected)
            scope = target.scope
            for part in list(receipt["pending"]):
                try:
                    if part == "messages":
                        receipt["deleted_count"] += clear_messages(scope)
                        if read_messages(scope, limit=1):
                            raise RuntimeError
                    elif part == "summary":
                        clear_summary(scope)
                    else:
                        clear_fragments(scope)
                    receipt["pending"].remove(part)
                except Exception:
                    pass  # 保留待清理项，响应 202，原键重试。
                persist(generation)
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(503, "clear_unavailable") from None
    pending = bool(receipt["pending"])
    return JSONResponse({"message": "Cleanup pending" if pending else "History cleared",
                         "status": "pending" if pending else "completed",
                         "generation": generation, "deleted_count": receipt["deleted_count"]},
                        status_code=202 if pending else 200)


def install_safe_errors(app):
    from fastapi.exceptions import RequestValidationError
    from fastapi.exception_handlers import request_validation_exception_handler

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        if request.url.path.startswith(("/query", "/stream/", "/history/", "/status/q_")):
            return JSONResponse({"detail": "invalid_request"}, status_code=422)
        return await request_validation_exception_handler(request, exc)
