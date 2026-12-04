# -*- coding: utf-8 -*-
"""两个疑点：
 (1) 04:41:32 仿真超时(120s) —— 那一次执行的是什么代码？超时意味着 sim 的最终数字有没有被流水线真跑过？
 (2) 05:12:40 7 条 evidence.claim.tool_failed —— 校验条目用工具复算失败：是被证伪，还是工具本身没跑通？
 (3) 04:41→05:00 的 19 分钟空窗是什么在占时间。
"""
import json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.stdout.reconfigure(encoding="utf-8")
LO, HI = "2026-10-23T04:23", "2026-10-23T05:14"
rows = []
for ln in open(os.path.join(ROOT, "logs", "session.jsonl"), encoding="utf-8"):
    try:
        o = json.loads(ln)
    except ValueError:
        continue
    if LO <= o.get("timestamp", "") <= HI:
        rows.append(o)

print("=== 04:36–05:01 的全部事件（看空窗期里谁在干活）===")
for o in rows:
    ts = o["timestamp"][11:19]
    if "04:36:00" <= ts <= "05:01:00":
        print(ts, o["event"], o.get("agent", ""), o.get("tool", ""), str(o.get("reply_len", "")), str(o.get("ok", "")))

print("\n=== evidence.claim.* 明细 ===")
for o in rows:
    if o["event"].startswith("evidence.claim"):
        print(o["timestamp"][11:19], o["event"], {k: str(v)[:140] for k, v in o.items() if k not in ("event", "timestamp")})
