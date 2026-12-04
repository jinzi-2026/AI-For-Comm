"""临时冒烟测试：ResearchPipeline 第 3.5 步与第 4 步的端到端接线。

用假 Agent 顶掉平台调用，验证：
  - 仿真 stdout 被真正解析、与 comm_lib 理论比对、超差时回退 sim_agent 返工；
  - 校验条目被本地复算，只把失败条目发回对应专家本人（不整篇转发）。
不联网、不调平台。跑完可删。
"""
import io
import json
import sys

sys.path.insert(0, ".")
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

import core.pipeline as P
from core.evidence import adjudicate_claims, extract_claims

FAILS = []


def check(name, cond, extra=""):
    print(("  PASS  " if cond else "  FAIL  ") + name + (f"  {extra}" if extra else ""))
    if not cond:
        FAILS.append(name)


SIM_CODE_OK = '''
import numpy as np
# QPSK over AWGN, Monte-Carlo
ebn0 = [0, 2, 4, 6]
ber = [0.0786, 0.0375, 0.0125, 0.00239]
print({"ebn0_db": ebn0, "ber": ber, "nbits": 500000})
'''

SIM_CODE_BAD = '''
import numpy as np
# QPSK over AWGN, Monte-Carlo
ebn0 = [0, 2, 4, 6]
ber = [0.0786 * 100, 0.0375 * 100, 0.0125 * 100, 0.00239 * 100]
print({"ebn0_db": ebn0, "ber": ber, "nbits": 500000})
'''

SIM_TEXT = "QPSK 在 AWGN 信道下的蒙特卡洛仿真方案如下："


class FakeAgent:
    def __init__(self, name, replies):
        self.name = name
        self.replies = list(replies)
        self.prompts = []

    def next_reply(self, prompt):
        self.prompts.append(prompt)
        return self.replies.pop(0) if self.replies else ""


def run_case(sim_code, verify_replies, rework_code=None):
    """搭一个最小流水线跑一遍，返回 (result, 各 agent 收到的 prompt 记录)。"""
    planner = FakeAgent("planner", [json.dumps({
        "topic": "QPSK 误码率",
        "angles": [{"question": "QPSK 在 AWGN 下的误码率是多少", "expert": "sim"},
                   {"question": "链路预算如何", "expert": "comm"}],
    }, ensure_ascii=False)])
    sim = FakeAgent("sim", [f"{SIM_TEXT}\n```python\n{sim_code}\n```"] +
                    ([f"修正后：\n```python\n{rework_code}\n```"] if rework_code else []))
    comm = FakeAgent("comm", ["链路预算结论：余量 3 dB。"])
    verify = FakeAgent("verify", verify_replies)

    agents = {"planner": planner, "sim_agent": sim, "comm_agent": comm,
              "verify_agent": verify}

    orig = P.ask_with_tools

    def fake_ask(agent, prompt, on_event=None, preflight_ctx=""):
        if on_event:
            on_event(0, [], [])
        return agent.next_reply(prompt)

    P.ask_with_tools = fake_ask
    try:
        pipe = P.ResearchPipeline(orch=None, agents=agents)
        pipe.lit = None
        # 造出专家产物：直接跳过 LLM 拆解，手工塞进 run() 的等价结构
        experts = pipe._experts({"topic": "QPSK 误码率", "planner": "planner",
                                 "angles": [{"question": "QPSK 在 AWGN 下的误码率",
                                             "expert": "sim"},
                                            {"question": "链路预算", "expert": "comm"}]},
                                "")
        # 复刻 run() 的第 3.5 步
        rework_calls = []
        for e in experts:
            if e.get("expert") == "sim":
                imgs, stdout = pipe._execute_sim_code(e["answer"])
                chk = P.check_sim_vs_theory(e["answer"], stdout)
                if chk:
                    e["sim_check"] = chk
                    if not chk["ok"] and chk["judged"] > 0:
                        rework_calls.append(chk)
                        e = pipe._rework_sim("QPSK 误码率", {}, e, chk)
        verdict, experts = pipe._verify_with_correction("QPSK 误码率", "", experts)
        return {"experts": experts, "verdict": verdict, "rework": rework_calls,
                "claims": pipe._last_claims, "sim": sim, "comm": comm,
                "verify": verify}
    finally:
        P.ask_with_tools = orig


print("== A. 仿真与理论一致：不回退，比对结果留在专家产物上 ==")
r = run_case(SIM_CODE_OK, ["【通过】结论一致。"])
sim_e = [e for e in r["experts"] if e["expert"] == "sim"][0]
check("sim_check 已挂到专家产物上", bool(sim_e.get("sim_check")))
check("一致时判通过", sim_e["sim_check"]["ok"] is True)
check("一致时不触发返工", not r["rework"] and not sim_e.get("sim_reworked"))
check("sim_agent 只被调用一次", len(r["sim"].prompts) == 1)

print("== B. 仿真差两个数量级：自动回退 sim_agent 返工一次 ==")
r2 = run_case(SIM_CODE_BAD, ["【通过】"], rework_code=SIM_CODE_OK)
sim_e2 = [e for e in r2["experts"] if e["expert"] == "sim"][0]
check("首次比对判不合格", len(r2["rework"]) == 1,
      str(r2["rework"][0]["n_fail"]) + " 点超差" if r2["rework"] else "")
check("已回退 sim_agent", sim_e2.get("sim_reworked") is True)
check("sim_agent 收到两次调用", len(r2["sim"].prompts) == 2, str(len(r2["sim"].prompts)))
check("返工提示里带真实偏差数字表",
      "基准：comm_lib.theo_ber(qpsk/awgn)" in r2["sim"].prompts[1]
      and "Eb/N0=0 dB" in r2["sim"].prompts[1]
      and "数量级" in r2["sim"].prompts[1])
check("返工提示点到具体病因", "能量归一化" in r2["sim"].prompts[1])
r2_ok = sim_e2.get("sim_check", {}).get("ok")
check("返工后重新比对已通过", r2_ok is True, str(r2_ok))
check("返工后的产物覆盖了原回答", "0.0786" in sim_e2["answer"])

print("== C. 校验条目只发回对应专家本人 ==")
verdict_c = """【有条件通过】
链路预算需核对。

〔校验条目〕[
 {"claim": "10MHz、SNR=10dB 容量约 34.6Mbps", "expert": "comm", "tool": "comm_lib",
  "args": {"action": "shannon", "bandwidth": 1e7, "snr_db": 10},
  "claimed": 34580000, "passed": true},
 {"claim": "QPSK 4dB 误码率 1.25e-2", "expert": "sim", "tool": "comm_lib",
  "args": {"action": "theo_ber", "scheme": "qpsk", "channel": "awgn",
           "ebn0_db": "4"}, "claimed": 0.0125, "passed": true}
]〔/校验条目〕
"""
r3 = run_case(SIM_CODE_OK, [verdict_c, "【通过】"])
check("解析出 2 条校验条目", len(r3["claims"]) == 2, str(len(r3["claims"])))
check("工具复算后都通过", all(c["passed"] is True for c in r3["claims"]),
      str([c.get("依据") for c in r3["claims"]]))
check("全都通过时不发起修正", len(r3["sim"].prompts) == 1 and len(r3["comm"].prompts) == 1)

print("== D. 工具证伪时只把失败条目发回本人 ==")
verdict_d = """【有条件通过】

〔校验条目〕[
 {"claim": "10MHz、SNR=10dB 容量约 99Mbps", "expert": "comm", "tool": "comm_lib",
  "args": {"action": "shannon", "bandwidth": 1e7, "snr_db": 10},
  "claimed": 99000000, "passed": true},
 {"claim": "QPSK 4dB 误码率 1.25e-2", "expert": "sim", "tool": "comm_lib",
  "args": {"action": "theo_ber", "scheme": "qpsk", "channel": "awgn",
           "ebn0_db": "4"}, "claimed": 0.0125, "passed": true}
]〔/校验条目〕
"""
r4 = run_case(SIM_CODE_OK, [verdict_d, "【通过】\n〔校验条目〕[]〔/校验条目〕"])
by_claim = {c["claim"]: c for c in r4["claims"]}
cap = by_claim.get("10MHz、SNR=10dB 容量约 99Mbps")
check("容量那条在最终台账里被工具证伪",
      cap is not None and cap["passed"] is False, str(cap and cap.get("依据")))
r4_initial = adjudicate_claims(extract_claims(verdict_d))
check("首轮复算即发现 1 条被证伪",
      len([c for c in r4_initial if c["passed"] is False]) == 1)
check("comm 被要求修正", len(r4["comm"].prompts) == 2, str(len(r4["comm"].prompts)))
check("sim 未被牵连（其条目通过）", len(r4["sim"].prompts) == 1,
      str(len(r4["sim"].prompts)))
check("发给 comm 的提示只含它自己那条",
      "99Mbps" in r4["comm"].prompts[1] and "QPSK 4dB 误码率" not in r4["comm"].prompts[1])
check("提示里带工具复算出的真实数值",
      "34594316" in r4["comm"].prompts[1] or "3.45943e+07" in r4["comm"].prompts[1],
      r4["comm"].prompts[1][-260:].replace("\n", " "))

print("\n" + ("全部通过" if not FAILS else f"失败 {len(FAILS)} 项: {FAILS}"))
sys.exit(1 if FAILS else 0)
