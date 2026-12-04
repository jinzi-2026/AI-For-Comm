# -*- coding: utf-8 -*-
"""core/textutil 的回归测试：保头保尾截断、课题取值清单抽取与覆盖检查。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")

from core.textutil import clip_head_tail, required_values, missing_values  # noqa: E402

FAILS = []


def check(cond, msg):
    print(("[PASS] " if cond else "[FAIL] ") + msg)
    if not cond:
        FAILS.append(msg)


# ── 截断 ──
s = "HEAD" + "x" * 5000 + "TAIL"
c = clip_head_tail(s, 600)
check(len(c) <= 600, f"不超预算：{len(c)} ≤ 600")
check(c.startswith("HEAD") and c.endswith("TAIL"), "头尾都保留")
check("中间省略" in c, "标明省略")
check(clip_head_tail("短文本", 600) == "短文本", "未超限：原样返回")
check(clip_head_tail("", 600) == "" and clip_head_tail(None, 600) == "", "空/None 安全")
# 最终表在末尾：旧写法 [:600] 看不到，新写法看得到
final = "A" * 9000 + "\n最终阈值表 w=6 0.4882"
check("0.4882" not in final[:600] and "0.4882" in clip_head_tail(final, 600), "末尾的最终数值：旧截断丢、新截断留")
# 极小预算不崩
check(len(clip_head_tail("y" * 1000, 30)) < 1000, "极小 limit 不崩")

# ── 取值清单 ──
topic = "给出 w=1,2,3,4,6 的阈值表；(3,6,L,w) 链 L=200；SNR=0、5、10 dB"
rv = required_values(topic)
check(rv.get("w") == ["1", "2", "3", "4", "6"], f"抽到 w 清单：{rv.get('w')}")
check(rv.get("SNR") == ["0", "5", "10"], f"抽到 SNR 清单：{rv.get('SNR')}")
check("L" not in rv, "单点参数 L=200 不当作清单")
check(required_values("没有任何清单") == {}, "无清单：空")
check(required_values("w=1,2") == {}, "只有两个取值：不算清单")

# ── 覆盖检查 ──
full = "| w | 阈值 |\n| 1 | 0.4294 |\n| 2 | 0.4881 |\n| 3 | 0.4881 |\n| 4 | 0.4881 |\n| 6 | 0.4882 |"
check(missing_values(full, {"w": ["1", "2", "3", "4", "6"]}) == {}, "表格行首列写全：无缺")
part = "w=2 得 0.4875；w=3 需 2987 次迭代；w=1 退化为 0.4294"
m = missing_values(part, {"w": ["1", "2", "3", "4", "6"]})
check(m == {"w": ["4", "6"]}, f"只覆盖 1,2,3：缺 4,6 → {m}")
check(missing_values("w=12 已饱和", {"w": ["1", "2", "3"]}).get("w") == ["1", "2", "3"],
      "w=12 不误算作覆盖了 w=1/w=2")
check(missing_values("$w=4$ 时阈值", {"w": ["4"]}) == {}, "$w=4$ 形式认得")

print("\n全部通过" if not FAILS else f"\n{len(FAILS)} 项失败")
sys.exit(1 if FAILS else 0)
