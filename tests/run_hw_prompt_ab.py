# -*- coding: utf-8 -*-
"""hw_agent 旧/新提示词对比：同一批题目，走与流水线相同的路径
（ask_with_tools → extract_verilog_code → run_verilog → check_hw_sim）。

用法: python tests/run_hw_prompt_ab.py [--only old|new] [--cases polar,fifo,offtopic]
"""
import argparse
import json
import os
import re
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from core import config                                   # noqa: E402
from core.agent_node import AgentNode                     # noqa: E402
from core.evidence import check_hw_sim                    # noqa: E402
from core.pipeline import FULL_ANSWER_SUFFIX              # noqa: E402
from core.tool_driver import ask_with_tools               # noqa: E402
from tools.hw_tools import extract_verilog_code, run_verilog  # noqa: E402

OLD_PROMPT_PATH = os.environ.get("OLD_HW_PROMPT", "D:/github-upload/ai-for-comm/prompts/hw_system.md")
TOPIC = "复现 arXiv:0807.3917（Arikan, Channel polarization）：在 BEC(eps=0.5) 上验证极化的单步递推、容量守恒与 N=8 合成信道容量"

CASES = {
    "polar": {"topic": TOPIC, "q": "设计 N=8（可扩展至 1024）极化蝶形变换与 Z 参数递推的 FPGA 实现方案："
                                   "定点位宽、2Z−Z² 乘法器截断误差、并行度与流水线级数，以及硬件输出与理论容量的比对验证方法"},
    "fifo": {"topic": "同步 FIFO 的设计与验证",
             "q": "设计一个深度 16、位宽 8 的同步 FIFO，带 full/empty 标志，并用自检 testbench 验证写满、读空与先进先出顺序"},
    "offtopic": {"topic": TOPIC, "q": "从信息论出发严格证明 BEC 上单步极化变换 Z(W-)=2Z-Z^2、Z(W+)=Z^2 及容量守恒"},
}


def build_prompt(c):
    return (f"你作为领域专家，请结合以下调研资料回答子问题，给出有依据的专业结论。\n\n"
            f"（本次无额外文献资料）\n\n研究课题：{c['topic']}\n你负责的子问题：{c['q']}\n\n"
            f"要求：结论先行、论据标注来源；如资料不足请明确指出缺口。") + FULL_ANSWER_SUFFIX


def run(label, case_id):
    c = CASES[case_id]
    agent = AgentNode("hw_agent", "", "")
    calls = []
    t0 = time.time()
    try:
        ans = ask_with_tools(agent, build_prompt(c), on_event=lambda r, cs, b: calls.extend(
            (x["name"], x["arguments"].get("name") or x["arguments"].get("query") or "") for x in cs),
            preflight_ctx=f"{c['topic']} {c['q']}")
        err = None
    except Exception as e:  # noqa: BLE001
        ans, err = "", str(e)
    dt = time.time() - t0
    design, tb = extract_verilog_code(ans)
    chk, sim_text = None, ""
    if design:
        out = run_verilog(design, tb, timeout=60)
        chk = check_hw_sim(ans, out)
        res = out.get("result") if isinstance(out.get("result"), dict) else {}
        sim_text = str(res.get("仿真输出") or "")
    skills = [n for t, n in calls if t == "local_skill_read"]
    return {
        "label": label, "case": case_id, "secs": round(dt), "answer_chars": len(ans),
        "design_lines": len(design.splitlines()) if design else 0,
        "has_tb": bool(tb.strip()),
        "result_line": next((l.strip() for l in sim_text.splitlines() if "RESULT" in l), None),
        "pipeline_ok": bool(chk and chk.get("ok")), "compile_ok": bool(chk and chk.get("compile_ok")),
        "skills_read": skills, "tools": [t for t, _ in calls], "error": err,
        "answer_head": ans[:300],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--cases", default="polar,fifo,offtopic")
    a = ap.parse_args()
    old_text = open(OLD_PROMPT_PATH, encoding="utf-8").read()
    new_text = open(os.path.join(ROOT, "prompts", "hw_system.md"), encoding="utf-8").read()
    rows = []
    for label, text in (("old", old_text), ("new", new_text)):
        if a.only and a.only != label:
            continue
        # systemPrompt 不以 .md 结尾即被当作正文直接使用；热改内存配置，不动磁盘文件
        config._mgr._config["agents"]["hw_agent"]["systemPrompt"] = text + "\n"
        for cid in a.cases.split(","):
            r = run(label, cid)
            rows.append(r)
            print(f"[{label}] {cid:<9} {r['secs']:>4}s  字数={r['answer_chars']:<6} 设计行数={r['design_lines']:<4} "
                  f"tb={r['has_tb']!s:<5} {r['result_line']}  流水线判定ok={r['pipeline_ok']}  "
                  f"读技能={r['skills_read']}  err={(r['error'] or '')[:60]}", flush=True)
    out = os.path.join(ROOT, "outputs", f"hw_prompt_ab_{time.strftime('%Y%m%d_%H%M%S')}.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=2)
    print("明细:", out)


if __name__ == "__main__":
    main()
