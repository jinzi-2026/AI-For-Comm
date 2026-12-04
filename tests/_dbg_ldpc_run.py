# -*- coding: utf-8 -*-
"""复盘 ldpc_sc 这次运行：时间花在哪、工具调用成败、有没有超时/截断。
日志 timestamp 是 UTC，本机 UTC+8；运行区间本地 12:23:53–13:13:39 => UTC 04:23:53–05:13:39。"""
import json, os, sys
from collections import Counter, defaultdict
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
print("本次运行日志事件数:", len(rows))
print("事件类型:", Counter(o["event"] for o in rows).most_common(14))

print("\n--- 每个 agent 的 think 次数 / 失败 / 总回复字数 ---")
st = defaultdict(lambda: {"start": 0, "done": 0, "fail": 0, "chars": 0})
for o in rows:
    a = o.get("agent")
    if not a:
        continue
    if o["event"] == "agent.think.start": st[a]["start"] += 1
    if o["event"] == "agent.think.done": st[a]["done"] += 1; st[a]["chars"] += o.get("reply_len", 0)
    if o["event"] == "agent.think.failed": st[a]["fail"] += 1
for a, v in st.items():
    print(f"  {a:<18} {v}")

print("\n--- 工具执行（agent, tool, ok, round）---")
tc = Counter()
for o in rows:
    if o["event"] == "tool.executed":
        tc[(o["agent"], o["tool"], o["ok"], o["round"])] += 1
for k, n in sorted(tc.items()):
    print(f"  {k} x{n}")

print("\n--- 失败/告警类事件 ---")
for o in rows:
    if o["event"].endswith(("failed", "non_retryable", "empty_reply", "timeout", "malformed_only", "claim_mismatch")) or "warn" in o["event"]:
        print(" ", o["timestamp"][11:19], o["event"], {k: str(v)[:100] for k, v in o.items() if k not in ("event", "timestamp")})

print("\n--- sim_agent 时间线（每次提问到回复的间隔）---")
t_start = None
for o in rows:
    if o.get("agent") != "sim_agent":
        continue
    if o["event"] == "agent.think.start":
        t_start = o["timestamp"]
        kind = "修正" if "校验意见" in o.get("task", "") else "首次/工具回灌"
        print(" ", o["timestamp"][11:19], "start ", kind)
    elif o["event"] == "agent.think.done":
        print(" ", o["timestamp"][11:19], "done  reply_len=", o.get("reply_len"))
    elif o["event"] == "tool.executed":
        print(" ", o["timestamp"][11:19], "  tool", o["tool"], "ok=", o["ok"], "round=", o["round"])
