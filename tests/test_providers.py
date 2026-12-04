# -*- coding: utf-8 -*-
"""直连 provider 离线测试：本地起一个假的 OpenAI 兼容 / Anthropic 服务，不需要任何真实密钥。"""
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import providers  # noqa: E402

SEEN = []


class _H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        SEEN.append((self.path, {k.lower(): v for k, v in self.headers.items()}, body))
        if self.path.endswith("/chat/completions"):
            out = {"choices": [{"message": {"content": "openai-ok"}}]}
        elif self.path.endswith("/v1/messages"):
            out = {"content": [{"type": "text", "text": "anthropic-ok"}]}
        else:
            self.send_response(404); self.end_headers(); return
        raw = json.dumps(out).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


def _server():
    srv = HTTPServer(("127.0.0.1", 0), _H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_port}"


def test_openai_compat():
    srv, url = _server()
    p = providers.build_provider("math_agent", {
        "provider": "openai", "baseUrl": url + "/v1", "apiKey": "k", "model": "m"})
    assert p.complete("hi", 5) == "openai-ok"
    path, hdr, body = SEEN[-1]
    assert path == "/v1/chat/completions"
    assert hdr["authorization"] == "Bearer k"
    assert body["messages"][-1] == {"role": "user", "content": "hi"}
    assert body["messages"][0]["role"] == "system"      # 读到了 prompts/math_system.md
    srv.shutdown()


def test_anthropic():
    srv, url = _server()
    p = providers.build_provider("comm_agent", {
        "provider": "anthropic", "baseUrl": url, "apiKey": "k", "model": "m"})
    assert p.complete("hi", 5) == "anthropic-ok"
    path, hdr, body = SEEN[-1]
    assert path == "/v1/messages" and hdr["x-api-key"] == "k"
    assert body["system"] and body["messages"] == [{"role": "user", "content": "hi"}]
    srv.shutdown()


def test_opentrek_is_default_and_unknown_rejected():
    assert providers.build_provider("x", {}) is None
    assert providers.is_platform({})
    try:
        providers.build_provider("x", {"provider": "nope"})
        assert False
    except ValueError:
        pass


if __name__ == "__main__":
    test_openai_compat(); test_anthropic(); test_opentrek_is_default_and_unknown_rejected()
    print("ok")
