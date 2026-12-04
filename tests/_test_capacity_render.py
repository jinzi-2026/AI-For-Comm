# -*- coding: utf-8 -*-
"""临时校验容量比对表在报告里真的渲染出来（端到端）。跑完即删。"""
import io
import re
import sys

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, ".")

from core.evidence import check_sim_vs_capacity
from core.report import generate_research_report

TOPIC = "面向 5G NR 的 MIMO-OFDM 系统信道容量与频谱效率分析，4x4 空间复用，带宽 20 MHz"

# sim_agent 常打的形态：4x4 空间复用的频谱效率曲线，与理论列一致
STDOUT = ('{"snr_db": [0, 5, 10], '
          '"频谱效率_bps_per_hz": [4.0, 8.2295, 13.8377], "带宽_Hz": 2e7}')

check = check_sim_vs_capacity(TOPIC, STDOUT)
assert check, "比对返回 None"
print(f"比对结果: ok={check['ok']} mode={check['mode']} 天线={check['天线']} "
      f"基准={check['基准']} worst={check['worst_decades']}")
print(f"公式: {check.get('公式')}")

experts = [{"expert": "sim", "question": "容量仿真", "answer": "见下",
            "sim_check": check}]
plan = {"topic": TOPIC, "sub_questions": [{"expert": "sim", "question": "容量仿真"}]}
out = generate_research_report(TOPIC, plan, "文献略", experts, "校验略",
                               output_dir="outputs/_smoke")
html = open(out, encoding="utf-8").read()
print(f"\n报告: {out}  ({len(html)} 字符)")

def ck(name, cond):
    print(("  PASS  " if cond else "  FAIL  ") + name + (
        "" if isinstance(cond, bool) else f"  {cond}"))
    return bool(cond)

ok = True
ok &= ck("渲染出仿真↔理论比对表", "仿真↔理论逐点定量比对" in html)
ok &= ck("表头是 SNR 与频谱效率", "频谱效率 (bps/Hz)" in html)
ok &= ck("带容量基准（comm_lib.capacity）", "comm_lib.capacity(sm" in html)
ok &= ck("带口径与天线", "4x4" in html or "Nt=4xNr=4" in html)
ok &= ck("带解析式", "log2" in html)
ok &= ck("判定为通过（✓）", 'class="sc-ok"' in html and "仿真与理论一致" in html)
ok &= ck("未误用误码率表头", "仿真误码率" not in html)
ok &= ck("偏差列为 +0.00 附近", bool(re.search(r"[+±]0\.0\d", html)))
print("\n全部通过" if ok else "\n有失败项")
