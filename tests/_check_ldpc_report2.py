# -*- coding: utf-8 -*-
"""核实三件事：
 A) 报告里写的“耦合 DE 复算平坦于 0.4999”是哪里算的、为什么错（是 sim_agent 的代码有 bug，还是验证环节的复算有 bug？）
 B) 报告里的公式 / 参数有无硬错：摘要写 x_{l+1}=eps[1-(1-x)^5]^2（这是 d_v=3,d_c=6 的正确形式吗？）
    子问题 1 的文字写“d_v=2,d_c=6”——与 (3,6) 矛盾？
 C) 阈值表 w=1,2,3,4,6 报告里给出的数字
"""
import os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.stdout.reconfigure(encoding="utf-8")
t = open(os.path.join(ROOT, "outputs", "ldpc_sc_report.txt"), encoding="utf-8").read()


def ctx(pat, n=4, w=160):
    ms = list(re.finditer(pat, t))
    print(f"\n== /{pat}/ 命中 {len(ms)}")
    for m in ms[:n]:
        print("   …" + t[max(0, m.start() - w): m.end() + w] + "…")


print("##### B) 参数一致性")
ctx(r"d_v\s*=\s*2", 3)
ctx(r"d_v\s*=\s*3", 2)
ctx(r"\(1-\(1-x_\\ell\)\^\{?d_c-1\}?\)\^\{?d_v-1", 2)
print("\n##### A) 0.4999 的来源")
ctx(r"平坦", 4, 220)
ctx(r"未重现|实现问题|边界", 3, 200)
print("\n##### C) 阈值表（w=1,2,3,4,6 附近的数字）")
for w in (1, 2, 3, 4, 6):
    ms = list(re.finditer(rf"w\s*=\s*{w}\b[^。；]{{0,60}}0\.\d{{3,5}}", t))
    print(f"w={w}:", [m.group(0)[:90] for m in ms[:3]])
