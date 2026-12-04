# -*- coding: utf-8 -*-
"""取证：sim 终答里的 Python 代码 —— 单独拿出来跑，要多久？输出什么？
这回答“流水线 120 秒超时 (04:41:32) 是模型代码本身太重，还是预算设置太小”。
报告文本里无法还原 sim 全文，所以用 logs 之外的 outputs 里留下的内容：从报告 HTML 的“展开本专家原文全貌”里取 sim 代码块。"""
import os, re, sys, time, html
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.stdout.reconfigure(encoding="utf-8")
from tools.sim_tools import extract_python_code, execute_python_code

h = open(os.path.join(ROOT, "outputs", "research_20261023_131339.html"), encoding="utf-8").read()
blocks = re.findall(r"<pre[^>]*>(.*?)</pre>", h, re.S)
print("报告里 <pre> 块数:", len(blocks))
py = [html.unescape(re.sub(r"<[^>]+>", "", b)) for b in blocks]
py = [b for b in py if ("import numpy" in b or "np." in b) and len(b) > 300]
print("疑似 Python 代码块:", [len(b) for b in py])
if not py:
    sys.exit("报告里没有保留 sim 代码，无法单独计时")

code = max(py, key=len)
print("取最长一块，行数", len(code.splitlines()))
for tmo in (120, 180):
    t = time.time()
    out = execute_python_code(code, timeout=tmo)
    dt = time.time() - t
    print(f"\ntimeout={tmo}s → ok={out['ok']} 用时 {dt:.0f}s")
    print("stdout 尾:", (out.get('stdout') or '')[-600:].replace("\n", " | "))
    print("stderr 尾:", (out.get('stderr') or '')[-200:])
    if out["ok"]:
        break
