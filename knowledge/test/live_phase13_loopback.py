"""TEST-516 / SC-516 · 仅限本机的真实 HTTP 分片、取消与异常恢复实验。"""
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import socket
import sys
from threading import Event, Thread
from time import perf_counter, sleep
from unittest.mock import patch

import httpx

from knowledge.services import live_transport


def _body():
    return json.dumps(dict(object="chat.completion",choices=[dict(index=0,finish_reason="stop",
        message=dict(role="assistant",content="{}"))], usage=dict(prompt_tokens=12,completion_tokens=3,
        total_tokens=15,prompt_cache_hit_tokens=5,prompt_cache_miss_tokens=7))).encode()


class _Server(ThreadingHTTPServer):
    def handle_error(self, request, address):
        if not isinstance(sys.exception(), (ConnectionError,OSError)):
            super().handle_error(request,address)


class _Local(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self,*args):
        pass

    def do_POST(self):
        if self.headers.get("Authorization") or self.path!="/chat/completions":
            self.send_error(400)
            return
        mode = self.rfile.read(int(self.headers.get("Content-Length","0"))).decode()
        self.server.seen[mode] += 1
        if mode=="headers":
            sleep(.65)
        if mode=="redirect":
            self.send_response(307)
            self.send_header("Location","/never")
            self.send_header("Content-Length","0")
            self.end_headers()
            return
        if mode=="heartbeats":
            self.send_response(200)
            self.send_header("Transfer-Encoding","chunked")
            self.end_headers()
            try:
                for _ in range(80):
                    self.wfile.write(b"1\r\n \r\n")
                    self.wfile.flush()
                    sleep(.025)
                self.wfile.write(b"0\r\n\r\n")
            except OSError:
                self.server.disconnected.set()
            return
        data = _body()
        self.send_response(200)
        self.send_header("Content-Length",str(len(data)))
        self.end_headers()
        self.wfile.write(data[:20] if mode=="cut" else data)
        self.wfile.flush()
        if mode=="cut":
            self.close_connection=True
            self.connection.shutdown(socket.SHUT_RDWR)


def run():
    server = _Server(("127.0.0.1",0),_Local)
    server.seen, server.disconnected = Counter(), Event()
    thread = Thread(target=server.serve_forever,daemon=True)
    thread.start()
    url = httpx.URL(f"http://127.0.0.1:{server.server_port}/chat/completions")
    steps = [("normal","ok"), ("heartbeats","body_timeout"), ("normal","ok"),
             ("headers","header_timeout"), ("normal","ok"), ("cut","interrupted"),
             ("normal","ok"), ("redirect","redirect")]
    rows = []
    try:
        # 独立进程内测试专用地址，未初始化 SDK，未读取配置或密钥。
        with patch.object(live_transport,"ENDPOINT",url), httpx.Client(
                transport=live_transport.InferenceTransport(),trust_env=False,follow_redirects=False) as client:
            for mode,expected in steps:
                start = perf_counter()
                try:
                    client.post(url,headers={"host":"127.0.0.1"},content=mode.encode(),
                                timeout=.21 if mode in ("heartbeats","headers") else 2.)
                except httpx.HTTPError:
                    pass
                elapsed = round((perf_counter()-start)*1000,3)
                event = client._transport.events[-1]
                allowed = ("protocol","read_error","incomplete") if mode=="cut" else (expected,)
                if (event["outcome"] not in allowed or not event["sent"] or event["ms"]<=0
                        or expected.endswith("_timeout") and not 170<=elapsed<500
                        or mode=="heartbeats" and not server.disconnected.wait(1.3)):
                    raise RuntimeError("unexpected_transport")
                rows.append(dict(mode=mode, wall_ms=elapsed, **{k:event[k] for k in (
                    "status","outcome","head_ms","ms")}))
        if server.seen != Counter(k for k,_ in steps):
            raise RuntimeError("unexpected_dispatch")
        return dict(requests=sum(server.seen.values()),body_disconnected=server.disconnected.is_set(),rows=rows)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(3)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--loopback-only",action="store_true",required=True)
    parser.parse_args()
    print(json.dumps(run(),allow_nan=False))
