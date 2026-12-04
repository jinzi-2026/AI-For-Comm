# -*- coding: utf-8 -*-
"""临时校验 comm_lib.capacity 的数值与退化保护。跑完即删。"""
import io
import json
import sys

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, ".")

from tools.registry import execute


def show(title, args):
    print("== " + title + " ==")
    r = execute("comm_lib", args)
    print(json.dumps(r, ensure_ascii=False, indent=1)[:1200])
    print()


show("siso 20MHz", {"action": "capacity", "mode": "siso", "bandwidth": 2e7,
                    "snr_db": "0,5,10,15,20"})
show("sm 4x4", {"action": "capacity", "mode": "sm", "ntx": 4, "nrx": 4,
                "bandwidth": 2e7, "snr_db": "0,10,20"})
show("bf 4x4", {"action": "capacity", "mode": "bf", "ntx": 4, "nrx": 4,
                "bandwidth": 2e7, "snr_db": "0,10,20"})
show("mrc 1x2", {"action": "capacity", "mode": "mrc", "ntx": 1, "nrx": 2,
                 "snr_db": "0,10"})
show("sm_ergodic 4x4 (n_real=500)", {"action": "capacity", "mode": "sm_ergodic",
                                     "ntx": 4, "nrx": 4, "snr_db": "0,10",
                                     "n_real": 500})
show("默认参数（snr_db 缺省应为 0..20 步长5）", {"action": "capacity"})
show("shannon 兼容整数 snr_db", {"action": "shannon", "bandwidth": 2e7, "snr_db": 10})

print("== 退化保护 ==")
for bad in [{"action": "capacity", "mode": "sm", "ntx": 1, "nrx": 1},
            {"action": "capacity", "mode": "mrc", "nrx": 1},
            {"action": "capacity", "mode": "mimo"},
            {"action": "capacity", "ntx": 0, "nrx": 2}]:
    print(json.dumps(execute("comm_lib", bad), ensure_ascii=False)[:160])
