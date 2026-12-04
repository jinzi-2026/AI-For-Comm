# -*- coding: utf-8 -*-
"""验证 knowledge/hw 惯用法模板：每段代码真编译 + 关键模块真功能仿真。

  1) 结构：每个 ## 小节 ≤ 1200 字符（protocol_lookup 超出会截断代码）
  2) 编译：每个 ```verilog 块用 iverilog -g2012 单独编译
  3) 功能：用自检 testbench 真仿真，判 RESULT: PASS（与流水线同一套判定）
  4) 检索：protocol_lookup 能按中文/英文关键词命中对应小节

用法: python tests/test_hw_idioms.py
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.evidence import check_hw_sim          # noqa: E402
from tools.hw_tools import run_verilog          # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOC = os.path.join(ROOT, "knowledge", "hw", "01_可综合惯用法模板.md")

with open(DOC, encoding="utf-8") as f:
    TEXT = f.read()
SECTIONS = [s for s in re.split(r"(?=^## )", TEXT, flags=re.M) if s.startswith("## ")]
CODE = {}
for s in SECTIONS:
    for m in re.finditer(r"```verilog\n(.*?)```", s, re.S):
        mod = re.search(r"\bmodule\s+(\w+)", m.group(1)).group(1)
        CODE[mod] = m.group(1)


def sim(design, tb):
    out = run_verilog(design, tb, timeout=60)
    return check_hw_sim("", out), out


TB_HEAD = "`timescale 1ns/1ps\n"
TBS = {}

TBS["sync_2ff"] = TB_HEAD + """
module tb_sync_2ff; reg clk=0, rst_n, d; wire q; integer err;
  sync_2ff u(.clk(clk),.rst_n(rst_n),.d_async(d),.q_sync(q));
  always #5 clk=~clk;
  initial begin rst_n=0; d=0; err=0; #12 rst_n=1;
    @(negedge clk); d=1; @(posedge clk); #1; if (q!==1'b0) err=err+1;
    @(posedge clk); #1; if (q!==1'b1) begin err=err+1; $display("MISMATCH q t=%0t",$time); end
    if (err==0) $display("RESULT: PASS"); else $display("RESULT: FAIL errors=%0d",err);
    $finish; end
endmodule"""

TBS["fsm_101"] = TB_HEAD + """
module tb_fsm_101; reg clk=0, rst_n, din; wire hit; integer err, i, n;
  reg [15:0] seq; reg [2:0] w; integer exp_hits;
  fsm_101 u(.clk(clk),.rst_n(rst_n),.din(din),.hit(hit));
  always #5 clk=~clk;
  initial begin rst_n=0; din=0; err=0; n=0; exp_hits=0; w=0; seq=16'b1011_0101_1010_0110;
    #12 rst_n=1;
    for (i=15;i>=0;i=i-1) begin
      @(negedge clk); din=seq[i];
      w={w[1:0],seq[i]}; if (w==3'b101) exp_hits=exp_hits+1;
      @(posedge clk); #1; if (hit===1'b1) n=n+1;
    end
    @(negedge clk); din=0; @(posedge clk); #1; if (hit===1'b1) n=n+1;
    if (n!==exp_hits) begin err=err+1; $display("MISMATCH hits exp=%0d got=%0d",exp_hits,n); end
    if (err==0) $display("RESULT: PASS"); else $display("RESULT: FAIL errors=%0d",err);
    $finish; end
endmodule"""

TBS["sync_fifo"] = TB_HEAD + """
module tb_sync_fifo; reg clk=0, rst_n, wr_en, rd_en; reg [7:0] din; wire [7:0] dout; wire full, empty;
  integer err, i; reg [7:0] exp;
  sync_fifo #(.W(8),.AW(2)) u(.clk(clk),.rst_n(rst_n),.wr_en(wr_en),.din(din),.full(full),
                              .rd_en(rd_en),.dout(dout),.empty(empty));
  always #5 clk=~clk;
  initial begin rst_n=0; wr_en=0; rd_en=0; din=0; err=0; #12 rst_n=1;
    @(negedge clk); if (empty!==1'b1 || full!==1'b0) begin err=err+1; $display("MISMATCH reset flags"); end
    for (i=0;i<6;i=i+1) begin @(negedge clk); wr_en=1; din=8'hA0+i; end   // 写 6 次，深度 4：后 2 次必须被拒
    @(negedge clk); wr_en=0; @(posedge clk); #1;
    if (full!==1'b1) begin err=err+1; $display("MISMATCH full"); end
    for (i=0;i<4;i=i+1) begin
      @(negedge clk); exp=8'hA0+i; if (dout!==exp) begin err=err+1; $display("MISMATCH dout exp=%0h got=%0h",exp,dout); end
      rd_en=1; end
    @(negedge clk); rd_en=0; @(posedge clk); #1;
    if (empty!==1'b1) begin err=err+1; $display("MISMATCH empty"); end
    if (err==0) $display("RESULT: PASS"); else $display("RESULT: FAIL errors=%0d",err);
    $finish; end
endmodule"""

TBS["edge_det"] = TB_HEAD + """
module tb_edge_det; reg clk=0, rst_n, s; wire p; integer err, cnt;
  edge_det u(.clk(clk),.rst_n(rst_n),.sig(s),.pulse(p));
  always #5 clk=~clk;
  always @(posedge clk) if (p===1'b1) cnt=cnt+1;
  initial begin rst_n=0; s=0; err=0; cnt=0; #12 rst_n=1;
    repeat(2) @(negedge clk); s=1; repeat(4) @(negedge clk); s=0; repeat(2) @(negedge clk);
    s=1; repeat(2) @(negedge clk); s=0; repeat(2) @(negedge clk);
    if (cnt!==2) begin err=err+1; $display("MISMATCH pulses exp=2 got=%0d",cnt); end
    if (err==0) $display("RESULT: PASS"); else $display("RESULT: FAIL errors=%0d",err);
    $finish; end
endmodule"""

TBS["cnt"] = TB_HEAD + """
module tb_cnt; reg clk=0, rst_n, en; wire [3:0] q; wire tc; integer err, i, tcs;
  cnt #(.N(10)) u(.clk(clk),.rst_n(rst_n),.en(en),.q(q),.tc(tc));
  always #5 clk=~clk;
  always @(posedge clk) if (tc===1'b1) tcs=tcs+1;
  initial begin rst_n=0; en=0; err=0; tcs=0; #12 rst_n=1;
    @(negedge clk); en=1;
    for (i=0;i<25;i=i+1) begin
      @(posedge clk); #1; if (q!==((i+1)%10)) begin err=err+1; $display("MISMATCH q exp=%0d got=%0d",(i+1)%10,q); end
    end
    if (tcs!==2) begin err=err+1; $display("MISMATCH tc exp=2 got=%0d",tcs); end
    if (err==0) $display("RESULT: PASS"); else $display("RESULT: FAIL errors=%0d",err);
    $finish; end
endmodule"""

TBS["hs_reg"] = TB_HEAD + """
module tb_hs_reg; reg clk=0, rst_n, iv, orr; reg [7:0] id; wire ir, ov; wire [7:0] od; integer err;
  hs_reg #(.W(8)) u(.clk(clk),.rst_n(rst_n),.in_valid(iv),.in_ready(ir),.in_data(id),
                    .out_valid(ov),.out_ready(orr),.out_data(od));
  always #5 clk=~clk;
  initial begin rst_n=0; iv=0; orr=0; id=0; err=0; #12 rst_n=1;
    @(negedge clk); iv=1; id=8'h5A; orr=0;
    @(posedge clk); #1; if (ov!==1'b1 || od!==8'h5A) begin err=err+1; $display("MISMATCH load"); end
    @(negedge clk); id=8'h77;                       // 下游未 ready：数据必须保持
    @(posedge clk); #1; if (od!==8'h5A) begin err=err+1; $display("MISMATCH hold od=%0h",od); end
    @(negedge clk); orr=1;
    @(posedge clk); #1; if (od!==8'h77) begin err=err+1; $display("MISMATCH advance od=%0h",od); end
    if (err==0) $display("RESULT: PASS"); else $display("RESULT: FAIL errors=%0d",err);
    $finish; end
endmodule"""

TBS["rst_sync"] = TB_HEAD + """
module tb_rst_sync; reg clk=0, arst_n; wire srst_n; integer err;
  rst_sync u(.clk(clk),.arst_n(arst_n),.srst_n(srst_n));
  always #5 clk=~clk;
  initial begin arst_n=0; err=0; #3;
    if (srst_n!==1'b0) begin err=err+1; $display("MISMATCH async assert"); end
    @(negedge clk); arst_n=1; @(posedge clk); #1;
    if (srst_n!==1'b0) begin err=err+1; $display("MISMATCH release too early"); end
    @(posedge clk); #1; if (srst_n!==1'b1) begin err=err+1; $display("MISMATCH release late"); end
    if (err==0) $display("RESULT: PASS"); else $display("RESULT: FAIL errors=%0d",err);
    $finish; end
endmodule"""

# bec_stage：与 Python 浮点参考同口径对拍（Q0.16，容差 2 LSB）
BEC_VALS = [0, 1, 1000, 16384, 32768, 40000, 60000, 65535]
rows = []
for v in BEC_VALS:
    zz = (v * v) >> 16
    t = 2 * v - zz
    rows.append((v, min(t, 0xFFFF), zz))
TBS["bec_stage"] = TB_HEAD + "module tb_bec_stage; reg [15:0] z; wire [15:0] zm, zp; integer err;\n" + \
    "  bec_stage u(.z(z),.z_minus(zm),.z_plus(zp));\n  initial begin err=0;\n" + \
    "".join(f"    z=16'd{v}; #1; if (zm!==16'd{m} || zp!==16'd{p}) begin err=err+1; "
            f"$display(\"MISMATCH z={v} zm=%0d zp=%0d\",zm,zp); end\n" for v, m, p in rows) + \
    "    if (err==0) $display(\"RESULT: PASS\"); else $display(\"RESULT: FAIL errors=%0d\",err);\n    $finish; end\nendmodule"


def main():
    bad = 0
    print(f"小节数 {len(SECTIONS)}，模块 {sorted(CODE)}")
    for s in SECTIONS:
        n = len(s.strip())
        if n > 1200:
            bad += 1
            print(f"[FAIL] 小节过长 {n}>1200: {s.splitlines()[0]}")
    for mod, code in CODE.items():
        if mod not in TBS:
            bad += 1
            print(f"[FAIL] {mod}: 没有对应的功能测试")
            continue
        check, out = sim(code, TBS[mod])
        ok = bool(check and check.get("ok"))
        bad += 0 if ok else 1
        print(f"[{'PASS' if ok else 'FAIL'}] {mod:<10} compile_ok={check and check.get('compile_ok')}"
              f"  {'' if ok else (check or {}).get('summary', '')[:100]}")
        if not ok:
            res = out.get("result") if isinstance(out.get("result"), dict) else {}
            print("      ", str(res.get("仿真输出") or res or out)[:300].replace("\n", " | "))
    # 检索
    from tools.protocol_tools import protocol_lookup
    for q, want in (("同步FIFO", "sync_fifo"), ("两级同步器", "sync_2ff"), ("状态机", "fsm_101"),
                    ("握手", "hs_reg"), ("复位同步", "rst_sync")):
        r = protocol_lookup(q, 3)
        hit = any(want in (it.get("内容") or "") for it in (r.get("条目") or []))
        bad += 0 if hit else 1
        print(f"[{'PASS' if hit else 'FAIL'}] protocol_lookup({q!r}) → {want}  来源={r.get('来源')}")
    print("\n全部通过" if not bad else f"\n{bad} 项失败")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
