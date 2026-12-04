"""临时冒烟测试：core/evidence.py 的解析 + 比对 + 条目复算三条链路。

不联网、不调平台，只用本地工具与合成 stdout。跑完可删。
"""
import io
import json
import sys

sys.path.insert(0, ".")
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from core.evidence import (adjudicate_claims, check_sim_vs_theory,
                           claims_by_expert, compare_with_theory, extract_claims,
                           failing_claims, parse_ber_points, render_claims,
                           render_sim_check)

FAILS = []


def check(name, cond, extra=""):
    print(("  PASS  " if cond else "  FAIL  ") + name + (f"  {extra}" if extra else ""))
    if not cond:
        FAILS.append(name)


print("== 1. parse_ber_points: 三种输出格式 ==")
json_out = """
运行结果如下:
{"ebn0_db": [0, 2, 4], "ber": [0.078, 0.037, 0.0125], "nbits": 200000}
"""
p = parse_ber_points(json_out)
check("JSON 格式解析出 3 点", len(p) == 3, str(len(p)))
check("JSON: nbits 抓到", p and p[0].get("nbits") == 200000)

labeled = """
Eb/N0 = 0 dB  误码率 = 7.8e-02
Eb/N0 = 2 dB  误码率 = 3.7e-02
Eb/N0 = 4 dB  误码率: 1.25e-02   nbits=200000
"""
p2 = parse_ber_points(labeled)
check("标签行解析出 3 点", len(p2) == 3, str(len(p2)))
check("标签行升序排列", p2 and [x["ebn0_db"] for x in p2] == [0, 2, 4])

table = """
EbN0(dB)   BER(sim)    BER(theory)
0          7.80e-02    7.90e-02
2          3.70e-02    3.75e-02
4          1.25e-02    1.25e-02
"""
p3 = parse_ber_points(table)
check("表格式解析出 3 点", len(p3) == 3, str(len(p3)))
check("表格: 理论列单独入库", p3 and abs((p3[0].get("ber_theo") or 0) - 0.079) < 1e-9)

check("空输入返回空", parse_ber_points("") == [])

print("== 2. compare_with_theory: 判定与容差 ==")
pts = parse_ber_points(json_out)
theory = {0: 0.0786, 2: 0.0375, 4: 0.0125}
r = compare_with_theory(pts, theory, "qpsk", "awgn")
check("一致的点判通过", r["ok"] is True, f"worst={r['worst_decades']}")
check("三点全部参与判定", r["judged"] == 3, f"judged={r['judged']}")

# 仿真比理论差 2 个数量级 -> 必须判失败
bad = [dict(p, ber=p["ber"] * 100) for p in pts]
rb = compare_with_theory(bad, theory, "qpsk", "awgn")
check("差 2 个数量级判失败", rb["ok"] is False and rb["n_fail"] == 3)

# 仿真优于理论 1 个数量级 -> 物理不可能，判失败
good = [dict(p, ber=p["ber"] / 10) for p in pts]
rg = compare_with_theory(good, theory, "qpsk", "awgn")
check("优于理论 1 个数量级也判失败", rg["ok"] is False)

# 样本量不足（误码事件 < 10）-> 该点不判；全表无可判点时整表报未判，不报「通过」
tiny = [{"ebn0_db": 10.0, "ber": 1e-6, "nbits": 1000}]
rt = compare_with_theory(tiny, {10.0: 1e-6}, "qpsk", "awgn")
check("样本量不足时 judged=0", rt["judged"] == 0 and rt["n_skip"] == 1)
check("样本量不足时不算失败也不假报通过",
      rt["ok"] is False and rt["n_fail"] == 0 and rt["judged"] == 0)

print("== 3. check_sim_vs_theory: 接 comm_lib 真实理论值 ==")
sim_stdout = json.dumps({"ebn0_db": [0, 2, 4, 6],
                         "ber": [0.0786, 0.0375, 0.0125, 0.00239],
                         "nbits": 500000})
res = check_sim_vs_theory("用 qpsk 在 awgn 信道下做蒙特卡洛仿真", sim_stdout)
check("能识别 scheme/channel 并取到理论基准",
      res is not None and res.get("基准"), str(res and res.get("基准")))
if res:
    check("与现实一致的仿真判通过", res["ok"] is True,
          f"worst={res['worst_decades']} n={res['n_points']}")
    print("   " + render_sim_check(res).splitlines()[0])

check("无代码/无输出时返回 None",
      check_sim_vs_theory("没有数值的一段话", "") is None)

print("== 4. claims: 解析 + 本地复算 ==")
verdict = """【有条件通过】
核心结论基本成立，但有一处载波容量需要核对。

〔校验条目〕[
 {"claim": "10MHz 带宽、SNR=10dB 时信道容量约 34.6 Mbps", "expert": "math",
  "tool": "comm_lib", "args": {"action": "shannon", "bandwidth": 10e6, "snr_db": 10},
  "claimed": 34580000, "passed": true, "reason": "香农公式"},
 {"claim": "QPSK 在 Eb/N0=4dB 时误码率约 1.25e-2", "expert": "comm",
  "tool": "comm_lib", "args": {"action": "theo_ber", "scheme": "qpsk",
  "channel": "awgn", "ebn0_db": "4"}, "claimed": 0.0125, "passed": true,
  "reason": "理论误码率"},
 {"claim": "该方案比香农限低 3dB，属于工程可行范围", "expert": "sim",
  "tool": "none", "args": {}, "claimed": null, "passed": true, "reason": "判断"}
]〔/校验条目〕
"""
claims = extract_claims(verdict)
check("解析出 3 条校验条目", len(claims) == 3, str(len(claims)))
check("中文键/英文键都归一化",
      all(("claim" in c and "tool" in c) for c in claims))

adjudicated = adjudicate_claims(claims)
tools_run = [c["本地复核"] for c in adjudicated if c.get("本地复核")]
check("两条带工具的条目被本地真跑", len(tools_run) == 2, str(len(tools_run)))
check("工具条目里至少一条执行成功",
      any(t.get("执行") == "成功" for t in tools_run), str(tools_run)[:200])
for c in adjudicated:
    if c.get("tool") == "none":
        continue
    check(f"复算有数值输出: {c['claim'][:16]}…",
          bool(c["本地复核"].get("工具输出")), str(c["本地复核"].get("说明", ""))[:80])
    print("       " + str(c["本地复核"].get("说明", ""))[:110])

# 故意把自报容量改错 -> 必须被工具证伪
import copy
wrong = copy.deepcopy(claims)
wrong[0]["claimed"] = 99000000
adj2 = adjudicate_claims(wrong)
check("自报数值对不上工具时判失败", adj2[0]["passed"] is False,
      str(adj2[0].get("依据")))
check("依据标注为本地工具复算", adj2[0].get("依据") == "本地工具复算")

print("== 5. 失败条目按专家归堆 ==")
adj3 = adjudicate_claims(copy.deepcopy(wrong))
bad_by = claims_by_expert(adj3)
check("失败条目归到 math 名下", "math" in bad_by, str(list(bad_by)))
check("failing_claims 只挑失败的", len(failing_claims(adj3)) == 1)
print("   " + render_claims(bad_by.get("math", [])).replace("\n", "\n   ")[:300])

print("\n== 6. 无条目时优雅降级 ==")
check("纯文本裁决返回空条目", extract_claims("【通过】没问题") == [])
check("空条目复算不炸", adjudicate_claims([]) == [])
check("空条目渲染为空串", render_claims([]) == "")

print("\n" + ("全部通过" if not FAILS else f"失败 {len(FAILS)} 项: {FAILS}"))
sys.exit(1 if FAILS else 0)
