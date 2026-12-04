# -*- coding: utf-8 -*-
"""变异检查：故意改坏每个模板，确认对应 testbench 真的会判 FAIL（防止测试空转全 PASS）。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_hw_idioms as T  # noqa: E402

MUTANTS = {
    "sync_fifo": ("(wp[AW] != rp[AW])", "(wp[AW] == rp[AW])"),
    "fsm_101":   ("S2:      nx = din ? S1 : S0;", "S2:      nx = din ? S0 : S0;"),
    "cnt":       ("(q == N-1) ? 0", "(q == N) ? 0"),
    "hs_reg":    ("if (in_valid && in_ready) out_data", "if (in_valid) out_data"),
    "edge_det":  ("sig & ~d", "sig | ~d"),
    "sync_2ff":  ("{s[0], d_async}", "{s[0], s[0]}"),
    "rst_sync":  ("{r[0], 1'b1}", "2'b11"),
    "bec_stage": ("t[16] ? 16'hFFFF : t[15:0]", "t[15:0]"),
}

bad = 0
for mod, (old, new) in MUTANTS.items():
    code = T.CODE[mod]
    assert old in code, f"{mod}: 变异点不在模板里（模板被改过？）"
    check, _ = T.sim(code.replace(old, new), T.TBS[mod])
    killed = bool(check) and not check.get("ok")
    bad += 0 if killed else 1
    print(f"[{'KILLED' if killed else 'SURVIVED'}] {mod:<10} {old!r} -> {new!r}")
print("\n所有变异体都被 testbench 抓住" if not bad else f"\n{bad} 个变异体存活：对应 testbench 抓不住该类错误")
sys.exit(1 if bad else 0)
