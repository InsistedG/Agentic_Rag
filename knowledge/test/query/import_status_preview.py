"""只读导入预览。浏览器内模拟传输，不装配任何业务路由或存储。"""
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import agent_preview


PORT = 18768
_CONTROLS = """
<section class="cases" aria-label="导入演示">
    <p><strong>本机模拟</strong> · 仅使用合成手册，不上传文件，也不写入数据库。</p>
    <p>点击样例查看处理进度。可以同时试多个样例，刷新页面即可清空。</p>
    <button data-case="success">正常完成 · PDF</button>
    <button data-case="failed">写入未确认 · MD</button>
    <button data-case="offline">状态中断 · ZIP</button>
</section>
<div id="dropZone" hidden><input id="fileInput" type="file" disabled></div>
<style>
.cases { line-height: 1.6; color: #cbd5e1 }
.cases strong { color: #7dd3fc }
.cases button { background: #1e3a54; border: 1px solid #5489ab; color: #f8fafc;
  cursor: pointer; font: inherit; margin: 4px 6px 4px 0; padding: 9px 14px; border-radius: 8px }
.cases button:hover, .cases button:focus-visible { background:#075985 }
</style>
"""
_SIMULATION = """
<script>
(() => {
    // 仅放行本页生成的 File。截获拖放，防止浏览器导航到真实文件。
    for (const event of ['dragover', 'drop']) {
        window.addEventListener(event, e => { e.preventDefault(); e.stopImmediatePropagation(); }, true);
    }
    const files = new WeakMap(), tasks = new Map();
    const names = {success: '双屏接线说明.pdf', failed: '接口参数表.md', offline: '扩展坞手册.zip'};
    for (const button of document.querySelectorAll('button[data-case]')) {
        button.addEventListener('click', () => {
            const kind = button.dataset.case;
            const file = new File(['合成手册示例'.repeat(128)], names[kind]);
            files.set(file, kind);
            uploadFile(file);
        });
    }
    window.fetch = async (url, options = {}) => {
        if (url === location.origin + '/upload' && options.method === 'POST') {
            const file = options.body.get('file');
            const kind = files.get(file);
            if (!kind) throw new Error('synthetic_only');
            files.delete(file);
            const id = crypto.randomUUID();
            tasks.set(location.origin + '/status/' + id, {kind, step: 0});
            return Response.json({task_id: id});
        }
        const task = tasks.get(url);
        if (!task || (options.method || 'GET') !== 'GET') throw new Error('unknown_task');
        const steps = ['entry_node', 'Markdown图片处理', '文档切分', '主体名称识别',
                       '向量生成', '导入向量数据库', '导入知识图谱'];
        if (task.kind === 'success') steps.splice(1, 0, 'PDF转Markdown');
        if (!task.step++) {
            return Response.json({status:'processing', done_list:steps.slice(0, -2),
                                  running_list:steps.slice(-2, -1), answer:'', error:''});
        }
        if (task.kind === 'offline') {
            if (task.step >= 4) tasks.delete(url);
            throw new Error('simulated_disconnect');
        }
        tasks.delete(url);
        const ok = task.kind === 'success';
        return Response.json({status:ok ? 'completed' : 'failed',
                              done_list:ok ? steps : steps.slice(0, -2), running_list:[], answer:'',
                              error:ok ? '' : '导入失败，请先核对入库情况，避免重复导入'});
    };
})();
</script>
"""


def _page():
    html = (Path(__file__).resolve().parents[2] / "front/import.html").read_text(encoding="utf-8")
    # 保留卡片、原业务脚本和日志。模板变动时拒绝带着真实上传控件启动。
    start = html.index('<div class="upload-area"')
    end = html.index('<div id="fileList"', start)
    html = html[:start] + _CONTROLS + html[end:]
    if html.count('type="file"') != 1 or html.count("</body>") != 1 or "onclick=" in html:
        raise ValueError("unexpected_import_template")
    return html.replace("</body>", _SIMULATION + "</body>")


def create_preview(patch, origin):
    if type(origin) is not str or origin != f"http://127.0.0.1:{PORT}":
        raise ValueError("invalid_preview_origin")
    page = _page()
    app = FastAPI(openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1"])

    @app.get("/front/import.html")
    def show():
        return HTMLResponse(page, headers={
            "Cache-Control": "no-store",
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; "
                                       "script-src 'unsafe-inline'; connect-src 'none'; "
                                       "base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
        })

    return app


def main():
    agent_preview.serve(create_preview, PORT, 86400)


if __name__ == "__main__":
    main()
