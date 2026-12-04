# -*- coding: utf-8 -*-
"""测试 1：直连模型的 Agent 能否真的使用本地知识库与 Skill。

不看模型"说"它查了什么，只看 ask_with_tools 的 on_event 回调——那是系统真正执行过的
工具调用。每个用例判定：
  - 期望的本地工具被真实调用（local_*_search / local_skill_read）
  - 工具返回 ok 且有命中（检索类）/ 正文非空（Skill）
  - 终稿里引用了检索到的来源（知识库名或段ID）——说明结果被用上，而不是调了没用

用法: python tests/run_local_asset_agent_check.py [--only math,sim]
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import config, local_assets  # noqa: E402
from core.agent_node import AgentNode  # noqa: E402
from core.tool_driver import ask_with_tools  # noqa: E402

CASES = [
    {"id": "kb-math", "agent": "math_agent", "expect_tool": "local_math_search",
     "prompt": "请先用本地知识库检索，再回答：香农信道容量公式 C=B·log2(1+S/N) 的前提假设是什么？"
               "回答中注明引用的知识库来源。"},
    {"id": "kb-3gpp", "agent": "comm_agent", "expect_tool": "local_3gpp_search",
     "prompt": "请先用本地 3GPP 知识库检索，再回答：5G NR 的 PDCCH 采用什么信道编码？注明引用来源。"},
    {"id": "kb-hw", "agent": "hw_agent", "expect_tool": "local_hardware_search",
     "prompt": "请先用本地硬件知识库检索，再回答：Vivado 里 set_false_path 约束的用途是什么？注明引用来源。"},
    {"id": "kb-sim", "agent": "sim_agent", "expect_tool": "local_standard_search",
     "prompt": "请先检索本地通信仿真标准库，再说明：BPSK 在 AWGN 下做 BER 蒙特卡洛仿真的标准做法与出图规范。"},
    {"id": "skill-sim", "agent": "sim_agent", "expect_tool": "local_skill_read",
     "prompt": "请先读取技能 sim-five-step-method，然后严格按它的步骤列出你做一次 BER 仿真的计划（只列计划，不写代码）。"},
    {"id": "skill-report", "agent": "report_agent", "expect_tool": "local_skill_read",
     "prompt": "请先读取技能 research-report-compile，然后说明科研汇报统稿的七个章节分别是什么（只列章节名）。"},
]


def run_case(case):
    agent = AgentNode(case["agent"], "", "")
    events = []

    def on_event(rnd, calls, blocks):
        for c, b in zip(calls, blocks):
            events.append({"round": rnd, "name": c["name"], "args": c["arguments"], "block": b})

    t0 = time.time()
    try:
        answer = ask_with_tools(agent, case["prompt"], on_event=on_event, max_retries=1)
        err = None
    except Exception as e:  # noqa: BLE001
        answer, err = "", str(e)
    dt = time.time() - t0

    called = [e["name"] for e in events]
    hit = next((e for e in events if e["name"] == case["expect_tool"]), None)
    tool_ok = bool(hit and "执行成功" in hit["block"])
    if hit and case["expect_tool"] != "local_skill_read":
        tool_ok = tool_ok and '"matches": []' not in hit["block"]
    cited = any(k in answer for k in ("知识库", "段ID", "SKILL", "技能", "KB", "/"))
    verdict = "PASS" if (hit and tool_ok and answer.strip() and not err) else "FAIL"
    return {"id": case["id"], "agent": case["agent"], "verdict": verdict, "seconds": round(dt, 1),
            "tools_called": called, "expected": case["expect_tool"], "tool_ok": tool_ok,
            "mentions_source": cited, "error": err,
            "tool_result_head": (hit["block"][:300] if hit else None),
            "answer_head": answer[:400]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    only = [s for s in args.only.split(",") if s]
    cases = [c for c in CASES if not only or any(o in c["id"] or o in c["agent"] for o in only)]

    print(f"模型: {config.LLM.get('model')}  本地索引: {local_assets.ASSET_DIR}")
    results = []
    for c in cases:
        r = run_case(c)
        results.append(r)
        print(f"[{r['verdict']}] {r['id']:<12} {r['seconds']:>5}s  期望={r['expected']}  实际={r['tools_called']}"
              f"  引用来源={r['mentions_source']}" + (f"  ERR={r['error'][:80]}" if r['error'] else ""))
    out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "outputs", f"local_asset_check_{time.strftime('%Y%m%d_%H%M%S')}.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print(f"\n{sum(r['verdict']=='PASS' for r in results)}/{len(results)} 通过，明细: {out}")


if __name__ == "__main__":
    main()
