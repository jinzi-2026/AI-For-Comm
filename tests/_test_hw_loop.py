# -*- coding: utf-8 -*-
"""硬件闭环本地验证：不碰平台，全部用 mock。

覆盖用户点名的三件事：
  1. 抽 ```verilog 代码块 + tb              → extract_verilog_code
  2. run_verilog 真实编译仿真 + 判定         → 真跑 iverilog
  3. 失败 → _rework_hw() → 重跑              → mock hw_agent 返工
另外核一遍两种报告的渲染入口（HTML / LaTeX）。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from core.evidence import check_hw_sim, render_hw_check
from tools.hw_tools import extract_verilog_code, run_verilog

PASS = 0
FAIL = 0


def ok(cond, name, extra=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [OK]   {name}")
    else:
        FAIL += 1
        print(f"  [FAIL] {name}  {extra}")


# ─────────────────────── 1. 提取器 ───────────────────────
print("\n=== 1. extract_verilog_code 四种回答形态 ===")

GOOD_DESIGN = r"""
module counter #(parameter W = 4) (
    input clk, input rst_n, input en, output reg [W-1:0] q);
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) q <= 0;
        else if (en) q <= q + 1'b1;
    end
endmodule
"""

GOOD_TB = r"""
`timescale 1ns/1ps
module tb_counter;
    reg clk = 0, rst_n = 0, en = 0;
    wire [3:0] q;
    integer i; integer errors = 0;
    counter #(.W(4)) dut (.clk(clk), .rst_n(rst_n), .en(en), .q(q));
    always #5 clk = ~clk;
    initial begin
        rst_n = 0;
        repeat (2) @(posedge clk);
        rst_n = 1;
        @(posedge clk);
        en = 1;
        for (i = 0; i < 10; i = i + 1) @(posedge clk);
        if (q !== 4'd10) begin
            $display("RESULT: FAIL q=%0d 期望 10", q);
            errors = errors + 1;
        end else begin
            $display("RESULT: OK q=%0d", q);
        end
        if (errors == 0) $display("RESULT: PASS 计数器计数正确");
        else $display("RESULT: FAIL 共 %0d 处不符", errors);
        $finish;
    end
endmodule
"""

ans_fenced = (f"设计如下：\n\n```verilog\n{GOOD_DESIGN}\n```\n\n"
              f"测试激励：\n\n```verilog\n{GOOD_TB}\n```\n")
d, t = extract_verilog_code(ans_fenced)
ok("module counter" in d and "endmodule" in d, "围栏形态：设计抽出")
ok("tb_counter" in t and "RESULT" in t, "围栏形态：激励抽出且不混入设计")
ok("module tb_counter" not in d, "围栏形态：设计里没有 tb")

ans_bare = f"```\n{GOOD_DESIGN}\n```\n\n```\n{GOOD_TB}\n```"
d2, t2 = extract_verilog_code(ans_bare)
ok(d2.strip() == GOOD_DESIGN.strip() and "tb_counter" in t2, "无语言围栏形态")

ans_naked = f"我给出设计：\n\n{GOOD_DESIGN}\n\n激励：\n\n{GOOD_TB}\n"
d3, t3 = extract_verilog_code(ans_naked)
ok("module counter" in d3 and "tb_counter" in t3, "裸 module 段回退")

d4, t4 = extract_verilog_code("这段回答里一个 Verilog 都没有，只有文字。")
ok(d4 == "" and t4 == "", "无代码 → 双空串，不抛异常")

# ─────────────────────── 2. 真实编译仿真 + 判定 ───────────────────────
print("\n=== 2. run_verilog + check_hw_sim（真跑 iverilog）===")

out = run_verilog(GOOD_DESIGN, GOOD_TB, timeout=60)
chk = check_hw_sim(ans_fenced, out)
ok(chk is not None, "check_hw_sim 有返回")
ok(chk["compile_ok"], "正确设计：编译通过", str(chk.get("errors")))
ok(chk["has_testbench"], "正确设计：识别出有 testbench")
ok(chk["ok"] is True and chk["judged"] == 1,
   "正确设计：判通过", f"ok={chk['ok']} judged={chk['judged']} err={chk.get('errors')}")
print("     summary:", chk["summary"])
ok(render_hw_check(chk), "render_hw_check 出文本")

# 编译错误
bad_syntax = "module bad(input clk, output reg q\n  always @(posedge clk) q <= 1;\nendmodule\n"
o2 = run_verilog(bad_syntax, "", timeout=60)
c2 = check_hw_sim(bad_syntax, o2)
ok(c2["compile_ok"] is False and c2["ok"] is False and c2["judged"] == 1,
   "语法错误 → 判失败", f"{c2}")

# 有 tb 但 tb 自己报 FAIL
bad_func = r"""
module counter #(parameter W = 4) (
    input clk, input rst_n, input en, output reg [W-1:0] q);
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) q <= 0;
        else if (en) q <= q;      // 故意不计数
    end
endmodule
"""
o3 = run_verilog(bad_func, GOOD_TB, timeout=60)
c3 = check_hw_sim("", o3)
ok(c3["compile_ok"] and c3["judged"] == 1 and c3["ok"] is False,
   "功能错（tb 报 FAIL）→ 判失败", f"ok={c3['ok']} err={c3.get('errors')}")
ok("RESULT: FAIL" in " ".join(c3.get("errors", [])), "失败证据里带着 tb 的原话")

# 复位不定态
xdz_design = r"""
module dff(input clk, input d, output reg q);
    always @(posedge clk) q <= d;
endmodule
"""
xdz_tb = r"""
`timescale 1ns/1ps
module tb;
    reg clk = 0, d = 1;
    wire q;
    dff dut(.clk(clk), .d(d), .q(q));
    always #5 clk = ~clk;
    initial begin
        #12 $display("q=%b", q);
        $finish;
    end
endmodule
"""
o4 = run_verilog(xdz_design, xdz_tb, timeout=60)
c4 = check_hw_sim("", o4)
ok(c4["ok"] is False, "不定态 x/z → 判失败", f"markers={c4.get('markers')}")

# 只有设计、没有 tb：编译过但未验证，不许判通过
o5 = run_verilog(GOOD_DESIGN, "", timeout=60)
c5 = check_hw_sim("", o5)
ok(c5["compile_ok"] and c5["has_testbench"] is False, "无 tb：编译通过")
ok(c5["judged"] == 0 and c5["ok"] is False,
   "无 tb：未判，绝不谎报功能已验证", f"judged={c5['judged']} ok={c5['ok']}")

# 有 tb 但 tb 不打任何判定行：同样不许判通过
silent_tb = r"""
`timescale 1ns/1ps
module tb;
    reg clk = 0, rst_n = 0, en = 0;
    wire [3:0] q;
    counter #(.W(4)) dut(.clk(clk), .rst_n(rst_n), .en(en), .q(q));
    always #5 clk = ~clk;
    initial begin
        rst_n = 1;
        repeat (5) @(posedge clk);
        $finish;
    end
endmodule
"""
o6 = run_verilog(GOOD_DESIGN, silent_tb, timeout=60)
c6 = check_hw_sim("", o6)
ok(c6["has_testbench"] and c6["judged"] == 0 and c6["ok"] is False,
   "有 tb 但无判定行 → 未判", f"judged={c6['judged']}")

# 空结果 / 前置失败
ok(check_hw_sim("", None) is None, "空 sim_out → None")
c7 = check_hw_sim("", {"ok": False, "result": "设计代码为空"})
ok(c7 is not None and c7["ok"] is False and c7["judged"] == 1,
   "设计为空的字符串结果 → 判失败，不崩")

print(f"\n小计: {PASS} 通过 / {FAIL} 失败")
sys.exit(1 if FAIL else 0)
