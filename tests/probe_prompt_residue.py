# -*- coding: utf-8 -*-
"""找出 logs/session.jsonl 里专家提示词中混入的工具请求残片，并追到来源。"""
import json
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
RES = re.compile(r'\{"query"|\{"name"\s*:|\{"/工具请求|工具请求')
rows = []
for ln in open("logs/session.jsonl", encoding="utf-8"):
    try:
        o = json.loads(ln)
    except ValueError:
        continue
    t = o.get("task", "")
    if o.get("event") == "agent.think.start" and t.startswith("你作为领域专家"):
        rows.append((o.get("agent"), o.get("timestamp"), t))
print("专家提示词条数:", len(rows))
for ag, ts, t in rows:
    m = RES.search(t)
    print(f"{ag:<10} {ts[11:19]} len={len(t):<5} 残片={'有' if m else '无'}",
          "" if not m else "→ " + repr(t[max(0, m.start() - 60):m.start() + 140]))
