# -*- coding: utf-8 -*-
"""残片复现：用脚本化的假模型驱动 ask_with_tools，复现“最后一轮仍写残缺工具请求”的情形。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")

from core.tool_driver import ask_with_tools, extract_tool_calls, _strip_marks  # noqa: E402


class FakeAgent:
    name = "lit_review_agent"
    _provider = object()

    def __init__(self, replies):
        self.replies = list(replies)
        self.prompts = []

    def _think_once(self, text, max_retries=1):
        self.prompts.append(text)
        return self.replies.pop(0)


GOOD = '〔工具请求〕{"name": "local_3gpp_search", "arguments": {"query": "Polar", "top_k": 3}}〔/工具请求〕'
BAD = '〔工具请求〕{"query": "Polar 编码", "top_k": 5}{"/工具请求"}\n\n〔工具请求〕{"query": "reliability sequence", "top_k": 5}{"/工具请求"}'

print("BAD 提取到的调用:", extract_tool_calls(BAD))
print("BAD 剥离后:", repr(_strip_marks(BAD)))

# 场景：第一轮正常申请 -> 第二轮写残缺请求 -> 第三轮(终轮)继续残缺
a = FakeAgent([GOOD, BAD, BAD])
out = ask_with_tools(a, "调研 Polar", preflight_ctx="")
print("\n最终返回:", repr(out))
print("返回里是否还有残片:", ("工具请求" in out) or ('"query"' in out))
