# -*- coding: utf-8 -*-
"""验证统稿截断：ldpc_sc 这次，三位专家的原文有多长，统稿时实际只送了前多少字，丢掉了什么。"""
import os, re, sys, json
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.stdout.reconfigure(encoding="utf-8")

res = json.load(open(os.path.join(ROOT, "outputs", "ldpc_sc.result.json"), encoding="utf-8"))
LIMIT = 6000          # core/pipeline.py: DIGEST_ANSWER_LIMIT
VERIFY_CAP = 600      # core/pipeline.py: VERIFY_EXPERT_CAP —— 校验环节看到的每位专家回答上限
for e in res["experts"]:
    n = e["chars"]
    print(f"{e['expert']:<5} 原文 {n:>6} 字 | 统稿只收前 {LIMIT} 字 → 丢弃 {max(0, n - LIMIT):>6} 字 ({max(0, n - LIMIT) / n:.0%})"
          f" | 校验只看前 {VERIFY_CAP} 字 → 看不到 {max(0, n - VERIFY_CAP) / n:.0%}")

t = open(os.path.join(ROOT, "outputs", "ldpc_sc_report.txt"), encoding="utf-8").read()
# sim 的“最终结论”通常在回答末尾：找它的最终阈值表是否出现在报告正文（而不只是展开区）
for k in ("阈值表", "w=6", "0.4882", "L=200"):
    print(f"报告里 {k!r}: {len(re.findall(re.escape(k), t))} 次")
