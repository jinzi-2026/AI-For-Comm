# -*- coding: utf-8 -*-
"""弄清报告里互相矛盾的数字：哪些是“被证伪的中间版本”，哪些是最终结论；最终阈值表到底写了什么。"""
import os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.stdout.reconfigure(encoding="utf-8")
t = open(os.path.join(ROOT, "outputs", "ldpc_sc_report.txt"), encoding="utf-8").read()


def ctx(pat, n=3, w=230):
    ms = list(re.finditer(pat, t))
    print(f"\n== /{pat}/ 命中 {len(ms)}")
    for m in ms[:n]:
        print("   …" + t[max(0, m.start() - w): m.end() + w] + "…")


ctx(r"0\.5160", 2, 300)
ctx(r"0\.4875", 2, 300)
ctx(r"0\.4771", 1, 300)
ctx(r"双侧正确值区间", 1, 400)
ctx(r"预算(不足|充足)", 2, 250)
print("\n##### 报告中‘结论/最终/判定’里关于 w 与阈值的句子")
ctx(r"(最终|结论|复现结果)[^。]{0,40}(阈值|0\.48)", 4, 200)
print("\n##### 是否有任何地方出现‘已复现/成功复现/吻合’ ")
for k in ("已复现", "成功复现", "完全吻合", "与论文一致", "吻合", "未复现", "未能复现", "待验证"):
    print(f"{k:<8} {len(re.findall(k, t))}")
