# -*- coding: utf-8 -*-
"""综合体检接入流水线的集成测试（不调模型）：
  1) attach_synth_check 的语义：不翻转仿真 ok，但把综合问题写进 summary / synth
  2) 流水线真实的 extract → run_verilog → check_hw_sim → synth 链路，用干净设计与带锁存器的设计各走一遍
  3) 报告 HTML 与提示词渲染里能看到综合结论
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")

from core.evidence import attach_synth_check, check_hw_sim, render_hw_check  # noqa: E402
from core.report import _hw_check_html                                         # noqa: E402
from tools.hw_tools import extract_verilog_code, run_verilog, synth_verilog    # noqa: E402

FAILS = []


def check(cond, msg):
    print(("[PASS] " if cond else "[FAIL] ") + msg)
    if not cond:
        FAILS.append(msg)


TB = """`timescale 1ns/1ps
module tb_x; reg clk=0, en; reg [3:0] d; wire [3:0] q; integer err;
  x u(.clk(clk), .en(en), .d(d), .q(q));
  always #5 clk=~clk;
  initial begin err=0; en=1; d=4'd5; @(posedge clk); #1;
    if (q!==4'd5) begin err=err+1; $display("MISMATCH q=%0d", q); end
    if (err==0) $display("RESULT: PASS"); else $display("RESULT: FAIL errors=%0d", err);
    $finish; end
endmodule"""

CLEAN = "module x(input clk, input en, input [3:0] d, output reg [3:0] q); always @(posedge clk) if (en) q <= d; endmodule"
# 仿真能跑通（en=1 时行为正确），但 q 是电平锁存——iverilog 不会抱怨，Yosys 会
LATCHY = "module x(input clk, input en, input [3:0] d, output reg [3:0] q); always @* if (en) q = d; endmodule"


def chain(design):
    ans = "```verilog\n" + design + "\n```\n```verilog\n" + TB + "\n```"
    des, tb = extract_verilog_code(ans)
    sim = run_verilog(des, tb, timeout=60)
    c = check_hw_sim(ans, sim)
    if c and c.get("compile_ok"):
        attach_synth_check(c, synth_verilog(des))
    return c


c = chain(CLEAN)
check(c["ok"] and c["synth"]["done"] and c["synth"]["ok"], f"干净设计：仿真 ok + 综合 ok（{c['synth']}）")
check("综合体检：可综合" in c["summary"], "summary 写明可综合")

c = chain(LATCHY)
check(c["ok"] is True, "带锁存器的设计：功能仿真依旧通过（iverilog 看不出）→ ok 不被翻转")
check(c["synth"]["done"] and not c["synth"]["ok"], f"但综合体检检出问题：{c['synth']['problems']}")
check("综合检出问题" in c["summary"], "summary 明说‘功能仿真通过，但综合检出问题’的后半句")
check("综合：" in render_hw_check(c), "返工提示/文本渲染里带综合问题")
html = _hw_check_html(c)
check("综合检出问题" in html and "综合：" in html, "报告 HTML 显示综合问题行")
check("综合体检通过" in _hw_check_html(chain(CLEAN)), "报告 HTML：干净设计显示‘综合体检通过’")

# 工具不可用 / 空结果：不得被当成“通过”
c = check_hw_sim("", run_verilog(CLEAN, TB, 60))
attach_synth_check(c, {"ok": False, "result": {"错误": "本机未安装 Yosys"}})
check(c["synth"]["done"] is False, "Yosys 不可用 → 记为‘未执行’而不是通过")
check("综合体检未执行" in _hw_check_html(c), "报告 HTML：显示‘综合体检未执行’")

# 向后兼容：没有 synth 字段的老数据照常渲染
old = check_hw_sim("", run_verilog(CLEAN, TB, 60))
check(_hw_check_html(old) != "" and "综合" not in _hw_check_html(old), "无 synth 字段的老数据：渲染不受影响")

print("\n全部通过" if not FAILS else f"\n{len(FAILS)} 项失败")
sys.exit(1 if FAILS else 0)
