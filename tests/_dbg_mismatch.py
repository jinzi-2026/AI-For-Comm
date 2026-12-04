# -*- coding: utf-8 -*-
"""矛盾排查：工具调用时 run_verilog ok=True，复核却编译失败。
可能：A) 模型在工具调用后又改了代码再输出终答（终答的代码 ≠ 被仿真的代码）
      B) 抽取逻辑拼接了多个块导致不同
对照日志里 02:19:44 那次 think.done 的回复（含 run_verilog 请求里的代码）与终答中的代码。"""
import json, os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.stdout.reconfigure(encoding="utf-8")
from tools.hw_tools import run_verilog

reply = None
for ln in open(os.path.join(ROOT, "logs", "session.jsonl"), encoding="utf-8"):
    try:
        o = json.loads(ln)
    except ValueError:
        continue
    if o.get("agent") == "hw_agent" and o.get("event") == "agent.think.done" and o.get("reply_len") == 22898:
        reply = o
print("日志 reply 字段长度:", len(reply.get("reply", "")) if reply else None, "(日志只存前若干字符)")

final = open(os.path.join(ROOT, "outputs", "polar_new_design.v"), encoding="utf-8").read()
print("终答设计第 22 行:", final.splitlines()[21].strip()[:110])
print("终答设计是否含 'RND':", "RND" in final)
m = re.search(r"localparam \[2\*W-1:0\] RND\s*=\s*(.*?);", final)
print("RND 定义:", m.group(1)[:80] if m else None)
print("该写法的问题: {(2*W-F){1'b0}, ...} 复制次数后面不能再跟逗号分隔的项——复制拼接要写成 {{(2*W-F){1'b0}}, 1'b1, ...}")
