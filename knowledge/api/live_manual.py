"""独立回环服务。仅显式启动时加载真实模型和 VMware 配置。"""
import argparse
import asyncio
import json
import logging
import os
from pathlib import Path
import re
import secrets
from hashlib import sha256
from threading import Event, Lock

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from starlette.concurrency import run_in_threadpool


HOST, PORT = "127.0.0.1", 18781
ORIGIN = f"http://{HOST}:{PORT}"


_STAGES = frozenset(("识别问题", "路径与取证", "规划商品与依赖", "快速查证", "证据融合与重排", "核对必要条件",
                     "复核条件 1", "复核条件 2", "重排剩余任务", "定向补查 1", "定向补查 2",
                     "整理可见证据", "逐项核验原文", "复核独立条目"))


def deepseek():
    import httpx
    from langchain_openai import ChatOpenAI
    from knowledge.services.live_transport import InferenceTransport

    key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if not key:
        raise ValueError("missing_deepseek_key")
    return ChatOpenAI(
        api_key=key, base_url="https://api.deepseek.com", model="deepseek-flash",
        temperature=0, timeout=14, max_retries=0, use_responses_api=False,
        http_client=httpx.Client(transport=InferenceTransport(), trust_env=False, timeout=14,
                                 follow_redirects=False),
        extra_body={"thinking": {"type": "disabled"}}, model_kwargs={"response_format": {"type": "json_object"}},
    )


def create_app(service, *, devices=None, run_store=None):
    from knowledge.services.live_manual_service import check_selection

    page = (Path(__file__).resolve().parents[1] / "front" / "live_manual.html").read_text(encoding="utf8")
    from contextlib import asynccontextmanager, suppress
    from knowledge.services.live_health import Health
    from knowledge.processor.query_process.agent.telemetry import trace
    health = Health()
    service.health = health

    async def purge():
        while True:
            try:
                await run_in_threadpool(run_store.purge)
            except Exception:
                health.fault("cleanup")
            await asyncio.sleep(60)

    @asynccontextmanager
    async def lifespan(app):
        task = asyncio.create_task(purge()) if run_store else None
        try:
            yield
        finally:
            if task:
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
            health.observer.close()
            # 同一个同步客户端由规划、工具和复核共享。退出时归还连接池。
            root = getattr(getattr(service, "client", None), "root_client", None)
            if root is not None:
                await run_in_threadpool(root.close)

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)

    @app.get("/api/health")
    async def readiness(request: Request):
        if request.query_params or request.headers.get("sec-fetch-site", "same-origin") != "same-origin":
            return error(403)
        return dict(recovery=run_store is not None, busy=lock.locked(), **health.summary())
    lock = Lock()
    profiles = None
    if devices is not None:
        try:
            from knowledge.processor.query_process.memory.profile_memory import ProfileMemory
            profiles = ProfileMemory(devices)
        except Exception as exc:
            logging.warning("长期记忆初始化失败 %s", type(exc).__name__)

    def error(code):
        return JSONResponse({"error": code}, status_code=code)

    @app.middleware("http")
    async def local(request, call_next):
        if (request.headers.get("host") != f"{HOST}:{PORT}"
                or request.headers.get("origin", ORIGIN) != ORIGIN
                or request.method == "POST" and request.headers.get("origin") != ORIGIN):
            return error(403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
            "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.get("/front/chat.html", response_class=HTMLResponse)
    async def index():
        return page

    @app.get("/api/products")
    async def products():
        return list(service.catalog)

    @app.api_route("/api/manual-devices", methods=["GET", "POST"])
    async def preferences(request: Request):
        from knowledge.processor.query_process.memory.device_memory import TTL, StaleVersion

        if devices is None:
            return error(503)
        cookie = "manual_devices"
        writing = request.method == "POST"
        if request.headers.get("sec-fetch-site", "same-origin") != "same-origin" or request.query_params:
            return error(403)
        profile = devices.verify(request.cookies.get(cookie, ""))
        issued = profile is None
        if issued:
            if writing:
                return error(403)
            profile = secrets.token_hex(32)
        owner = sha256(("manual-devices:" + profile).encode()).hexdigest()
        if writing:
            try:
                if (request.headers.get("content-type", "").split(";")[0] != "application/json"
                        or not 0 < int(request.headers.get("content-length", "0")) <= 2048):
                    return error(400)
                data = json.loads(await request.body())
                if type(data) is not dict or set(data) != {"version", "items"}:
                    return error(400)
            except (TypeError, ValueError, RecursionError):
                return error(400)
        if not lock.acquire(blocking=False):
            return error(429)
        try:
            if writing:
                result = await run_in_threadpool(devices.change, owner, data["version"], data["items"])
            else:
                result = await run_in_threadpool(devices.read, owner)
            reply = JSONResponse(result)
            if issued or writing:
                reply.set_cookie(cookie, devices.issue(profile), path="/api/manual-devices", max_age=TTL,
                                 httponly=True, samesite="strict")
            return reply
        except StaleVersion:
            return error(409)
        except ValueError:
            return error(400 if writing else 503)
        except Exception:
            return error(503)
        finally:
            lock.release()

    def profile_request(owner, data, asking):
        from knowledge.processor.query_process.memory.device_memory import StaleVersion
        from knowledge.processor.query_process.memory.manager import check_version
        from knowledge.processor.query_process.memory.profile_facts import SENSITIVE

        if data is None:
            return profiles.overview(owner)
        version = data.get("version")
        check_version(version)
        if asking:
            if set(data) != {"items", "question", "version"}:
                raise ValueError("invalid_payload")
            check_selection(service.catalog, data["items"], data["question"])
            if SENSITIVE.search(data["question"]):
                raise ValueError("private_question")
            return service.personalized(profiles, owner, version, data["items"], data["question"])
        action = data.get("action")
        fields = {"edit": {"field", "value"}, "forget": {"field"}, "extract": {"text"},
                  "enable": set(), "clear": set(), "disable": set()}
        if type(action) is not str or action not in fields or set(data) != fields[action] | {"version", "action"}:
            raise ValueError("invalid_action")
        changes = None
        if action in ("edit", "forget"):
            if type(data["field"]) is not str:
                raise ValueError("invalid_field")
            changes = {data["field"]: data.get("value")}
        if action == "extract":
            text = data["text"]
            if (type(text) is not str or not 1 <= len(text) <= 300 or not text.isprintable()
                    or not text.strip() or SENSITIVE.search(text)):
                raise ValueError("invalid_statement")
            current = profiles.read(owner)
            if current["version"] != version:
                raise StaleVersion
            if not current["enabled"]:
                raise PermissionError
            try:
                changes, usage = service.extract_profile(text)
            except Exception:
                raise RuntimeError("extraction_unavailable") from None
            view = profiles.change(owner, version, "learn", changes) if changes else current
            return {**view, "matched": list(changes), "extraction_usage": usage}
        return profiles.change(owner, version, action, changes)

    @app.api_route("/api/profile", methods=["GET", "POST"])
    @app.post("/api/profile/ask")
    async def profile_api(request: Request):
        from knowledge.processor.query_process.memory.device_memory import StaleVersion, TTL
        from knowledge.processor.query_process.agent.model import _unique

        if profiles is None:
            return error(503)
        if request.headers.get("sec-fetch-site", "same-origin") != "same-origin" or request.query_params:
            return error(403)
        cookie = "shopping_profile"
        purpose = b"shopping-profile:"
        subject = devices.verify(request.cookies.get(cookie, ""), purpose=purpose)
        writing = request.method == "POST"
        asking = request.url.path == "/api/profile/ask"
        if subject is None and writing:
            return error(403)
        subject = subject or secrets.token_hex(32)
        owner = sha256(purpose + subject.encode("ascii")).hexdigest()
        data = None
        if writing:
            try:
                if (request.headers.get("content-type", "").split(";")[0] != "application/json"
                        or not 0 < int(request.headers.get("content-length", "0")) <= 4096):
                    return error(400)
                data = json.loads(await request.body(), object_pairs_hook=_unique)
                if type(data) is not dict:
                    return error(400)
            except (TypeError, ValueError, RecursionError):
                return error(400)
        if not lock.acquire(blocking=False):
            return error(429)
        try:
            result = await run_in_threadpool(profile_request, owner, data, asking)
            reply = JSONResponse(result)
            if not asking or result["memory"]["status"] == "updated":
                reply.set_cookie(cookie, devices.issue(subject, purpose=purpose), path="/api/profile",
                                 max_age=TTL, httponly=True, samesite="strict")
            return reply
        except StaleVersion:
            return error(409)
        except PermissionError:
            return error(403)
        except ValueError as exc:
            return error(400 if str(exc) in {"invalid_payload", "invalid_action", "private_question",
                         "invalid_field", "invalid_fact", "invalid_fields", "invalid_memory_version",
                         "invalid_statement", "invalid_query"} else 503)
        except Exception:
            return error(503)
        finally:
            lock.release()

    @app.post("/api/agent")
    @app.post("/api/profile/agent")
    async def agent(request: Request):
        from knowledge.processor.query_process.agent.model import _unique
        from knowledge.processor.query_process.memory.device_memory import StaleVersion
        from knowledge.processor.query_process.memory.manager import check_version

        if request.query_params or request.headers.get("sec-fetch-site", "same-origin") != "same-origin":
            return error(403)
        personalized = request.url.path == "/api/profile/agent"
        if personalized:
            if profiles is None:
                return error(503)
            purpose = b"shopping-profile:"
            subject = devices.verify(request.cookies.get("shopping_profile", ""), purpose=purpose)
            if not subject:
                return error(403)
            owner = sha256(purpose + subject.encode("ascii")).hexdigest()
        try:
            if (request.headers.get("content-type", "").split(";")[0] != "application/json"
                    or not 0 < int(request.headers.get("content-length", "0")) <= 4096):
                return error(400)
            body = await request.body()
            if len(body) > 4096:
                return error(400)
            data = json.loads(body, object_pairs_hook=_unique)
            fields = {"items", "question", "version"} if personalized else {"items", "question"}
            if type(data) is not dict or set(data) != fields:
                return error(400)
            items, question = data["items"], data["question"]
            check_selection(service.catalog, items, question, agent=True)
            if personalized:
                check_version(data["version"])
        except (ValueError, TypeError, RecursionError):
            return error(400)

        loop = asyncio.get_running_loop()
        cancelled = Event()
        queue = asyncio.Queue()

        def emit(payload):
            if not cancelled.is_set():
                loop.call_soon_threadsafe(queue.put_nowait, payload)

        def progress(stage):
            if stage in _STAGES:
                emit(dict(type="progress", stage=stage))

        def worker():
            with trace(health.observer):
                send_result()

        def send_result():
            try:
                options = dict(progress=progress, cancelled=cancelled)
                if personalized:
                    result = service.personalized(profiles, owner, data["version"], items, question,
                                                  agent_options=options)
                else:
                    result = service.agent_query(items, question, **options)
                emit(dict(type="result", data=result))
            except StaleVersion:
                emit(dict(type="error", code=409))
            except PermissionError:
                emit(dict(type="error", code=403))
            except Exception as exc:
                health.fault("query")
                emit(dict(type="error", code=503))
            finally:
                lock.release()

        async def stream():
            try:
                while True:
                    try:
                        packet = await asyncio.wait_for(queue.get(), timeout=1.)
                    except asyncio.TimeoutError:
                        yield ": keepalive\n\n"
                        continue
                    yield "data: " + json.dumps(packet, ensure_ascii=False, allow_nan=False) + "\n\n"
                    if packet["type"] != "progress":
                        break
            finally:
                cancelled.set()

        if not lock.acquire(blocking=False):
            return error(429)
        started = False
        try:
            if personalized:
                current = await run_in_threadpool(profiles.overview, owner)
                if current["version"] != data["version"]:
                    return error(409)
                if not current["enabled"]:
                    return error(403)
            response = StreamingResponse(stream(), media_type="text/event-stream",
                                         headers={"X-Accel-Buffering": "no"})
            loop.run_in_executor(None, worker)
            started = True
            return response
        except Exception:
            return error(503)
        finally:
            if not started:
                lock.release()

    @app.post("/api/ask")
    async def ask(request: Request):
        try:
            if (request.headers.get("content-type", "").split(";")[0] != "application/json"
                    or not 0 < int(request.headers.get("content-length", "0")) <= 4096):
                return error(400)
            data = json.loads(await request.body())
            if type(data) is not dict or set(data) != {"items", "question"}:
                return error(400)
            check_selection(service.catalog, data["items"], data["question"])
        except (TypeError, ValueError, RecursionError):
            return error(400)
        if not lock.acquire(blocking=False):
            return error(429)
        try:
            return await run_in_threadpool(service.query, data["items"], data["question"])
        except Exception as exc:
            logging.warning("查询未完成 %s", type(exc).__name__)
            return error(503)
        finally:
            lock.release()

    if run_store is not None:
        from knowledge.api.live_runs import mount
        mount(app, service, run_store, devices, profiles, lock)
    return app


def _check_services(cfg):
    from minio import Minio
    from pymongo import MongoClient
    from urllib3 import PoolManager

    with MongoClient(cfg["MONGO_URL"], serverSelectionTimeoutMS=4000, timeoutMS=5000) as mongo:
        mongo.admin.command("ping")
    endpoint = cfg["MINIO_ENDPOINT"]
    store = Minio(endpoint.split("://")[-1].rstrip("/"), cfg["MINIO_ACCESS_KEY"], cfg["MINIO_SECRET_KEY"],
                  secure=endpoint.startswith("https://"), http_client=PoolManager(timeout=5, retries=False))
    store.list_buckets()


def connect(config, *, retrieval_only=False):
    """读取允许的字段，不导入旧模型、Web 或历史写入配置。"""
    from dotenv import dotenv_values

    if type(retrieval_only) is not bool:
        raise ValueError("invalid_retrieval_mode")

    cfg = dotenv_values(config, interpolate=False)
    for name in ("BGE_M3_PATH", "BGE_RERANKER_LARGE"):
        if not cfg.get(name) or not Path(cfg[name]).is_dir():
            raise ValueError("missing_local_bge")
    for name in ("BGE_M3_PATH", "BGE_DEVICE", "BGE_FP16", "BGE_RERANKER_LARGE", "BGE_RERANKER_DEVICE",
                 "BGE_RERANKER_FP16", "MILVUS_URL", "CHUNKS_COLLECTION"):
        if cfg.get(name):
            os.environ[name] = cfg[name]
    from neo4j import GraphDatabase, READ_ACCESS, Query
    from knowledge.processor.query_process.config import QueryConfig
    from knowledge.processor.query_process.retrieval.registry import Registry
    from knowledge.services.live_manual_service import LiveManualService
    from knowledge.tools.embedding_utils import generate_hybrid_embeddings
    from knowledge.tools.milvus_utils import get_milvus_client
    from knowledge.tools.reranker_utils import get_reranker_model

    model = None if retrieval_only else deepseek()
    _check_services(cfg)
    graph = GraphDatabase.driver(cfg["NEO4J_URI"], auth=(cfg["NEO4J_USERNAME"], cfg["NEO4J_PASSWORD"]),
                                 connection_timeout=4, connection_acquisition_timeout=5, max_transaction_retry_time=0)

    def read_session():
        return graph.session(database=cfg["NEO4J_DATABASE"], default_access_mode=READ_ACCESS)

    def confirm(keys):
        with read_session() as session:
            rows = session.run(Query("UNWIND $rows AS row MATCH (c:Chunk {id:row.id, item_name:row.item}) "
                                     "RETURN DISTINCT c.item_name AS item, c.id AS id", timeout=4),
                               rows=[{"item": item, "id": cid} for item, cid in keys])
            return {(row["item"], row["id"]) for row in rows}

    graph.verify_connectivity()
    milvus = get_milvus_client(cfg["MILVUS_URL"])
    rows = milvus.query(cfg["CHUNKS_COLLECTION"], filter="", output_fields=["item_name"], limit=16384, timeout=6)
    catalog = sorted({r["item_name"] for r in rows if re.fullmatch(
        r"(?:华为|HUAWEI |RS PRO |Aolynk |Brother |迅饶)[\w .+()-]{1,95}", r["item_name"])})
    if not catalog:
        raise RuntimeError("no_manuals")
    print(f"VM_READY products={len(catalog)}", flush=True)
    vector = generate_hybrid_embeddings(["显示器 HDMI 连接"])
    if len(vector["dense"][0]) != 1024 or not vector["sparse"][0]:
        raise RuntimeError("invalid_bge")
    ranker = get_reranker_model()
    if ranker is None or len(ranker.compute_score([["连接", "显示器"], ["连接", "键盘"]])) != 2:
        raise RuntimeError("invalid_reranker")
    print("BGE_READY", flush=True)
    registry = Registry(QueryConfig(chunks_collection=cfg["CHUNKS_COLLECTION"], long_term_memory_enabled=False,
                                    entity_name_collection=cfg.get("ENTITY_NAME_COLLECTION") or "kb_graph_entity_names_v2",
                                    kg_max_total_chunks=16, hyde_search_limit=16,
                                    web_public_queries=(), use_search_limits=True, embedding_search_limit=16,
                                    rrf_max_results=16, rerank_min_top_k=10, rerank_max_top_k=12))
    # HyDE 返回假设段落，不能继承强制 JSON 对象的输出格式。
    return LiveManualService(catalog, registry, model, confirm, read_session=read_session,
                             hyde_client=None if retrieval_only else model.model_copy(update={"model_kwargs": {}}))


def main():
    import uvicorn

    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--memory-dir", type=Path)
    parser.add_argument("--run-dir", type=Path)
    args = parser.parse_args()
    os.environ.update(PYTHON_DOTENV_DISABLED="1", HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
                      LANGSMITH_TRACING="false", LANGCHAIN_TRACING_V2="false", LANGCHAIN_TRACING="false")
    for name in list(os.environ):
        if name.lower().endswith("_proxy"):
            os.environ.pop(name, None)
    logging.disable(logging.ERROR)
    try:
        service = connect(args.config)
        devices = None
        if args.memory_dir:
            try:
                from knowledge.processor.query_process.memory.mem0_devices import open_devices
                devices = open_devices(args.memory_dir, service.catalog)
                print("MEM0_READY", flush=True)
            except Exception as exc:
                print("MEM0_UNAVAILABLE", type(exc).__name__, flush=True)
        jobs = None
        if args.run_dir:
            try:
                from importlib.metadata import version
                from cryptography.fernet import Fernet
                from langgraph.checkpoint.sqlite import SqliteSaver
                from knowledge.processor.query_process.recovery.live_store import LiveStore
                if (version("langgraph"), version("langgraph-checkpoint"), version("langgraph-checkpoint-sqlite")) != (
                        "1.2.2", "4.1.1", "3.1.1"):
                    raise RuntimeError("unverified_checkpoint")
                args.run_dir.mkdir(parents=True, exist_ok=True)
                jobs = LiveStore(args.run_dir / "manual-runs-v1.db")
                jobs.purge()
                print("RECOVERY_READY", flush=True)
            except Exception:
                jobs = None
                print("RECOVERY_UNAVAILABLE", flush=True)
        app = create_app(service, devices=devices, run_store=jobs)
    except Exception as exc:
        raise SystemExit(f"START_FAILED {type(exc).__name__}") from None
    try:
        uvicorn.run(app, host=HOST, port=PORT, access_log=False, proxy_headers=False, log_level="critical")
    finally:
        if devices is not None:
            devices.close()


if __name__ == "__main__":
    main()
