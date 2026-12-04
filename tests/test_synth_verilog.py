# -*- coding: utf-8 -*-
"""synth_verilog 真实验证：干净设计应通过，三类典型缺陷必须被检出。
并确认 8 个惯用法模板本身全部可综合、无锁存器（模板自己得先过关）。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")

from tools.hw_tools import synth_verilog  # noqa: E402
import test_hw_idioms as T                  # noqa: E402

FAILS = []


def check(cond, msg):
    print(("[PASS] " if cond else "[FAIL] ") + msg)
    if not cond:
        FAILS.append(msg)


CLEAN = "module a(input clk, input [3:0] d, output reg [3:0] q); always @(posedge clk) q <= d + 1; endmodule"
LATCH = ("module b(input en, input [3:0] d, output reg [3:0] q);\n"
         "  always @* if (en) q = d;   // 缺 else → 锁存器\nendmodule")
MULTI = ("module c(input a, input b, output y);\n"
         "  assign y = a;\n  assign y = b;   // 多驱动\nendmodule")
LOOP = ("module d(input a, output y);\n"
        "  wire t; assign t = y ^ a; assign y = t & a | t;   // 组合环路\nendmodule")
SYNTAX = "module e(input a, output y); assign y = a +; endmodule"

r = synth_verilog(CLEAN)
print("   clean →", r["result"] if r["ok"] else r)
check(r["ok"] and r["result"]["锁存器"] == "无" and r["result"]["触发器数"] == 4, "干净设计：通过，4 个触发器，无锁存器")

r = synth_verilog(LATCH)
check((not r["ok"]) and isinstance(r["result"].get("锁存器"), dict), f"锁存器被检出：{r['result'].get('锁存器')}")

r = synth_verilog(MULTI)
check(not r["ok"], f"多驱动被检出：ok={r['ok']} {str(r['result'].get('错误') or r['result'].get('告警'))[:90]}")

r = synth_verilog(LOOP)
check(not r["ok"], f"组合环路被检出：ok={r['ok']} {str(r['result'].get('错误') or r['result'].get('告警'))[:90]}")

r = synth_verilog(SYNTAX)
check((not r["ok"]) and r["result"].get("综合完成") is False, "语法错误：报综合失败")

check(synth_verilog("")["ok"] is False, "空代码：拒绝")

print("\n--- 8 个模板自身的可综合性 ---")
for mod, code in T.CODE.items():
    r = synth_verilog(code, top=mod)
    check(r["ok"], f"模板 {mod}: ok={r['ok']} 触发器={r['result'].get('触发器数')} 锁存器={r['result'].get('锁存器')}"
          if r["ok"] else f"模板 {mod}: {r['result']}")

print("\n全部通过" if not FAILS else f"\n{len(FAILS)} 项失败")
sys.exit(1 if FAILS else 0)
