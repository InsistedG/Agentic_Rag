"""回环页显式持久任务。订阅仅观察，派发和补偿必须走独立 POST。"""
import asyncio
from hashlib import sha256
import json
import re
import secrets
import sqlite3

from fastapi import Request
from fastapi.responses import JSONResponse, StreamingResponse
from starlette.concurrency import run_in_threadpool

from knowledge.processor.query_process.agent.model import _unique
from knowledge.processor.query_process.memory.device_memory import StaleVersion
from knowledge.processor.query_process.memory.manager import check_version
from knowledge.processor.query_process.recovery.store import Conflict, Missing
from knowledge.services.live_health import fault
from knowledge.services.live_runs import LiveManager


def mount(app, service, store, devices, profiles, slot):
    working = {}

    def error(status):
        return JSONResponse({"error": status}, status_code=status)

    def actor(request):
        if request.query_params or request.headers.get("sec-fetch-site", "same-origin") != "same-origin":
            raise PermissionError
        personal = request.url.path.startswith("/api/profile/")
        owner = None
        if personal:
            purpose = b"shopping-profile:"
            subject = profiles and devices.verify(request.cookies.get("shopping_profile", ""), purpose=purpose)
            if not subject:
                raise PermissionError
            owner = sha256(purpose + subject.encode("ascii")).hexdigest()
        cookie = "profile_runs" if personal else "manual_runs"
        key = request.cookies.get(cookie, "")
        if not re.fullmatch("[a-f0-9]{64}", key):
            if request.method != "GET" or request.path_params:
                raise PermissionError
            key = secrets.token_hex(32)
        return LiveManager(service, store, key, profiles if personal else None, owner), cookie, key

    async def watch(manager, rid, view):
        previous = None
        while True:
            state = (view["revision"], view["status"])
            # 终态落库后等待当前工作线程退出，避免下一动作误报繁忙。
            if state[1] != "running" and rid in working:
                await asyncio.sleep(.05)
            elif state != previous:
                yield "data: " + json.dumps(view, ensure_ascii=False, allow_nan=False) + "\n\n"
                if state[1] != "running":
                    return
                previous = state
            else:
                await asyncio.sleep(.25)
            try:
                view = await run_in_threadpool(manager.snapshot, rid)
            except Exception:
                yield 'data: {"status":"unavailable"}\n\n'
                return

    async def dispatch(manager, rid, action):
        def worker():
            try:
                manager.work(rid, pause_after=1 if action == "plan" else None, lease=lease)
            except (sqlite3.Error, OSError):
                fault(service, "storage")
            except Exception:
                # 不把异常、任务内容或身份传给订阅者，状态由持久库裁决。
                pass
            finally:
                working.pop(rid, None)
                slot.release()

        lease = await run_in_threadpool(store.claim, manager.key, rid)
        working[rid] = True
        try:
            asyncio.get_running_loop().run_in_executor(None, worker)
        except Exception:
            working.pop(rid, None)
            await run_in_threadpool(store.finish, lease, failed=True)
            raise
        return JSONResponse({"run_id": rid}, status_code=202)

    @app.api_route("/api/runs", methods=["GET", "POST"])
    @app.api_route("/api/profile/runs", methods=["GET", "POST"])
    @app.api_route("/api/runs/{rid}/{action}", methods=["GET", "POST"])
    @app.api_route("/api/profile/runs/{rid}/{action}", methods=["GET", "POST"])
    async def handle(request: Request):
        held = False
        try:
            mgr, cookie, key = actor(request)
            rid = request.path_params.get("rid")
            action = request.path_params.get("action")
            if rid and not re.fullmatch(r"r_[a-f0-9]{32}", rid):
                return error(404)
            if request.method == "GET":
                if not rid:
                    reply = JSONResponse({"ttl": store.ttl})
                    reply.set_cookie(cookie, key, path=request.url.path, httponly=True, samesite="strict")
                    return reply
                if action != "events":
                    return error(405)
                view = await run_in_threadpool(mgr.snapshot, rid)
                return StreamingResponse(watch(mgr, rid, view), media_type="text/event-stream",
                                         headers={"X-Accel-Buffering": "no"})
            if not rid:
                if (request.headers.get("content-type", "").split(";")[0] != "application/json"
                        or not 0 < int(request.headers.get("content-length", "0")) <= 4096):
                    return error(400)
                raw = await request.body()
                body = json.loads(raw, object_pairs_hook=_unique)
                expected = {"items", "question", "version"} if mgr.profile else {"items", "question"}
                if len(raw) > 4096 or type(body) is not dict or set(body) != expected:
                    return error(400)
                if mgr.profile:
                    check_version(body["version"])
                return {"run_id": await run_in_threadpool(mgr.reserve, body)}
            if request.headers.get("content-length","0") != "0" or "transfer-encoding" in request.headers:
                return error(400)
            if action == "cancel":
                return await run_in_threadpool(mgr.cancel, rid)
            if action not in ("plan", "continue", "compensate"):
                return error(405)
            held = slot.acquire(blocking=False)
            if not held:
                return error(429)
            if action == "compensate":
                return await run_in_threadpool(mgr.compensate, rid)
            reply = await dispatch(mgr, rid, action)
            held = False
            return reply
        except Missing:
            return error(404)
        except PermissionError:
            return error(403)
        except (Conflict, StaleVersion):
            return error(409)
        except (ValueError, TypeError, RecursionError):
            return error(400)
        except (sqlite3.Error, OSError):
            fault(service, "storage")
            return error(503)
        except Exception:
            return error(503)
        finally:
            if held:
                slot.release()
