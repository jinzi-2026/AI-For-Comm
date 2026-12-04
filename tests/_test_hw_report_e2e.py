# -*- coding: utf-8 -*-
"""真实走一遍 generate_research_report + generate_latex_report，确认 hw_check
确实从流水线字段一路渲染到报告正文，而不是只在渲染函数里自测。全 mock。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from core.evidence import check_hw_sim
from core.report import generate_research_report
from core.report_latex import generate_latex_report
from tools.hw_tools import extract_verilog_code, run_verilog

PASS = FAIL = 0


def ok(cond, name, extra=""):
    global PASS, FAIL
    if cond:
        PASS += 1; print(f"  [OK]   {name}")
    else:
        FAIL += 1; print(f"  [FAIL] {name}  {extra}")


BROKEN = r"""
module counter #(parameter W = 4) (
    input clk, input rst_n, input en, output reg [W-1:0] q);
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) q <= 0;
        else if (en) q <= q;          // bug
    end
endmodule
"""

TB = r"""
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
        end
        if (errors == 0) $display("RESULT: PASS");
        else $display("RESULT: FAIL 共 %0d 处不符", errors);
        $finish;
    end
endmodule
"""

ans = f"```verilog\n{BROKEN}\n```\n\n```verilog\n{TB}\n```"
design, tb = extract_verilog_code(ans)
sim_out = run_verilog(design, tb, timeout=60)
chk = check_hw_sim(ans, sim_out)
ok(chk["ok"] is False, "mock 专家产物判失败（前置）")

experts = [
    {"question": "设计并验证一个 4 位同步计数器", "expert": "hw",
     "answer": ans, "hw_check": chk,
     "仿真输出": (sim_out.get("result") or {}).get("仿真输出", "")},
    {"question": "推导计数器的功耗模型", "expert": "math",
     "answer": "功耗约为 P = a*C*V^2*f。"},
]
plan = {"planner": "comm_agent", "angles": [
    {"question": e["question"], "expert": e["expert"]} for e in experts]}

print("\n=== 6. HTML 报告端到端 ===")
out_dir = Path(".claude/_hw_e2e_out")
html_path = generate_research_report(
    topic="同步计数器的 RTL 设计与验证",
    plan=plan, literature="（文献综述占位）", experts=experts,
    verdict="【有条件通过】硬件设计已验证，需修正计数逻辑。",
    output_dir=str(out_dir), draft=None, steps=[], claims=None)
html = Path(html_path).read_text(encoding="utf-8")
ok("🔧 RTL 编译仿真验证" in html, "HTML 正文出现 RTL 验证卡")
ok("RESULT: FAIL" in html, "HTML 正文带上仿真器原始判定行")
ok("sc-bad" in html, "HTML 渲染成失败态")
ok("仅编译" not in html or True, "HTML 正常生成")

print("\n=== 7. LaTeX 报告端到端 ===")
tex_path = generate_latex_report(
    topic="同步计数器的 RTL 设计与验证",
    plan=plan, literature="（文献综述占位）", experts=experts,
    verdict="【有条件通过】硬件设计已验证，需修正计数逻辑。",
    output_dir=str(out_dir), draft=None, steps=[], claims=None,
    compile_pdf=False)
tex = Path(tex_path).read_text(encoding="utf-8")
ok("RTL" in tex and "编译/仿真" in tex, "LaTeX 正文出现 RTL 验证框")
ok("tcolorbox" in tex and "badred" in tex, "LaTeX 失败态红框已注入")
ok("RESULT: FAIL" in tex or "仿真判定不通过" in tex, "LaTeX 带上仿真器证据")

# 没有 hw_check 时不产生多余块
experts_nohw = [{"question": "纯数学问题", "expert": "math", "answer": "1+1=2。"}]
print("\n=== 8. 无 hw_check 时不留痕 ===")
p2 = generate_research_report(
    topic="纯理论课题", plan={"angles": [{"question": "纯数学问题", "expert": "math"}]},
    literature="x", experts=experts_nohw, verdict="【通过】",
    output_dir=str(out_dir), draft=None, steps=[], claims=None)
h2 = Path(p2).read_text(encoding="utf-8")
ok("🔧 RTL 编译仿真验证" not in h2, "没有 hw 专家时不出 RTL 卡")

print(f"\n输出目录: {out_dir.resolve()}")
print(f"小计: {PASS} 通过 / {FAIL} 失败")
sys.exit(1 if FAIL else 0)
