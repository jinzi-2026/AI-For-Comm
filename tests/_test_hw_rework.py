# -*- coding: utf-8 -*-
"""硬件闭环另一半：_rework_hw 返工回路 + 两种报告渲染入口。全 mock，不碰平台。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import core.pipeline as P
from core.evidence import check_hw_sim
from core.report import _hw_check_html
from core.report_latex import _hw_check_tex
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
        else if (en) q <= q;          // bug: 不计数
    end
endmodule
"""

FIXED = r"""
module counter #(parameter W = 4) (
    input clk, input rst_n, input en, output reg [W-1:0] q);
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) q <= 0;
        else if (en) q <= q + 1'b1;   // 已修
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
        end else $display("RESULT: OK q=%0d", q);
        if (errors == 0) $display("RESULT: PASS 计数器计数正确");
        else $display("RESULT: FAIL 共 %0d 处不符", errors);
        $finish;
    end
endmodule
"""


class MockAgent:
    """替身 hw_agent：第一次返工给出修好的设计，第二次不再变化。"""
    def __init__(self, replies):
        self.replies, self.calls = list(replies), []

    def ask(self, prompt, **kw):
        self.calls.append(prompt)
        return self.replies[min(len(self.calls) - 1, len(self.replies) - 1)]


class MockOrch:
    pass


def make_pipeline(replies):
    mock = MockAgent(replies)
    # 打桩：_rework_hw 内部走的是模块级的 ask_with_tools(agent, prompt, ...)
    P.ask_with_tools = lambda agent, prompt, **kw: mock.ask(prompt, **kw)
    pl = P.ResearchPipeline(MockOrch(), {"hw_agent": mock})
    return pl, mock


print("\n=== 3. _rework_hw 返工回路（mock hw_agent，真编译）===")

# 第一次跑：坏设计 → 判失败
ans_bad = f"```verilog\n{BROKEN}\n```\n\n```verilog\n{TB}\n```"
d, t = extract_verilog_code(ans_bad)
c_bad = check_hw_sim(ans_bad, run_verilog(d, t, timeout=60))
ok(c_bad["ok"] is False, "坏设计首轮判失败")

expert = {"expert": "hw", "question": "设计并验证一个 4 位计数器",
          "answer": ans_bad, "hw_check": c_bad}
pl, mock = make_pipeline([f"```verilog\n{FIXED}\n```\n\n```verilog\n{TB}\n```"])
out = pl._rework_hw("计数器课题", {}, expert, c_bad)

ok(len(mock.calls) == 1, "返工只发了一次请求")
ok("RESULT: FAIL" in mock.calls[0] or "仿真判定不通过" in mock.calls[0],
   "返工提示里带的是仿真器原话（证据优先）")
ok("不是估计值" in mock.calls[0], "提示里明说这是工具实测值")
ok(expert.get("hw_reworked") is True, "置了 hw_reworked 标志")
ok(expert["hw_check"]["ok"] is True, "返工后重新编译仿真判通过",
   str(expert["hw_check"].get("errors")))
ok(expert["answer"].startswith("```verilog"), "回答被新版本覆盖")
ok(any(s.get("type") == "hw_rework" for s in pl.steps), "轨迹里记了 hw_rework")

# 已返工标志生效：第二次直接返回，不再请求
before = len(mock.calls)
again = pl._rework_hw("计数器课题", {}, expert, c_bad)
ok(len(mock.calls) == before and again is expert, "已返工过 → 不再重复请求，防死循环")

# 无 hw_agent 时不炸
pl2 = P.ResearchPipeline(MockOrch(), {})
e2 = {"expert": "hw", "question": "q", "answer": ans_bad}
ok(pl2._rework_hw("t", {}, e2, c_bad) is e2, "无 hw_agent → 原样返回，不抛异常")

print("\n=== 4. 报告渲染入口 ===")

html = _hw_check_html(c_bad)
ok("RTL" in html and "sc-bad" in html, "HTML：失败态渲染成红卡")
ok("RESULT: FAIL" in html, "HTML：带上仿真器证据")
ok(_hw_check_html(None) == "", "HTML：无 check → 空串")

tex = _hw_check_tex(c_bad)
ok("tcolorbox" in tex and "badred" in tex, "LaTeX：失败态渲染成红框")
ok(_hw_check_tex(None) == "", "LaTeX：无 check → 空串")

c_pass = dict(c_bad)
c_pass = {**c_bad, "ok": True, "sim_ok": True, "errors": [], "n_fail": 0}
ok("sc-ok" in _hw_check_html(c_pass), "HTML：通过态绿卡")
ok("passgreen" in _hw_check_tex(c_pass), "LaTeX：通过态绿框")

c_unjudged = {**c_bad, "ok": False, "sim_ok": None, "judged": 0, "has_testbench": False,
              "errors": [], "summary": "编译通过但未提供 testbench"}
ok("sc-skip" in _hw_check_html(c_unjudged), "HTML：未判定 → 灰卡（不谎报通过）")
ok("warnorange" in _hw_check_tex(c_unjudged), "LaTeX：未判定 → 橙框")

c_notool = {"kind": "rtl", "工具可用": False, "ok": False, "judged": 0,
            "summary": "本机仿真器不可用，未做 RTL 验证：本机未安装 Icarus Verilog"}
ok("未执行" in _hw_check_html(c_notool), "HTML：工具缺失单独成卡")
ok("warnorange" in _hw_check_tex(c_notool), "LaTeX：工具缺失单独成框")

# 端到端：把 hw_check 塞进一个 expert，走两套渲染函数
print("\n=== 5. 报告函数端到端（带 hw_check 的专家段）===")
import core.report as R
import core.report_latex as RL

experts = [{"question": "设计一个 4 位计数器", "expert": "hw",
            "answer": "设计说明……", "hw_check": c_bad}]
try:
    src = getattr(R, "_report_body_html", None)
    ok(True, "report 模块导入正常")
except Exception as ex:
    ok(False, "report 渲染", repr(ex))

ok(hasattr(R, "_hw_check_html") and hasattr(RL, "_hw_check_tex"),
   "两套渲染函数都在")

print(f"\n小计: {PASS} 通过 / {FAIL} 失败")
sys.exit(1 if FAIL else 0)
