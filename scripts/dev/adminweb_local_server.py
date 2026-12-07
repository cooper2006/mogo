#!/usr/bin/env python3
"""admin-web 本地视觉验证用静态服务 + API 代理。

- `/admin/...` 走本地构建产物（dist 挂到 /admin 前缀下）
- `/admin-api/...` 反向代理到网关的 admin-api（http://127.0.0.1:3000）

用法：
    python3 scripts/dev/adminweb_local_server.py <dist_dir> <port>
"""

import http.client
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


DIST_DIR = sys.argv[1] if len(sys.argv) > 1 else "apps/admin-web/dist"
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 8900
UPSTREAM_HOST = "127.0.0.1"
UPSTREAM_PORT = 3000

MIME = {
    ".html": "text/html; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".png": "image/png",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
    ".map": "application/json",
}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # 静默
        pass

    def _proxy(self, method: str):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else None
        conn = http.client.HTTPConnection(UPSTREAM_HOST, UPSTREAM_PORT, timeout=30)
        headers = {
            k: v
            for k, v in self.headers.items()
            if k.lower() not in ("host", "content-length", "connection")
        }
        headers["Host"] = f"{UPSTREAM_HOST}:{UPSTREAM_PORT}"
        if body is not None:
            headers["Content-Length"] = str(len(body))
        conn.request(method, self.path, body=body, headers=headers)
        resp = conn.getresponse()
        data = resp.read()
        self.send_response(resp.status)
        for key, value in resp.getheaders():
            if key.lower() in ("transfer-encoding", "content-length", "connection"):
                continue
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
        conn.close()

    def _serve_static(self):
        root = os.path.abspath(DIST_DIR)
        rel = self.path.split("?", 1)[0]
        if rel.startswith("/admin"):
            rel = rel[len("/admin"):] or "/"
        if rel.endswith("/"):
            rel += "index.html"
        target = os.path.normpath(os.path.join(root, rel.lstrip("/")))
        if not target.startswith(root + os.sep) and target != root:
            self.send_error(403)
            return
        if not os.path.isfile(target):
            # SPA 回退
            target = os.path.join(root, "index.html")
        with open(target, "rb") as fh:
            data = fh.read()
        ext = os.path.splitext(target)[1].lower()
        self.send_response(200)
        self.send_header("Content-Type", MIME.get(ext, "application/octet-stream"))
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _route(self, method: str):
        if self.path.startswith("/admin-api"):
            self._proxy(method)
        else:
            self._serve_static()

    def do_GET(self):
        self._route("GET")

    def do_POST(self):
        self._route("POST")

    def do_PUT(self):
        self._route("PUT")

    def do_DELETE(self):
        self._route("DELETE")

    def do_PATCH(self):
        self._route("PATCH")


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"serving {DIST_DIR} at http://127.0.0.1:{PORT}/admin/  (api -> {UPSTREAM_HOST}:{UPSTREAM_PORT})")
    server.serve_forever()
