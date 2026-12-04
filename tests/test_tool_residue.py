# -*- coding: utf-8 -*-
"""残缺工具请求不得泄漏进终答（回归）。

来源：2026-10-23 实测，lit_review_agent 写出
    〔工具请求〕{"query": "Polar 编码", "top_k": 5}{"/工具请求"}
缺 name、闭合标记也写错。旧 _strip_marks 清不掉，整段原样成了文献综述，
被拼进 4 位专家的提示词里（日志里连续 7 条专家提示词带着这段残片）。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")

from core.tool_driver import ask_with_tools, _strip_marks  # noqa: E402

FAILS = []


def check(cond, msg):
    print(("[PASS] " if cond else "[FAIL] ") + msg)
    if not cond:
        FAILS.append(msg)


class FakeAgent:
    name = "lit_review_agent"
    _provider = object()

    def __init__(self, replies):
        self.replies, self.prompts = list(replies), []

    def _think_once(self, text, max_retries=1):
        self.prompts.append(text)
        return self.replies.pop(0) if self.replies else "（脚本用尽）"


GOOD = '〔工具请求〕{"name": "local_3gpp_search", "arguments": {"query": "Polar", "top_k": 3}}〔/工具请求〕'
BAD = ('〔工具请求〕{"query": "Polar 编码", "top_k": 5}{"/工具请求"}\n\n'
       '〔工具请求〕{"query": "reliability sequence", "top_k": 5}{"/工具请求"}')
PROSE = "## 综述\n极化码由 Arikan 于 2008 年提出，见 arXiv:0807.3917。"

# 1) 纯函数
check(_strip_marks(BAD) == "", "残缺请求被完全剥离（得空串）")
check(_strip_marks(PROSE + "\n" + BAD) == PROSE, "正文保留、残片剥掉")
check(_strip_marks('参数 {"query": "x"} 写法如下') != "", "行内提到 JSON 的正常正文不被误删")
check(_strip_marks(GOOD + "\n" + PROSE) == PROSE, "合法请求仍照常剥离（原行为）")
check(_strip_marks('{"snr": 3, "ber": 0.1}') == '{"snr": 3, "ber": 0.1}', "与工具无关的 JSON 数据不被误删")

# 2) 整条回答只有残片：应给模型一次纠错机会，纠错后拿到正文
a = FakeAgent([BAD, PROSE])
out = ask_with_tools(a, "调研 Polar")
check(out == PROSE, "只有残片→纠错重问→返回正文")
check(any("格式不对" in p for p in a.prompts[1:]), "纠错提示确实发给了模型")
check("工具请求" not in out and '"query"' not in out, "终答里没有残片")

# 3) 一直写残片：不得把残片或空串当终答
a = FakeAgent([BAD, BAD, BAD, BAD])
out = ask_with_tools(a, "调研 Polar")
check(bool(out) and "〔" not in out and '"query"' not in out and "未获得最终回答" in out,
      f"持续残缺→如实报错而非泄漏：{out[:40]!r}")

# 4) 正常路径不受影响：直接给正文
a = FakeAgent([PROSE])
check(ask_with_tools(a, "调研 Polar") == PROSE, "正常回答原样返回")

print("\n全部通过" if not FAILS else f"\n{len(FAILS)} 项失败")
sys.exit(1 if FAILS else 0)
