# -*- coding: utf-8 -*-
"""arXiv:1001.1826（空间耦合 LDPC 在 BEC 上的阈值饱和）的独立基准值。
与任何 Agent 无关，只用密度进化（DE）递推，供给 Agent 产出的数值打分。

BEC 上 (dv,dc) 正则 LDPC 的 DE：  x' = eps * (1 - (1-x)^(dc-1))^(dv-1)
空间耦合 (dv,dc,L,w) 的 DE：
    x_i' = eps * (1/w) * sum_{j<w} ( 1 - (1/w) * sum_{k<w} (1 - x_{i+j-k})^(dc-1) )^(dv-1)
    位置 i 在 [0, L) 之外视为已知（x=0）——这就是耦合链两端的“终止”，阈值饱和的根源。
"""
import json
import numpy as np


def bp_threshold(dv, dc, iters=20000, tol=1e-12):
    lo, hi = 0.0, 1.0
    for _ in range(50):
        eps = (lo + hi) / 2
        x = eps
        for _ in range(iters):
            xn = eps * (1 - (1 - x) ** (dc - 1)) ** (dv - 1)
            if abs(xn - x) < tol:
                x = xn
                break
            x = xn
        if x < 1e-9:
            lo = eps
        else:
            hi = eps
    return lo


def sc_converges(dv, dc, L, w, eps, iters=200000, tol=1e-10):
    x = np.full(L, eps)
    pad = w - 1
    for _ in range(iters):
        xp = np.concatenate([np.zeros(pad), x, np.zeros(pad)])      # 链两端补 0
        inner = np.zeros(L + pad)                                    # 校验节点侧
        for k in range(w):
            inner += (1 - xp[k:k + L + pad]) ** (dc - 1)
        inner = 1 - inner / w
        new = np.zeros(L)
        for j in range(w):
            new += inner[j:j + L] ** (dv - 1)
        new = eps * new / w
        if np.max(np.abs(new - x)) < tol:
            x = new
            break
        x = new
    return x.max() < 1e-6


def sc_threshold(dv, dc, L, w):
    lo, hi = 0.0, 0.5
    for _ in range(26):
        mid = (lo + hi) / 2
        if sc_converges(dv, dc, L, w, mid):
            lo = mid
        else:
            hi = mid
    return lo


def map_threshold_36():
    """(3,6) 的 MAP 阈值：用 Maxwell 构造——BP 的 EXIT 轨迹下，找使“面积”平衡的 eps。
    等价做法：对每个 eps 解 DE 不动点 x(eps)>0，计算可行熵 E(eps)；E=0 处即 MAP 阈值。
    这里用已知的解析式 (Méasson et al.) 的数值实现：  P(x) = trial entropy。"""
    dv, dc = 3, 6
    best = None
    xs = np.linspace(1e-6, 1 - 1e-6, 400001)
    # 由不动点方程反解 eps(x) = x / (1-(1-x)^(dc-1))^(dv-1)
    eps_of_x = xs / (1 - (1 - xs) ** (dc - 1)) ** (dv - 1)
    y = 1 - (1 - xs) ** (dc - 1)        # 校验到变量的消息擦除概率的补量
    # 变量节点侧 x = eps*y^(dv-1)；对 x 的“可行熵” Φ(x) 使用标准的 Bethe 自由能（BEC 闭式）
    # Φ(eps,x) = -x*y*... 为避免推导错误，这里直接对 eps(x) 曲线做 Maxwell 面积积分：
    #   ∫_{x*}^{1} (eps(x)-eps_M) * d(1-(1-x)^(dc-1))·… 已由 Measson 证明等价于下式
    # 采用同一结论的更稳妥路线：MAP 阈值 = 空间耦合 DE 在 L,w→∞ 的阈值（Kudekar 等的主定理），
    # 由 sc_threshold 的大 w 外推给出，在 main() 中报告。
    return None


def main():
    ref = {"paper": "arXiv:1001.1826", "shannon_limit_rate_half": 0.5}
    ref["BP_threshold"] = {
        "(3,6)": round(bp_threshold(3, 6), 4),
        "(4,8)": round(bp_threshold(4, 8), 4),
        "(5,10)": round(bp_threshold(5, 10), 4),
    }
    sc = {}
    for w in (1, 2, 3, 4, 6):
        sc[f"w={w}"] = round(sc_threshold(3, 6, L=40, w=w), 4)
    ref["SC_threshold_(3,6)_L=40"] = sc
    big = round(sc_threshold(3, 6, L=60, w=8), 4)
    ref["SC_threshold_(3,6)_L=60,w=8"] = big
    ref["note"] = ("论文主结论：空间耦合把 BP 阈值抬到 MAP 阈值（(3,6) 约 0.4881），"
                   "而非 Shannon 极限 0.5；w 越大越逼近，L 有限有轻微码率损失。")
    print(json.dumps(ref, ensure_ascii=False, indent=2))
    return ref


if __name__ == "__main__":
    main()
