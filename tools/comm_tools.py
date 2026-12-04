# -*- coding: utf-8 -*-
"""
通信算法库工具 —— 链路级仿真常用公式与算法的"标准答案库"

覆盖：香农容量、常见调制的理论误码率（AWGN/瑞利）、蒙特卡洛快速仿真。
定位：仿真 Agent 的曲线对不对、校验 Agent 想复核结论，直接调本工具拿
数值基准，不依赖大模型"心算"，杜绝公式记错。

实现说明：
- BPSK/QPSK：教科书精确式
- MQAM(16/64)：格雷映射方形星座，逐轴按 1D PAM 判决域做精确高斯积分
  （归一化到每比特能量 Eb=1），低信噪比不下瘫到 0.5
- 8PSK：Gray 映射并界 Ps/3
- 瑞利信道：BPSK/QPSK 精确闭合式；MQAM 不做（防误导）
- 蒙特卡洛：真实调制解调全链路仿真，随机种子固定可复现，与理论值同表输出
- MIMO 容量/频谱效率（capacity）：与 theo_ber 对称的逐点理论列，供"仿真只是
  画了条容量曲线"的课题也能逐点对表（2026-10-10 补，详见 _capacity_point 注释）
"""
import math
import re

import numpy as np
from scipy.special import erf, erfc

from tools.registry import tool

_SCHEMES = ("bpsk", "qpsk", "8psk", "16qam", "64qam")


def _qfunc(x):
    return 0.5 * erfc(np.asarray(x, dtype=float) / np.sqrt(2))


def _gray2bin_std(g):
    """格雷码转自然二进制。"""
    b, mask = 0, g
    while mask:
        b ^= mask
        mask >>= 1
    return b


def _axis_levels(bits_per_axis: int):
    """返回 (格雷索引->电平 列表)。索引 i 的电平由格雷码决定，
    相邻索引电平相邻（保证单门限错一比特）。"""
    k = 1 << bits_per_axis
    mags = [2 * j - k + 1 for j in range(k)]           # -k+1,-k+3,...,k-1
    table = [0] * k
    for idx in range(k):                                # idx 为格雷码，值→幅度序号
        binv = _gray2bin_std(idx)
        table[idx] = mags[binv]
    return table                                        # 下标 = 格雷比特值


def _qam_awgn_ber(M, ebno_lin):
    """方形 QAM 格雷映射精确比特错率：逐轴按 1D PAM 判决域做高斯积分。

    星座归一化到每比特能量 Eb=1；I/Q 两轴独立同分布，故总 Pb = 单轴 Pb。
    相比并界近似，低信噪比段不会失真地饱和到 0.5。
    """
    ebno = np.asarray(ebno_lin, dtype=float)
    b = int(round(math.log2(M)))                  # 每符号比特数
    ba = b // 2                                   # 每轴比特数
    k = 1 << ba                                   # 每轴电平数
    d = math.sqrt(3.0 * b / (2.0 * (k * k - 1)))  # 使 Eb=1 的电平间隔
    lev = (2 * np.arange(1, k + 1) - 1) * d       # 升序幅度
    gray = np.array([i ^ (i >> 1) for i in range(k)], dtype=int)
    mid = (lev[:-1] + lev[1:]) / 2                # 相邻电平判决门限
    lo = np.concatenate(([-np.inf], mid))
    hi = np.concatenate((mid, [np.inf]))
    ham = np.zeros((k, k))                        # 格雷标签比特差数
    for i in range(k):
        for j in range(k):
            ham[i, j] = bin(int(gray[i]) ^ int(gray[j])).count("1")

    flat = np.atleast_1d(ebno).ravel()
    res = np.zeros(flat.size)
    for oi, eb in enumerate(flat):
        sig = math.sqrt(1.0 / (2.0 * eb))         # 每轴噪声标准差（N0=1/eb）
        p = 0.0
        for i in range(k):
            # P(判决为 j | 发送 i)：噪声落在判决域 j 内的精确概率
            pj = 0.5 * (erf((hi - lev[i]) / (sig * math.sqrt(2)))
                        - erf((lo - lev[i]) / (sig * math.sqrt(2))))
            p += float(np.dot(pj, ham[i]))
        res[oi] = p / (k * ba)
    return res.reshape(ebno.shape) if ebno.ndim else float(res[0])


def _theo_ber_awgn(scheme, ebno_lin):
    g = np.asarray(ebno_lin, dtype=float)
    if scheme == "bpsk":
        return _qfunc(np.sqrt(2 * g))
    if scheme == "qpsk":
        return _qfunc(np.sqrt(2 * g))                   # 每比特 Eb 下与 BPSK 同
    if scheme == "8psk":
        # Ps = 2·Q(sqrt(2γs)·sin(π/8))，γs = 3γb；Gray 映射下 Pb ≈ Ps/3
        return (2 / 3) * _qfunc(np.sqrt(6 * g) * np.sin(np.pi / 8))
    if scheme == "16qam":
        return _qam_awgn_ber(16, g)
    if scheme == "64qam":
        return _qam_awgn_ber(64, g)
    return None


def _theo_ber_rayleigh(scheme, ebno_lin):
    g = np.asarray(ebno_lin, dtype=float)
    if scheme in ("bpsk", "qpsk"):
        return 0.5 * (1 - np.sqrt(g / (1 + g)))
    return None


# ── 容量/频谱效率基准 ─────────────────────────────────────────────────────────
# 与 theo_ber 同构：给一条逐点可对照的理论列，使"仿真只画了条容量曲线"的课题
# 也能进 sim_check 表。刻意做成 SNR 扫描而非单点，才能逐点算偏差。
#
# 口径统一为频谱效率 η（bps/Hz），容量 C = B·η。mode 与解析式的对应：
#   siso          η = log2(1+SNR)                    单发单收
#   mrc           η = log2(1+SNR·Nr)                 接收分集（最大比合并）
#   bf            η = Nr·log2(1+SNR·Nt)              波束赋形
#   sm            η = min(Nt,Nr)·log2(1+SNR)         空间复用，理想正交信道（上界）
#   sm_ergodic    η = E[log2 det(I + (SNR/Nt)·HH^H)] i.i.d. 瑞利，蒙特卡洛
#
# sm 与 bf 是不同物理场景，数值差约 0.2 数量级，故比对前必须认定 mode
# （_detect_cap_mode 按课题/脚本措辞判定），不能混用。
_CAP_MODES = ("siso", "mrc", "bf", "sm", "sm_ergodic")


def _capacity_sm_ergodic(ntx, nrx, snr_lin, n_real=2000, seed=42):
    """i.i.d. 瑞利 MIMO 各态历经频谱效率，固定种子可复现。

    log2 det 用 slogdet（Hermitian 正定，符号恒为 1），走对数域避免上溢。
    """
    rng = np.random.default_rng(seed)
    pts = np.atleast_1d(np.asarray(snr_lin, dtype=float))
    out = np.zeros(pts.size)
    ln2 = math.log(2.0)
    n_real = max(200, min(int(n_real), 20000))
    for i, snr in enumerate(pts):
        acc = 0.0
        for _ in range(n_real):
            h = (rng.normal(0, 1 / np.sqrt(2), (nrx, ntx))
                 + 1j * rng.normal(0, 1 / np.sqrt(2), (nrx, ntx)))
            m = np.eye(nrx) + (snr / ntx) * (h @ h.conj().T)
            _sign, logdet = np.linalg.slogdet(m)
            acc += logdet / ln2
        out[i] = acc / n_real
    return out


def _capacity_eta(mode, ntx, nrx, snr_lin, n_real=2000):
    """按 mode 算频谱效率（bps/Hz）曲线。"""
    snr = np.asarray(snr_lin, dtype=float)
    if mode == "siso":
        return np.log2(1 + snr)
    if mode == "mrc":
        return np.log2(1 + snr * nrx)
    if mode == "bf":
        return nrx * np.log2(1 + snr * ntx)
    if mode == "sm":
        return min(ntx, nrx) * np.log2(1 + snr)
    if mode == "sm_ergodic":
        return _capacity_sm_ergodic(ntx, nrx, snr, n_real=n_real)
    raise ValueError(f"容量口径「{mode}」不支持，可选：{', '.join(_CAP_MODES)}")


_CAP_FORMULA = {
    "siso": "η = log2(1+SNR)",
    "mrc": "η = log2(1+SNR·Nr)  （接收分集，最大比合并）",
    "bf": "η = Nr·log2(1+SNR·Nt)  （波束赋形）",
    "sm": "η = min(Nt,Nr)·log2(1+SNR)  （空间复用，理想正交信道上界）",
    "sm_ergodic": "η = E[log2 det(I + (SNR/Nt)·HH^H)]  （i.i.d. 瑞利各态历经）",
}


@tool(
    "comm_lib",
    "通信链路级标准算法库：理论误码率曲线、香农容量与 MIMO 频谱效率、蒙特卡洛快速仿真，可作仿真结果的正确性基准",
    {"action": "操作，取 theo_ber|shannon|capacity|monte_carlo_ber",
     "scheme": "调制方式 bpsk|qpsk|8psk|16qam|64qam（仅 theo_ber/monte_carlo_ber 用）",
     "channel": "信道 awgn|rayleigh，默认 awgn（rayleigh 仅支持 bpsk/qpsk）",
     "ebn0_db": "Eb/N0 点，逗号分隔 dB 值，如 '0,2,4,6,8,10'；缺省取 0~10 步长 2",
     "bandwidth": "带宽 Hz（shannon/capacity 用，默认 1e6）",
     "snr_db": "信噪比 dB（shannon 用固定单点；capacity 用逗号分隔扫描点，缺省 0~20 步长 5）",
     "mode": "容量口径（capacity 用）：siso|mrc|bf|sm|sm_ergodic，默认 siso",
     "ntx": "发射天线数（capacity 的 mrc/bf/sm/sm_ergodic 用，默认 1）",
     "nrx": "接收天线数（capacity 的所有 mode 用，默认 1）",
     "n_real": "各态历经实现的随机样本数（capacity 的 sm_ergodic 用，默认 2000）",
     "nbits": "蒙特卡洛每点比特数，默认 200000"},
)
def comm_lib(action: str, scheme: str = "bpsk", channel: str = "awgn",
             ebn0_db: str = "", bandwidth: float = 1e6, snr_db="10",
             mode: str = "siso", ntx: int = 1, nrx: int = 1,
             n_real: int = 2000, nbits: int = 200000):
    action = str(action).strip().lower()
    scheme = str(scheme).strip().lower()
    channel = str(channel).strip().lower()

    if action == "shannon":
        # snr_db 缺省走 10 dB；显式传空串同样按缺省处理，便于 Agent 直接透传。
        snr_s = str(snr_db).strip()
        snr = 10 ** ((float(snr_s) if snr_s else 10.0) / 10)
        c = float(bandwidth) * np.log2(1 + snr)
        return {"信道容量_bps": round(c, 2), "公式": "C = B·log2(1+SNR)",
                "说明": f"带宽 {bandwidth} Hz、信噪比 {snr_s or 10.0} dB"
                        f"（线性 SNR={snr:.1f}）下"}

    if action == "capacity":
        # 与 theo_ber 对称：返回逐点的理论列，供 sim_check 逐点对表。
        # 拒绝 Nt=1 的 sm 这类退化组合，否则会把 siso 当成空间复用算。
        md = str(mode).strip().lower()
        if md not in _CAP_MODES:
            raise ValueError(f"容量口径「{md}」不支持，可选：{', '.join(_CAP_MODES)}")
        ntx, nrx = int(ntx), int(nrx)
        if ntx < 1 or nrx < 1:
            raise ValueError(f"天线数必须 ≥1，收到 Nt={ntx}, Nr={nrx}")
        if md in ("sm", "sm_ergodic", "bf") and ntx == 1 and nrx == 1:
            raise ValueError(f"口径「{md}」需要多天线，Nt=Nr=1 时请改用 mode='siso'")
        if md == "mrc" and nrx == 1:
            raise ValueError("口径「mrc」需要 Nr>1，单接收天线请改用 mode='siso'")
        pts = [float(v) for v in str(snr_db).split(",") if str(v).strip()]
        if not pts:
            pts = list(np.arange(0, 21, 5, dtype=float))
        snr_lin = 10 ** (np.array(pts) / 10)
        eta = np.asarray(_capacity_eta(md, ntx, nrx, snr_lin, n_real=n_real),
                         dtype=float)
        b = float(bandwidth)
        return {"口径": md, "天线": f"Nt={ntx}xNr={nrx}", "带宽_Hz": b,
                "信噪比_dB": [round(float(v), 1) for v in pts],
                "频谱效率_bps_per_hz": [float(f"{v:.4f}") for v in eta],
                "信道容量_bps": [float(f"{b * v:.4e}") for v in eta],
                "公式": _CAP_FORMULA[md],
                "说明": "频谱效率 η 与容量 C = B·η 逐点一一对应，"
                        "数值可与仿真容量/频谱效率曲线逐点对照"}

    if scheme not in _SCHEMES:
        raise ValueError(f"调制方式「{scheme}」不支持，可选：{', '.join(_SCHEMES)}")
    if channel not in ("awgn", "rayleigh"):
        raise ValueError("信道仅支持 awgn 或 rayleigh。")
    db = np.array([float(v) for v in str(ebn0_db).split(",") if v.strip()]) \
        if ebn0_db else np.arange(0, 11, 2, dtype=float)
    lin = 10 ** (db / 10)

    if action == "theo_ber":
        ber = (_theo_ber_awgn if channel == "awgn" else _theo_ber_rayleigh)(scheme, lin)
        if ber is None:
            raise ValueError(f"{channel} 信道的 {scheme} 无内置精确式，"
                             f"rayleigh 仅支持 bpsk/qpsk；awgn 支持全部")
        note = "（BPSK/QPSK 精确式）" if scheme in ("bpsk", "qpsk") \
            else "（1D PAM 判决域精确积分）" if "qam" in scheme \
            else "（Gray 映射并界近似）"
        return {"调制": scheme, "信道": channel,
                "EbN0_dB": [round(float(v), 1) for v in db],
                "理论误码率": [float(f"{v:.3e}") for v in ber],
                "说明": note + "数值可与仿真曲线逐点对照"}

    if action == "monte_carlo_ber":
        if scheme == "8psk":
            raise ValueError("蒙特卡洛暂不支持 8PSK，请改用 theo_ber 或选 qam/psk 二进制调制")
        nbits = max(20000, min(int(nbits), 4_000_000))
        rng = np.random.default_rng(42)
        out = []
        for d, eb in zip(db, lin):
            if scheme in ("bpsk", "qpsk"):
                bits = rng.integers(0, 2, size=nbits)
                s = 2 * bits - 1
                sig = np.sqrt(1 / (2 * eb))
                if channel == "awgn":
                    n = 1.0
                else:
                    n = rng.rayleigh(1 / np.sqrt(2), nbits)  # E[|h|²] = 1
                r = s * n + rng.normal(0, sig, nbits)
                ber = float(np.mean((r < 0) != (bits == 0)))
            else:
                M = 16 if scheme == "16qam" else 64
                b = int(np.log2(M))
                ba = b // 2
                tbl = np.array(_axis_levels(ba), dtype=float)
                # 归一化到 Es = b（即每比特能量 Eb=1），与 _qam_awgn_ber 同口径
                lv_scale = np.sqrt(np.mean(tbl ** 2) * 2 / b)
                tbl_n = tbl / lv_scale
                nb = nbits // b
                bits = rng.integers(0, 2, size=(nb, b))
                gi = bits[:, :ba] @ (1 << np.arange(ba - 1, -1, -1))
                gq = bits[:, ba:] @ (1 << np.arange(ba - 1, -1, -1))
                sym = (tbl[gi] + 1j * tbl[gq]) / lv_scale
                noise = (rng.normal(0, 1 / np.sqrt(2 * eb), nb)
                         + 1j * rng.normal(0, 1 / np.sqrt(2 * eb), nb))
                if channel == "rayleigh":
                    h = rng.rayleigh(1 / np.sqrt(2), nb)
                    sym = sym * h
                r = sym + noise
                if channel == "rayleigh":
                    r = r / h  # 理想已知信道的一拍均衡
                # 最近邻判决：逐轴找最近电平
                def _axis_dec(vals):
                    dmat = np.abs(vals[:, None] - tbl_n[None, :])
                    idx = np.argmin(dmat, axis=1)
                    return idx
                di, dq = _axis_dec(r.real), _axis_dec(r.imag)
                rec = np.zeros((nb, b), dtype=int)
                for k in range(ba):
                    rec[:, k] = (di >> (ba - 1 - k)) & 1
                    rec[:, ba + k] = (dq >> (ba - 1 - k)) & 1
                ber = float(np.mean(rec != bits))
            out.append({"EbN0_dB": round(float(d), 1), "误码率": float(f"{ber:.3e}")})
        theo = (_theo_ber_awgn if channel == "awgn" else _theo_ber_rayleigh)(scheme, lin)
        if theo is not None:
            for i, t in enumerate(out):
                t["理论值"] = float(f"{theo[i]:.3e}")
        return {"调制": scheme, "信道": channel, "每点比特数": nbits, "结果": out}

    raise ValueError(f"不支持的操作「{action}」，可选："
                     f"theo_ber / shannon / capacity / monte_carlo_ber")
