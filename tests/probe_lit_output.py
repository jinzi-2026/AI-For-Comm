# -*- coding: utf-8 -*-
"""确认残片来源：lit_review_agent 的 think() 输出里是否带工具请求标记。"""
import json
import sys

sys.stdout.reconfigure(encoding="utf-8")
for ln in open("logs/session.jsonl", encoding="utf-8"):
    try:
        o = json.loads(ln)
    except ValueError:
        continue
    if o.get("agent") == "lit_review_agent" and o.get("event") in ("agent.think.done", "agent.think.start", "tool.catalog.injected", "tool.executed"):
        print(o["event"], o.get("timestamp", "")[11:19], "reply_len=", o.get("reply_len"),
              "| reply:", repr((o.get("reply") or o.get("task") or str(o.get("tools") or ""))[:230]))
