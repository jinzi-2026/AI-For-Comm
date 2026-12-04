# -*- coding: utf-8 -*-
"""核实：模型答复里“逐字引用的仿真结果”是否可信？
做三件事——
  1) 用流水线同样的 extract_verilog_code 抽出设计/激励，重新编译（得到 compile_ok 的真实值）
  2) 看答复里是否有一个 ```verilog 块与最终抽出的不同（模型可能中途改过代码、但引用了旧版本的结果）
  3) 对比日志里 run_verilog 的实际工具调用结果
"""
import json, os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.stdout.reconfigure(encoding="utf-8")
from tools.hw_tools import extract_verilog_code, run_verilog

ans = open(os.path.join(ROOT, "outputs", "polar_new_answer.md"), encoding="utf-8").read()
blocks = re.findall(r"```(?:verilog|systemverilog|sv|v)\s*\n(.*?)```", ans, re.S | re.I)
print("答复中的 verilog 代码块数:", len(blocks), [len(b.splitlines()) for b in blocks])
d, tb = extract_verilog_code(ans)
print("抽出 设计行数", len(d.splitlines()), " 激励行数", len(tb.splitlines()))
r = run_verilog(d, tb, 60)
res = r.get("result") if isinstance(r.get("result"), dict) else {}
print("复核：编译通过 =", res.get("编译通过"), "| 仿真输出含 RESULT =", "RESULT" in str(res.get("仿真输出", "")))

# 日志里 hw_agent 本次运行期间的 run_verilog 工具结果
import glob
last_start = None
for ln in open(os.path.join(ROOT, "logs", "session.jsonl"), encoding="utf-8"):
    try:
        o = json.loads(ln)
    except ValueError:
        continue
    if o.get("agent") == "hw_agent" and o.get("event") == "tool.executed" and o.get("tool") in ("run_verilog", "synth_verilog"):
        last_start = o
        print("日志:", o.get("timestamp", "")[11:19], o.get("tool"), "ok=", o.get("ok"), "round=", o.get("round"))
