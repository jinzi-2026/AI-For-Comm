# -*- coding: utf-8 -*-
"""直接探测本地索引：绕过模型，看 sqlite 里到底有什么、什么查询能命中。"""
import os, sqlite3, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import local_assets as L

db = os.path.join(L.ASSET_DIR, L.INDEX_NAME)
con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
print("tables:", [r[0] for r in con.execute("select name from sqlite_master where type in ('table','view')")])
print("passages per kb:")
for kb, n in con.execute("select kb_code, count(*) from passages group by kb_code"):
    print("  ", kb, L._KBS.get(kb, ("?",))[0], n)
print("sample math passage tokens column(s):", [d[1] for d in con.execute("pragma table_info(passages)")])

AG = {"local_math_search": "math_agent", "local_3gpp_search": "comm_agent",
      "local_hardware_search": "hw_agent", "local_standard_search": "sim_agent"}
tests = [("local_math_search", q) for q in ("香农", "信道容量", "香农信道容量公式 前提假设", "channel capacity", "Shannon")] + \
        [("local_3gpp_search", q) for q in ("PDCCH", "Polar", "5G NR 的 PDCCH 采用什么信道编码")] + \
        [("local_hardware_search", q) for q in ("set_false_path", "false path", "Vivado")] + \
        [("local_standard_search", q) for q in ("BPSK", "BER", "BPSK BER")]
for name, q in tests:
    r = L.execute(name, {"query": q, "top_k": 3}, AG[name])
    m = r["result"]["matches"] if r["ok"] else None
    print(f"{name:<24} {q!r:<34} ok={r['ok']} n={len(m) if m is not None else r['result']}",
          (m[0]["citation"][:60] if m else ""))
