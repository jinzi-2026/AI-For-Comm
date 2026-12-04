# -*- coding: utf-8 -*-
"""arXiv:0807.3917 (Arikan, Channel polarization) 在 BEC 上的独立基准值。
与 Agent 无关，仅用于给 Agent 产出的数值/结论打分。"""
import json
import numpy as np


def bec_polarize(eps, n):
    """返回 N=2^n 个合成信道的 Bhattacharyya 参数 Z（BEC 下即擦除概率，容量 I=1-Z）。"""
    z = np.array([eps])
    for _ in range(n):
        z = np.concatenate([2 * z - z ** 2, z ** 2])   # 先 W^-，再 W^+
    return z


def main():
    eps = 0.5
    ref = {"eps": eps, "capacity": 1 - eps, "by_n": {}}
    for n in (4, 6, 8, 10, 12):
        z = bec_polarize(eps, n)
        I = 1 - z
        N = len(z)
        ref["by_n"][N] = {
            "sum_I_over_N": float(I.mean()),                          # 容量守恒 -> 1-eps
            "frac_good(I>0.99)": float((I > 0.99).mean()),            # -> 1-eps
            "frac_bad(I<0.01)": float((I < 0.01).mean()),             # -> eps
            "frac_middle": float(((I >= 0.01) & (I <= 0.99)).mean()), # -> 0
        }
    # 单步恒等式检验
    zs = np.linspace(0, 1, 11)
    ref["identity_max_err"] = float(np.max(np.abs((1 - (2 * zs - zs ** 2)) + (1 - zs ** 2) - 2 * (1 - zs))))
    # 论文里的 BEC 例子：N=8, eps=0.5 的八个信道容量
    ref["N8_I"] = [round(float(x), 6) for x in (1 - bec_polarize(0.5, 3))]
    # 信道可靠度 Z(W)<=sqrt(1-I^2)? 取 N=1024 的 SC 误块率联合界（选最好的 K 个信道）
    z = bec_polarize(eps, 10)
    order = np.argsort(z)
    for rate in (0.3, 0.4, 0.5):
        k = int(rate * 1024)
        ref[f"union_bound_BLER_R={rate}"] = float(min(1.0, z[order[:k]].sum()))
    print(json.dumps(ref, ensure_ascii=False, indent=2))
    return ref


if __name__ == "__main__":
    main()
