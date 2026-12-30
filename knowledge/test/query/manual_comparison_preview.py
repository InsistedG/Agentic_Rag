"""只读手册对照。运行在独立回环进程，启动后仅返回已核验的五个页面。"""
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, Response
from starlette.exceptions import HTTPException

from . import agent_preview


PORT = 18769
_PATH = "/front/compare.html"
_CASES = ("D2", "D1", "D3", "D5", "compare")
_HEADERS = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; "
                               "script-src 'none'; connect-src 'none'; frame-ancestors 'none'; "
                               "base-uri 'none'; form-action 'none'",
}


def create_preview(patch, origin):
    if type(origin) is not str or origin != f"http://127.0.0.1:{PORT}":
        raise ValueError("invalid_preview_origin")
    from .manual_comparison_data import load_reports
    from .manual_comparison_page import render

    reports = load_reports()
    pages = {f"case={case}".encode("ascii"): render(reports, case) for case in _CASES}
    if not all(type(html) is str and html.strip() for html in pages.values()):
        raise ValueError("invalid_comparison_page")
    pages[b""] = pages[b"case=D2"]
    app = FastAPI(openapi_url=None, redirect_slashes=False)

    @app.exception_handler(HTTPException)
    async def error(request, exc):
        # 未知路径与参数只返回状态码，禁止回显输入或为尾斜杠生成重定向。
        return Response(status_code=exc.status_code, headers={**_HEADERS, **(exc.headers or {})})

    @app.get(_PATH)
    async def show(request: Request):
        if request.scope["raw_path"] != _PATH.encode("ascii"):
            raise HTTPException(404)
        headers = request.headers
        if headers.getlist("host") != [f"127.0.0.1:{PORT}"]:
            raise HTTPException(400)
        refs = headers.getlist("referer")
        if (headers.getlist("origin") not in ([], [origin])
                or headers.getlist("sec-fetch-site") not in ([], ["none"], ["same-origin"])
                or len(refs) > 1 or refs and not refs[0].startswith(origin + "/")):
            raise HTTPException(403)
        # 按原始字节匹配固定链接，不解释重复参数、百分号编码或额外参数。
        query = request.scope["query_string"]
        if (query not in pages or headers.getlist("content-length") not in ([], ["0"])
                or "transfer-encoding" in headers):
            raise HTTPException(400)
        return HTMLResponse(pages[query], headers=_HEADERS)

    return app


def main():
    agent_preview.serve(create_preview, PORT, 86400)


if __name__ == "__main__":
    main()
