# -*- coding: utf-8 -*-
"""验证执行层的超时行为：超时要保留已打印的输出与图表，而不是整个丢弃。
用真实子进程（不 mock），因为缺陷就出在 subprocess.run 超时丢输出的方式上。"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")

from tools import sim_tools                       # noqa: E402
from tools.sim_tools import execute_python_code   # noqa: E402

FAILS = []


def check(cond, msg):
    print(("[PASS] " if cond else "[FAIL] ") + msg)
    if not cond:
        FAILS.append(msg)


# 1) 正常执行
o = execute_python_code('print("hello", flush=True)', timeout=30)
check(o["ok"] and "hello" in o["stdout"] and not o["timed_out"], "正常执行：ok、有输出、无超时标记")

# 2) 分批 print 后卡死：超时前的结果必须留下
code = """
import time
for w in (1, 2, 3):
    print(f"w={w} threshold=0.{48+w}11", flush=True)
print("START_LONG", flush=True)
time.sleep(30)
print("NEVER", flush=True)
"""
t = time.time()
o = execute_python_code(code, timeout=10)
dt = time.time() - t
check(not o["ok"] and o["timed_out"], "超时：ok=False 且 timed_out=True")
check("w=1" in o["stdout"] and "w=3" in o["stdout"], f"超时前已打印的三行全部保留：{o['stdout']!r}")
check("NEVER" not in o["stdout"], "超时后的输出没有被伪造进来")
check("超时" in o["stderr"] and "已保留" in o["stderr"], "stderr 说明超时+已保留部分输出")
check(dt < 25, f"按时被杀掉（{dt:.1f}s），没有等满 sleep 30s")

# 3) 超时也能回收已保存的图表
code_png = """
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt, time
plt.plot([1,2,3],[1,4,9]); plt.savefig("a.png")
print("saved", flush=True)
time.sleep(30)
"""
o = execute_python_code(code_png, timeout=8)
check(o["timed_out"] and len(o["images"]) == 1, f"超时前保存的图表照常回收（{len(o['images'])} 张）")

# 4) 上限与默认值
check(sim_tools.MAX_TIMEOUT == int(os.environ.get("SIM_MAX_TIMEOUT", "300")), f"上限为 300（{sim_tools.MAX_TIMEOUT}）")
check(sim_tools.DEFAULT_TIMEOUT == 90, "默认仍为 90 秒")
o = execute_python_code('print("x")', timeout=9999)
check(o["ok"], "超过上限的 timeout 被夹到上限而不是报错")

# 5) 工具层把超时状态透给模型
r = sim_tools.run_python("import time\nprint('partial', flush=True)\ntime.sleep(30)", timeout=5)
check(r["ok"] is False, "run_python 超时返回 ok=False")
check("超时" in str(r["result"].get("超时", "")), "结果里带“超时”说明")
check("partial" in str(r["result"].get("标准输出", "")), "部分输出仍交给模型")
r0 = sim_tools.run_python("print('ok')", timeout=30)
check("超时" not in r0["result"], "正常执行不出现超时字段")

print("\n全部通过" if not FAILS else f"\n{len(FAILS)} 项失败")
sys.exit(1 if FAILS else 0)
