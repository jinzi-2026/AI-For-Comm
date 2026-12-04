# -*- coding: utf-8 -*-
"""复盘 A/B 里 new/polar 的 FAIL：重新生成一次，保存完整回答与仿真输出，判定是设计错还是 testbench 错。"""
import os, sys, re, json, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.stdout.reconfigure(encoding="utf-8")
import run_hw_prompt_ab as AB
from core.agent_node import AgentNode
from core.tool_driver import ask_with_tools
from tools.hw_tools import extract_verilog_code, run_verilog

AB.config._mgr._config["agents"]["hw_agent"]["systemPrompt"] = open(os.path.join(ROOT, "prompts", "hw_system.md"), encoding="utf-8").read()
c = AB.CASES["polar"]
agent = AgentNode("hw_agent", "", "")
t = time.time()
ans = ask_with_tools(agent, AB.build_prompt(c), preflight_ctx=f"{c['topic']} {c['q']}")
print("secs", round(time.time() - t), "chars", len(ans))
d, tb = extract_verilog_code(ans)
out = run_verilog(d, tb, 60)
res = out.get("result") if isinstance(out.get("result"), dict) else {}
open(os.path.join(ROOT, "outputs", "polar_new_answer.md"), "w", encoding="utf-8").write(ans)
open(os.path.join(ROOT, "outputs", "polar_new_design.v"), "w", encoding="utf-8").write(d)
open(os.path.join(ROOT, "outputs", "polar_new_tb.v"), "w", encoding="utf-8").write(tb)
print("sim:", str(res.get("仿真输出") or res)[:900])
