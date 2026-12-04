# -*- coding: utf-8 -*-
"""对照 ldpc_sc_reference 的基准值，逐项核对报告 / 各专家产出。
基准（我独立算的）：BP(3,6)=0.4294；SC w=1:0.4294, w=2,3,4:0.4881, w=6,8:0.4882；MAP(3,6)≈0.4881；Shannon 极限 0.5。"""
import json, os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.stdout.reconfigure(encoding="utf-8")

h = open(os.path.join(ROOT, "outputs", "research_20261023_131339.html"), encoding="utf-8").read()
t = re.sub(r"<style.*?</style>|<script.*?</script>|<img[^>]*>", "", h, flags=re.S)
t = re.sub(r"<[^>]+>", " ", t)
t = re.sub(r"\s+", " ", t)
open(os.path.join(ROOT, "outputs", "ldpc_sc_report.txt"), "w", encoding="utf-8").write(t)
print("报告纯文本长度:", len(t))

def ctx(pat, n=3, w=110):
    ms = list(re.finditer(pat, t))
    print(f"\n== /{pat}/  命中 {len(ms)} 次")
    for m in ms[:n]:
        print("   …" + t[max(0, m.start() - w): m.end() + w] + "…")

for p in (r"0\.4294", r"0\.488\d?", r"0\.4999|0\.499\d", r"0\.5\b"):
    ctx(p, 2)
print("\n=== 关键概念是否分清 ===")
for k in ("MAP 阈值", "BP 阈值", "阈值饱和", "Shannon", "波", "终止", "边界"):
    print(f"{k:<8} 出现 {len(re.findall(k, t))} 次")
i = t.find("摘要")
print("\n=== 摘要 ===\n", t[i:i + 900])
