# -*- coding: utf-8 -*-
"""v1 vs v2 LDPC 运行对比：核心数字、阈值表覆盖、截断前后的字数。"""
import os, re, sys, json
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.stdout.reconfigure(encoding="utf-8")

# 把 v2 报告文本保存
h2 = open(os.path.join(ROOT, "outputs", "research_20261023_154205.html"), encoding="utf-8").read()
t2 = re.sub(r"<style.*?</style>|<script.*?</script>|<img[^>]+>", "", h2, flags=re.S)
t2 = re.sub(r"<[^>]+>", " ", t2); t2 = re.sub(r"\s+", " ", t2)
open(os.path.join(ROOT, "outputs", "ldpc_sc_v2_report.txt"), "w", encoding="utf-8").write(t2)
t1 = open(os.path.join(ROOT, "outputs", "ldpc_sc_report.txt"), encoding="utf-8").read()

def count(t, p): return len(re.findall(p, t))
def hit(t, p): return bool(re.search(p, t))

print("=== 核心数值覆盖 ===")
for p in (r"0\.4294", r"0\.488[01]", r"0\.4999", r"Shannon.*0\.5|0\.5.*Shannon"):
    print(f"  v1: {count(t1, p):3d}次   v2: {count(t2, p):3d}次   /{p}/")

print("\n=== 阈值表：w=1,2,3,4,6 各值是否出现（正确范围 0.42–0.49）===")
for w in (1, 2, 3, 4, 6):
    # 找 "w=n ... 0.4xxx" 模式
    m1 = re.search(rf"w\s*[=:]\s*{w}\b[^0-9]{{0,80}}0\.(4[2-9]\d\d)", t1)
    m2 = re.search(rf"w\s*[=:]\s*{w}\b[^0-9]{{0,80}}0\.(4[2-9]\d\d)", t2)
    print(f"  w={w}:  v1={'0.'+m1.group(1) if m1 else '未找到'}   v2={'0.'+m2.group(1) if m2 else '未找到'}")

print("\n=== 关键词变化 ===")
for k in ("MAP 阈值", "BP 阈值", "波", "临界慢化", "收敛", "未复现", "待验证", "已复现"):
    print(f"  {k:<8}: v1={count(t1, k):3d}  v2={count(t2, k):3d}")

print("\n=== 摘要（v2 前 800 字）===")
i = t2.find("摘要"); print(t2[i:i+800])

print("\n=== 校验意见首段（v2）===")
r2 = json.load(open(os.path.join(ROOT, "outputs", "ldpc_sc_v2.result.json"), encoding="utf-8"))
print(r2["verdict_head"])
