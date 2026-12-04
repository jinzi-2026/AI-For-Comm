# -*- coding: utf-8 -*-
"""本地副本与模型工具回环的离线联调。"""
import json
import sys
import threading
import types
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

fake_config = types.ModuleType("core.config")
fake_config.AGENTS = {}
fake_config.LLM = {}
fake_config.REQUEST_TIMEOUT = 5
fake_logger = types.ModuleType("core.logger")
fake_logger.log = Mock()
module_patch = patch.dict(sys.modules, {"core.config": fake_config, "core.logger": fake_logger})


def setUpModule():
    global AgentNode, providers, ask_with_tools
    module_patch.start()
    from core.agent_node import AgentNode
    from core import providers
    from core.tool_driver import ask_with_tools


def tearDownModule():
    module_patch.stop()


def request(tool_name, **arguments):
    return '〔工具请求〕' + json.dumps(
        {"name": tool_name, "arguments": arguments}, ensure_ascii=False) + '〔/工具请求〕'


class FakeProvider:
    model = "offline-test"

    def __init__(self, replies):
        self.replies = iter(replies)
        self.prompts = []

    def complete(self, prompt, timeout):
        self.prompts.append(prompt)
        reply = next(self.replies)
        if isinstance(reply, Exception):
            raise reply
        return reply


def node_with_replies(name, replies):
    provider = FakeProvider(replies)
    with patch.object(providers, "build_provider", return_value=provider):
        node = AgentNode(name, "", "")
    return node, provider


class AssetFlowTests(unittest.TestCase):
    def test_direct_think_uses_copied_knowledge(self):
        node, provider = node_with_replies("math_agent", [
            request("local_math_search", query="香农 信道容量"), "依据知识库作答"])
        with patch("urllib.request.urlopen", side_effect=AssertionError("禁止外部网络")):
            self.assertEqual(node.think("查询香农容量"), "依据知识库作答")
        self.assertEqual(len(provider.prompts), 2)
        self.assertIn("local_math_search", provider.prompts[0])
        self.assertIn("执行成功", provider.prompts[1])
        self.assertIn("香农", provider.prompts[1])
        self.assertIn("信息论数学标准库", provider.prompts[1])

    def test_outer_driver_does_not_nest_loops(self):
        node, provider = node_with_replies("math_agent", [
            request("local_math_search", query="AWGN"), "已核对"])
        self.assertEqual(ask_with_tools(node, "AWGN 定义"), "已核对")
        self.assertEqual(len(provider.prompts), 2)

    def test_last_tool_round_gets_final_answer_and_keeps_history(self):
        node, provider = node_with_replies("math_agent", [
            request("local_math_search", query="香农"),
            request("sympy_compute", op="simplify", expression="x+x"),
            "综合知识与计算结果"])
        self.assertEqual(node.think("查资料并化简"), "综合知识与计算结果")
        self.assertEqual(len(provider.prompts), 3)
        self.assertIn("〔工具结果 local_math_search｜执行成功〕", provider.prompts[2])
        self.assertIn("〔工具结果 sympy_compute｜执行成功〕", provider.prompts[2])
        self.assertIn("工具次数已用完", provider.prompts[2])

    def test_skill_is_read_on_demand(self):
        node, provider = node_with_replies("report_agent", [
            request("local_skill_read", name="research-report-compile"), '{"summary":"统稿"}'])
        self.assertEqual(node.think("请统稿，保持 JSON"), '{"summary":"统稿"}')
        self.assertIn("执行成功", provider.prompts[1])
        self.assertIn("科研", provider.prompts[1])

    def test_cross_role_tool_is_denied(self):
        node, provider = node_with_replies("math_agent", [
            request("local_hardware_search", query="FIFO"), "不越权"])
        self.assertEqual(node.think("检查权限"), "不越权")
        self.assertIn("执行失败", provider.prompts[1])

    def test_exhaustion_is_not_reported_as_a_final_answer(self):
        req = request("local_math_search", query="香农")
        node, provider = node_with_replies("math_agent", [req, req, req])
        self.assertIn("未获得最终回答", node.think("反复请求"))
        self.assertEqual(len(provider.prompts), 3)

    def test_platform_think_preserves_retry_argument(self):
        node = AgentNode.__new__(AgentNode)
        node._provider = None
        node._think_once = Mock(return_value="平台原路径")
        self.assertEqual(node.think("任务", max_retries=3), "平台原路径")
        node._think_once.assert_called_once_with("任务", max_retries=3)

    def test_retry_does_not_repeat_completed_tools(self):
        from core import local_assets
        node, provider = node_with_replies("math_agent", [
            request("local_math_search", query="香农"), RuntimeError("HTTP 500 temporary"), "重试成功"])
        with patch.object(local_assets, "execute", wraps=local_assets.execute) as execute, \
                patch("core.agent_node.time.sleep"):
            self.assertEqual(node.think("香农", max_retries=1), "重试成功")
        self.assertEqual(execute.call_count, 1)
        self.assertEqual(len(provider.prompts), 3)
        self.assertEqual(provider.prompts[1], provider.prompts[2])

    def test_openai_and_anthropic_http_tool_roundtrip(self):
        for kind in ("openai", "anthropic"):
            with self.subTest(provider=kind):
                seen = []

                class Handler(BaseHTTPRequestHandler):
                    def log_message(self, *args):
                        pass

                    def do_POST(self):
                        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                        seen.append((self.path, body))
                        text = (request("local_math_search", query="香农")
                                if len(seen) == 1 else "本地资料已用于回答")
                        data = ({"choices": [{"message": {"content": text}}]}
                                if kind == "openai" else {"content": [{"type": "text", "text": text}]})
                        raw = json.dumps(data).encode()
                        self.send_response(200)
                        self.send_header("Content-Type", "application/json")
                        self.send_header("Content-Length", str(len(raw)))
                        self.end_headers()
                        self.wfile.write(raw)

                server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    cfg = {"provider": kind, "baseUrl": f"http://127.0.0.1:{server.server_port}",
                           "apiKey": "test-only", "model": "fake-model"}
                    with patch.dict(fake_config.AGENTS, {"math_agent": cfg}, clear=True):
                        node = AgentNode("math_agent", "", "")
                        self.assertEqual(node.think("香农容量"), "本地资料已用于回答")
                    self.assertEqual(len(seen), 2)
                    self.assertEqual(seen[0][0], "/chat/completions" if kind == "openai" else "/v1/messages")
                    self.assertIn("信息论数学标准库", seen[1][1]["messages"][-1]["content"])
                    self.assertNotIn("10.128.203.200", seen[1][1]["messages"][-1]["content"])
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join()


if __name__ == "__main__":
    unittest.main()
