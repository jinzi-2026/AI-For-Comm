# -*- coding: utf-8 -*-
"""hw 终答核验（回归）：模型自述“通过”但终答代码编不过时，系统必须如实标注，不能让自述蒙混过关。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")

from core.hw_verify import verify_hw_answer, VERIFY_MARK            # noqa: E402
from tools.hw_tools import extract_verilog_code, run_verilog, synth_verilog  # noqa: E402

FAILS = []


def check(cond, msg):
    print(("[PASS] " if cond else "[FAIL] ") + msg)
    if not cond:
        FAILS.append(msg)


def V(ans):
    return verify_hw_answer(ans, run_verilog, synth_verilog, extract_verilog_code)


TB = """`timescale 1ns/1ps
module tb_x; reg clk=0; reg [3:0] d; wire [3:0] q; integer err;
  x u(.clk(clk), .d(d), .q(q)); always #5 clk=~clk;
  initial begin err=0; d=4'd5; @(posedge clk); #1;
    if (q!==4'd5) begin err=err+1; $display("MISMATCH q=%0d", q); end
    if (err==0) $display("RESULT: PASS"); else $display("RESULT: FAIL errors=%0d", err);
    $finish; end
endmodule"""
GOOD = "module x(input clk, input [3:0] d, output reg [3:0] q); always @(posedge clk) q <= d; endmodule"
# 与 2026-10-23 实测同类的语法错误：复制拼接后面直接跟逗号项
BAD = ("module x(input clk, input [3:0] d, output reg [3:0] q);\n"
       "  localparam [7:0] R = {(4){1'b0}, 1'b1, 3'b000};\n"
       "  always @(posedge clk) q <= d; endmodule")
CLAIM = "\n\n## 仿真结果\n`run_verilog` 返回：编译通过: true，输出 RESULT: PASS，与上面代码一致。\n"


def ans(design):
    return "```verilog\n" + design + "\n```\n```verilog\n" + TB + "\n```" + CLAIM


r = V(ans(GOOD))
check(VERIFY_MARK in r and "RESULT: PASS" in r and "不符" not in r, "代码真通过：附核验段、无‘不符’告警")
check("综合体检" in r and "通过" in r, "好代码：附带综合体检")
check(r.count(VERIFY_MARK) == 1 and V(r) == r, "幂等：已核验过的不再重复追加")

r = V(ans(BAD))
check("编译：**失败**" in r, "坏代码：核验段写明编译失败")
check("与终答自述不符" in r, "模型自述通过 + 实际编不过 → 显式标注‘与自述不符’")

r = V("```verilog\n" + GOOD + "\n```" + CLAIM)
check("没有 testbench" in r, "只有设计无激励：如实说功能未验证")
check("与终答自述不符" in r, "自述 PASS 但没有 testbench → 同样判不符")

plain = "本子问题无需硬件实现，因为这是纯理论推导。"
check(V(plain) == plain, "无代码：原样返回，不追加任何东西")
check(V("") == "", "空串：原样返回")

print("\n全部通过" if not FAILS else f"\n{len(FAILS)} 项失败")
sys.exit(1 if FAILS else 0)
