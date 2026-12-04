"""临时冒烟测试：core/report.py 渲染 sim_check 与 claims 两个新章节。

不联网、不调平台。跑完可删。
"""
import io
import sys

sys.path.insert(0, ".")
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from core.evidence import adjudicate_claims, extract_claims
from core.report import generate_research_report

FAILS = []


def check(name, cond, extra=""):
    print(("  PASS  " if cond else "  FAIL  ") + name + (f"  {extra}" if extra else ""))
    if not cond:
        FAILS.append(name)


sim_check = {
    "scheme": "qpsk", "channel": "awgn",
    "points": [
        {"ebn0_db": 0.0, "ber": 0.0786, "ber_theo": 0.0786, "nbits": 500000,
         "dev_decades": 0.0, "tolerance": 0.5, "ok": True},
        {"ebn0_db": 4.0, "ber": 0.0125, "ber_theo": 0.0125, "nbits": 500000,
         "dev_decades": 0.0, "tolerance": 0.5, "ok": True},
        {"ebn0_db": 10.0, "ber": 3.9e-6, "ber_theo": 3.9e-6, "nbits": 1000,
         "dev_decades": None, "tolerance": None, "ok": None, "note": "样本量不足，不判"},
    ],
    "worst_decades": 0.02, "n_points": 3, "n_fail": 0, "n_skip": 1,
    "ok": True, "judged": 2, "基准": "comm_lib.theo_ber(qpsk/awgn)",
}

experts = [
    {"question": "QPSK 在 AWGN 信道下的误码率", "expert": "sim", "agent": "sim_agent",
     "answer": "仿真结果见下表。", "images": [], "sim_check": sim_check,
     "tools_used": ["通信算法库"]},
    {"question": "链路预算", "expert": "comm", "agent": "comm_agent",
     "answer": "链路预算结论。", "images": []},
]

plan = {"topic": "测试课题", "planner": "planner",
        "angles": [{"question": "QPSK 在 AWGN 信道下的误码率", "expert": "sim"}]}
verdict = "【通过】结论一致。"
claims = adjudicate_claims(extract_claims(
    "【通过】\n〔校验条目〕["
    '{"claim": "QPSK 在 4dB 时误码率约 1.25e-2", "expert": "sim", '
    '"tool": "comm_lib", "args": {"action": "theo_ber", "scheme": "qpsk", '
    '"channel": "awgn", "ebn0_db": "4"}, "claimed": 0.0125, "passed": true}, '
    '{"claim": "该方案工程可行", "expert": "comm", "tool": "none", '
    '"args": {}, "claimed": null, "passed": true}'
    "]〔/校验条目〕"))

path = generate_research_report(
    topic="测试课题", plan=plan, literature="文献综述正文。", experts=experts,
    verdict=verdict, total_time="12", output_dir="outputs/_smoke", claims=claims)

html = open(path, encoding="utf-8").read()
print(f"  报告: {path}  ({len(html)} 字符)")

check("渲染出仿真↔理论比对表", "仿真↔理论逐点定量比对" in html)
check("表里带仿真误码率与理论误码率", "7.860e-02" in html and "1.250e-02" in html)
check("表里带比照基准", "comm_lib.theo_ber(qpsk/awgn)" in html)
check("未判点标注样本量不足", "样本量不足" in html)
check("渲染出结论复核台账章节", "结论复核台账" in html)
check("台账里带自报数值列", "自报数值" in html)
check("台账里带工具输出与依据", "本地工具复算" in html)
check("工具算不了的条目标注依据",
      "语义类结论，本地工具算不了" in html)
check("章节号不与校验意见冲突",
      html.count("结论复核台账") == 1 and "Ⅶ</span><h2>校验意见" in html)
check("新增样式已注入", ".sc-table" in html and ".sim-check" in html)
check("无 claims 时不渲染空台账",
      "结论复核台账" not in (lambda p: open(p, encoding="utf-8").read())(
          generate_research_report(
              topic="t", plan=plan, literature="l", experts=experts[:1],
              verdict="【通过】", output_dir="outputs/_smoke", claims=None)))

print("\n" + ("全部通过" if not FAILS else f"失败 {len(FAILS)} 项: {FAILS}"))
sys.exit(1 if FAILS else 0)
