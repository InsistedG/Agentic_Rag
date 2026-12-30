"""本机合成设备预检。只返回目录题号或已识别条件，不创建查询会话或向模型传递原文。"""
import re

from fastapi import HTTPException, Request

from .bge_cases import cases


async def _plain_text(request: Request):
    headers = request.headers
    if (len(headers.getlist("origin")) != 1 or len(headers.getlist("host")) != 1):
        raise HTTPException(403, "origin_denied")
    if ("content-encoding" in headers or len(headers.getlist("content-type")) != 1
            or not re.fullmatch(r"text/plain(?:; *charset=utf-8)?", headers["content-type"], re.I | re.ASCII)):
        raise HTTPException(415, "plain_text_required")
    data = bytearray()
    async for part in request.stream():
        if len(data) + len(part) > 800:
            raise HTTPException(413, "question_too_long")
        data.extend(part)

    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(422, "unsupported_question") from None
    if not 1 <= len(text) <= 200 or not text.strip():
        raise HTTPException(422, "unsupported_question")
    return text


def register_confirmation(app, catalog):
    frozen = cases()

    @app.post("/query/resolve")
    async def recognize(request: Request):
        text = await _plain_text(request)
        # 通用目录将数量问题也解析为接口目标。合成手册没有接口总数。
        if "几个" not in text:
            intent = catalog.resolve(text)
            for key, canonical in frozen.items():
                if intent == canonical.model_copy(update={"question": text}):
                    return {"case": key}
        raise HTTPException(422, "unsupported_question")


def register_conditions(app, catalog, choices):
    from knowledge.processor.query_process.agent.routing import display_parts

    @app.post("/query/conditions")
    async def conditions(request: Request):
        text = await _plain_text(request)
        if not catalog.display_options(text, choices):
            raise HTTPException(422, "unsupported_question")
        (_, dock, _, _), resolution, rate = display_parts(text)
        return {"dock": None if dock == "扩展坞" else dock, "resolution": resolution, "rate": rate}
