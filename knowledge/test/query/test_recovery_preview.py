"""隔离恢复页的可见功能和浏览器数据边界。路由行为由 API 测试独立验证。"""
import re
from html.parser import HTMLParser
from pathlib import Path


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = {}
        self.samples = []
        self.resources = []
        path = Path(__file__).with_name("recovery_lab.html")
        self.text = path.read_text(encoding="utf-8")
        self.feed(self.text)
        self.close()

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if "id" in fields:
            assert fields["id"] not in self.ids
            self.ids[fields["id"]] = (tag, fields)
        if fields.get("name") == "sample":
            assert tag == "input" and fields["type"] == "radio"
            self.samples.append(fields["value"])
        if {"src", "srcset", "href", "action"} & fields.keys():
            self.resources.append(tag)


def test_recovery_stream_snapshot():
    """TEST-120 / SC-120 重连只取一个快照，主动关流且无自动重试。"""
    text = Page().text
    assert "/query/runs" in text and "/events" in text
    assert "new EventSource(" in text and ".close()" in text
    assert "addEventListener('snapshot'" in text
    assert "onerror" in text and "setTimeout(" in text and "clearTimeout(" in text
    assert "setInterval(" not in text and "addEventListener('delta'" not in text
    assert "Number.isSafeInteger(" in text and "revision" in text
    assert "过期" in text and "重新读取" in text


def test_recovery_stream_storage():
    """TEST-120 / SC-120 刷新只存校验过的运行标识，不保存回答、会话和凭证。"""
    text = Page().text
    assert "shopkeeper.recovery.v1" in text
    assert "/^r_[0-9a-f]{32}$/" in text
    assert re.findall(r"sessionStorage\.setItem\(([^)]*)\)", text) == ["key, id"]
    assert "sessionStorage.getItem(" in text and "sessionStorage.removeItem(" in text
    for term in ("sessionStorage.clear(", "session_id", "localStorage", "document.cookie",
                 "indexedDB", "user_id", "api_key", "console."):
        assert term not in text


def test_recovery_page_flow():
    """TEST-121 / SC-121 预置样例、默认暂停、独立提交与显式取消或恢复。"""
    page = Page()
    assert page.samples == ["d1", "d2", "a1", "fault"]
    assert "checked" in page.ids["pause"][1]
    assert page.ids["pause"][1]["type"] == "checkbox"
    for name in ("start", "resume", "cancel", "refresh"):
        assert page.ids[name][0] == "button"
    for term in ("掌柜智库", "离线模拟", "合成", "H1", "S1", "S2", "1080p 75Hz", "T1",
                 "恢复任务", "取消任务", "/resume", "/cancel", "已暂停", "已完成", "已取消",
                 "原片", "busy", "disabled"):
        assert term in page.text


def test_recovery_page_privacy():
    """TEST-121 / SC-121 只显示完成后的纯文本，页面无外链，拒绝跨域重定向。"""
    page = Page()
    assert not page.resources
    assert "completed" in page.text and "answer" in page.text
    assert "textContent" in page.text and "replaceChildren" in page.text
    assert '<meta name="referrer" content="same-origin">' in page.text
    assert "connect-src 'self'" in page.text
    for term in ("redirect: 'error'", "cache: 'no-store'", "credentials: 'same-origin'"):
        assert term in page.text
    for term in ("innerHTML", "outerHTML", "insertAdjacentHTML", "@import", "http://", "https://"):
        assert term not in page.text


def test_recovery_page_compact():
    """TEST-121 / SC-121 适配窄屏、长原片标识和键盘，结论在前且不自动滚到最后一条来源。"""
    page = Page()
    assert "width=device-width" in page.text and "@media (max-width:" in page.text
    assert page.ids["notice"][1]["role"] == "status"
    assert page.ids["result"][1]["aria-live"] == "polite"
    for term in ("focus-visible", "overflow-wrap:anywhere", "minmax(0,1fr)",
                 "scrollIntoView(", "block: 'start'"):
        assert term in page.text


def _running_page(latest):
    """Node 仅执行实际页面脚本。替换 DOM、fetch 和 SSE，不启动服务或访问网络。"""
    import json
    import os
    import subprocess

    page = Page()
    script, = re.findall(r"<script>(.*?)</script>", page.text, re.S)
    harness = r"""
    const vm = require('node:vm');
    const input = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
    const id = 'r_' + 'a'.repeat(32);
    const posts = [], reads = [], clicks = {};
    function element(key) {
      return {dataset: {}, children: [], textContent: '',
              addEventListener: (type, fn) => { if (type === 'click') clicks[key] = fn; },
              replaceChildren() { this.children = []; }, append(el) { this.children.push(el); }};
    }
    const dom = Object.fromEntries(input.ids.map(key => [key, element(key)]));
    function data(status) {
      return {run_id:id, status, revision:status === 'running' ? 3 : 4,
              answer:status === 'completed' ? 'OK' : ''};
    }
    const browser = {
      document: {getElementById:key => dom[key], createElement:element, querySelector:()=>({value:'d2'})},
      window: {addEventListener() {}}, sessionStorage: {getItem:()=>id},
      matchMedia: ()=>({matches:false}), setTimeout:()=>1, clearTimeout(){},
      AbortSignal: {timeout:()=>null},
      EventSource: class {
        constructor(url) { reads.push(url); }
        close() {}
        addEventListener(type, fn) {
          const current = reads.length === 1 ? 'running' : input.latest;
          queueMicrotask(() => fn({type, data:JSON.stringify(data(current))}));
        }
      },
      fetch: async (url, options) => {
        posts.push([url, options.body]);
        if (posts.length === 1) return {ok:false, status:409};
        return {ok:true, status:200, json:async()=>data('completed')};
      },
    };
    function view() {
      return {state:dom.task.dataset.state, retry:!dom.resume.hidden && !dom.resume.disabled,
              cancel:!dom.cancel.hidden, notice:dom.notice.textContent, title:dom.result.children[0]?.textContent};
    }
    (async () => {
      vm.runInNewContext(input.script, browser, {timeout:1000});
      await new Promise(resolve => setImmediate(resolve));
      const initial = view();
      await Promise.all([clicks.resume(), clicks.resume()]);
      const conflict = view();
      if (conflict.retry) await clicks.resume();
      console.log(JSON.stringify({initial, conflict, final:view(), posts, reads}));
    })();
    """
    env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "WINDIR") if k in os.environ}
    result = subprocess.run(["node", "-e", harness], env=env, check=True, timeout=10,
                            input=json.dumps(dict(ids=list(page.ids), script=script, latest=latest)),
                            encoding="utf-8", capture_output=True)
    return json.loads(result.stdout)


def test_recovery_page_running_retry():
    """TEST-134 / SC-134 恢复进行中的任务，冲突仅重读一次，再次点击才会接管。"""
    result = _running_page("running")
    assert result["initial"]["retry"] and result["initial"]["cancel"]
    conflict = result["conflict"]
    assert conflict["state"] == "running" and conflict["retry"] and conflict["cancel"]
    assert "重新读取" in conflict["notice"] and "稍后" in conflict["notice"]
    path = "/query/runs/r_" + "a" * 32
    assert result["reads"] == [path + "/events"] * 2
    assert result["posts"] == [[path + "/resume", "{}"]] * 2
    assert result["final"]["state"] == "completed" and result["final"]["title"] == "OK"
    assert not result["final"]["retry"] and not result["final"]["cancel"]


def test_recovery_page_running_terminal():
    """TEST-134 / SC-134 竞争方已完成、取消或失败时只呈现最新终态。"""
    for status in ("completed", "cancelled", "failed"):
        result = _running_page(status)
        assert result["conflict"]["state"] == status
        assert len(result["reads"]) == 2 and len(result["posts"]) == 1
        assert not result["final"]["retry"] and not result["final"]["cancel"]
        assert ("title" in result["final"]) == (status == "completed")
