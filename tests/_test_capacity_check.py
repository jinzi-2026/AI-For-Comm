# -*- coding: utf-8 -*-
"""临时校验 capacity 解析链与逐点比对（含口径/量纲/退化）。跑完即删。"""
import io
import json
import sys

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, ".")

from core.evidence import check_sim_vs_capacity, parse_capacity_points
from core.tool_driver import _detect_antennas, _detect_cap_mode

TOPIC = "面向 5G NR 的 MIMO-OFDM 系统信道容量与频谱效率分析，4x4 空间复用，带宽 20 MHz"

CASES = [
    ("JSON 键名 bps/Hz（标准）",
     '{"snr_db": [0, 5, 10], "频谱效率_bps_per_hz": [1.0, 2.0574, 3.4594]}'),
    ("JSON 键名 bps（比特率口径，20MHz）",
     '{"snr_db": [0, 5, 10], "容量_bps": [2.0e7, 4.1147e7, 6.9189e7]}'),
    ("英文键 capacity_bps",
     '{"snr_db": [0, 5, 10], "capacity_bps": [2.0e7, 4.1147e7, 6.9189e7]}'),
    ("带标签行",
     "SNR = 0 dB, 频谱效率 = 1.0 bps/Hz\n"
     "SNR = 5 dB, 频谱效率 = 2.0574 bps/Hz\n"
     "SNR = 10 dB, 频谱效率 = 3.4594 bps/Hz"),
    ("表格",
     "SNR(dB)   频谱效率(bps/Hz)\n0        1.0000\n5        2.0574\n10       3.4594"),
    ("偏离 100 倍（应判失败）",
     '{"snr_db": [0, 5, 10], "频谱效率_bps_per_hz": [100.0, 205.74, 345.94]}'),
]

for title, stdout in CASES:
    print("== " + title + " ==")
    pts, unit = parse_capacity_points(stdout)
    print(f"  解析: {len(pts)} 点, unit={unit}, 首点={pts[0] if pts else None}")
    r = check_sim_vs_capacity(TOPIC, stdout, bandwidth=2e7, mode="sm",
                              ntx=4, nrx=4)
    if not r:
        print("  比对: None")
    else:
        print(f"  比对: ok={r['ok']} n_fail={r['n_fail']} n_skip={r['n_skip']} "
              f"worst={r['worst_decades']} 基准={r['基准']}")
        for row in r["points"]:
            print(f"    SNR={row['snr_db']} 仿真η={row['eta_sim']} "
                  f"理论η={row['eta_theo']} 偏差={row['dev_decades']} "
                  f"容差={row['tolerance']} ok={row['ok']}")
    print()

print("== 口径/天线识别 ==")
for t in ["4x4 空间复用", "各态历经容量", "波束赋形 8x8", "最大比合并 1x4",
          "单天线 SISO", "Nt=2, Nr=4", "4发4收", "信道容量"]:
    print(f"  {t!r:26} -> mode={_detect_cap_mode(t)!r:12} 天线={_detect_antennas(t)}")

print()
print("== 口径认不出且多天线（应返回 None，不猜）==")
r = check_sim_vs_capacity("MIMO 系统容量", CASES[0][1], bandwidth=2e7, mode="",
                          ntx=0, nrx=0)
print("  ", r if r is None else f"ok={r['ok']} mode={r['mode']}")

print()
print("== 未写明带宽的比特率口径（应判不判）==")
r = check_sim_vs_capacity("单天线 SISO 容量", CASES[1][1], bandwidth=0.0,
                          mode="siso", ntx=1, nrx=1)
if r:
    print(f"   ok={r['ok']} n_skip={r['n_skip']} "
          f"note={r['points'][0].get('note')}")
else:
    print("   None")
print()
print(json.dumps({"done": True}, ensure_ascii=False))
