# -*- coding: utf-8 -*-
"""
证据优先校验 —— 把"通过 / 不通过"落在本地工具的真实数值上，而不是模型的文字评分。

两个入口：
  check_sim_vs_theory(answer, stdout)  仿真 stdout 数值 ↔ comm_lib 理论值逐点比对
  adjudicate_claims(claims)            verify_agent 的结构化校验条目，凡声明可由本地
                                       工具复算的一律重跑工具，并以其结果为准

为什么要有这个模块（2026-10-09 补）：
  改之前，sim_agent 的执行 stdout 只写进 logs（core/pipeline.py 旧 619 行就结束了），
  报告里那段"偏差分析"是模型自己写的散文；verify_agent 是否触发修正靠全文 grep
  "【不通过】"三个字，本质仍是 LLM 打分。于是"仿真验证理论"这条链上真正算对的
  只有 comm_lib 预跑那一次，后面全靠模型自觉 —— 曲线画得对不对，没人用数字核对过。

判定口径（写死在常量里，便于复核）：
  · 偏差用"数量级"（log10 比值）度量，因为误码率天然跨好几个量级；
  · 每点的容差由该点的蒙特卡洛统计涨落推出（观察到误码数 < 10 的点直接判"不判"，
    样本量根本不足以支撑结论，不该拿来当通过或不通过的理由）；
  · 仿真值显著优于理论值同样是失败信号 —— 正确实现不可能比理论界还好。
"""
import ast
import json
import math
import re

from core.logger import log

# ───────────────────────── 判定常量 ─────────────────────────

# 仿真比理论差超过这个数量级 → 可疑（多半是解调/判决/归一化写错了）
TOL_UP_DECADES = 1.0
# 仿真优于理论超过这个数量级 → 失败（物理上不该发生，通常是能量归一化把 SNR 抬高了）
TOL_DOWN_DECADES = 0.5
# 统计涨落地板：即便算不出 nbits，也至少给这么多余量
STAT_FLOOR_DECADES = 0.5
# 单点观察到少于这么多误码，判为"样本量不足，不下结论"
MIN_ERROR_EVENTS = 10

# 工具结果与模型自报数值的相对允差
TOL_REL_DEFAULT = 0.02   # 精确式/解析式：2%
TOL_REL_MC = 0.30        # 蒙特卡洛类：30%（随机涨落）

# A model-written claim is data, not permission to execute arbitrary tools.
# Only bounded, local numerical/structural checks belong in automatic review.
_AUTO_RECHECK_TOOLS = frozenset({
    'complex_noise_stats', 'channel_estimation_metrics', 'polar_bec', 'sympy_compute',
    'profile_csv', 'profile_numeric_csv',
    'csv_pair_correlation', 'time_series_quality', 'align_observations',
    'rainfall_pair_metrics', 'validate_group_split', 'validate_window_split',
    'comm_lib',
})

# 容量/频谱效率的容差（数量级）。容量是确定性公式，同口径下模型算得出、
# 仿真也复现得了，故比误码率紧得多；各态历经容量含有限样本涨落，放宽一档。
TOL_CAP_DECADES = 0.15
TOL_CAP_DECADES_MC = 0.25


# ═════════════════════════ 1. 仿真 stdout → 数值点 ═════════════════════════

_NUM = r"[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?"
_NUM_RE = re.compile(_NUM)
_CLAIM_BLOCK_RE = re.compile(r"〔校验条目〕(.*?)〔/校验条目〕", re.S)


def _norm_key(k) -> str:
    return re.sub(r"[\s_]", "", str(k)).lower()


def _classify_key(k) -> str:
    """把字典键归类成 x / ber / cap / theo / nbits / None（子串匹配，容忍各种写法）。

    类名说明：
      x     横轴，Eb/N0 或 SNR 均可 —— 误码率曲线与容量曲线都用它
      ber   误码类（ber/bler/误码率…）
      cap   容量类（容量/capacity/频谱效率/spectral/吞吐…）
      theo  理论值列（同一张表里仿真列之外的那一列）
    容量类是本模块 2026-10-10 补的：此前没有任何键能落到容量上，
    「仿真画了条频谱效率曲线」的课题因此永远解析不出数值点，比对环节静默失效。
    """
    n = _norm_key(k)
    if "nbits" in n or "n_bits" in n or "比特数" in n:
        return "nbits"
    if "理论" in n or "theo" in n:
        return "theo"
    if any(t in n for t in ("ber", "bler", "误码", "误块", "误符号")):
        return "ber"
    if any(t in n for t in ("容量", "capacity", "频谱效率", "spectral",
                            "bpsperhz", "bps/hz", "吞吐", "throughput")):
        return "cap"
    if any(t in n for t in ("ebn0", "eb/n0", "snr", "sinr", "信噪比")):
        return "x"
    return None


def _as_float(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _dict_point(d: dict) -> dict | None:
    """一个字典里同时认出 EbN0 与 BER → 构成一个数值点。"""
    e = b = bt = nb = None
    for k, v in d.items():
        kind = _classify_key(k)
        if kind == "x" and e is None:
            e = _as_float(v)
        elif kind == "ber" and b is None:
            b = _as_float(v)
        elif kind == "theo" and bt is None:
            bt = _as_float(v)
        elif kind == "nbits" and nb is None:
            nb = _as_float(v)
    if e is None or b is None:
        return None
    return {"ebn0_db": e, "ber": b, "ber_theo": bt, "nbits": nb}


def _iter_dicts(obj):
    if isinstance(obj, dict):
        yield obj
        for v in obj.values():
            yield from _iter_dicts(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _iter_dicts(v)


def _dict_columns(d: dict) -> list:
    """列式结果：{"ebn0_db": [...], "ber": [...], "nbits": 500000}（各列等长）。

    仿真脚本把整条曲线按列攒起来一次 print 是最常见的写法，行式解析器认不了，
    这里按列 zip 成数值点。
    """
    cols, scalars = {}, {}
    for k, v in d.items():
        kind = _classify_key(k)
        if not kind:
            continue
        if isinstance(v, list):
            if len(v) >= 2:
                cols.setdefault(kind, v)
        else:
            f = _as_float(v)
            if f is not None:
                scalars.setdefault(kind, f)
    e_col, b_col = cols.get("x"), cols.get("ber")
    if not e_col or not b_col:
        return []
    bt_col = cols.get("theo") or []
    n = min(len(e_col), len(b_col))
    pts = []
    for i in range(n):
        e, b = _as_float(e_col[i]), _as_float(b_col[i])
        if e is None or b is None:
            continue
        bt = _as_float(bt_col[i]) if i < len(bt_col) else None
        pts.append({"ebn0_db": e, "ber": b, "ber_theo": bt,
                    "nbits": scalars.get("nbits")})
    return pts


def _dict_cap_columns(d: dict) -> list:
    """列式容量结果：{"snr_db": [...], "频谱效率_bps_per_hz": [...], "容量_bps": [...]}。

    与 _dict_columns 同构，但认的是容量/频谱效率列。同一个字典里若同时给了
    容量比特率和频谱效率，优先取频谱效率（与带宽无关，跨脚本可比），
    同时把带宽记下来，供比对时把容量统一折成频谱效率。
    """
    cols, scalars = {}, {}
    for k, v in d.items():
        kind = _classify_key(k)
        if not kind:
            continue
        if isinstance(v, list):
            if len(v) >= 2:
                cols.setdefault(kind, v)
        else:
            f = _as_float(v)
            if f is not None:
                scalars.setdefault(kind, f)
    x_col, c_col = cols.get("x"), cols.get("cap")
    if not x_col or not c_col:
        return []
    n = min(len(x_col), len(c_col))
    pts = []
    for i in range(n):
        x, c = _as_float(x_col[i]), _as_float(c_col[i])
        if x is None or c is None or c <= 0:
            continue
        pts.append({"snr_db": x, "value": c})
    return pts


def _decode_at(text: str, i: int):
    """从 text[i] 起尝试解出一个字面量，失败返回 None。

    先按 JSON 解；失败再按 Python 字面量解 —— `print({"ebn0_db": [...]})` 打到
     stdout 的是 repr（单引号、元组、np.float64 都可能出现），不是 JSON。
    仿真脚本十有八九就是这么写的，只认 JSON 会漏掉绝大多数真实输出。
    """
    try:
        obj, _ = json.JSONDecoder().raw_decode(text[i:])
        return obj
    except (json.JSONDecodeError, ValueError):
        pass
    try:
        node = ast.parse(text[i:], mode="eval").body
    except (SyntaxError, ValueError, MemoryError, RecursionError):
        return None
    if not isinstance(node, (ast.Dict, ast.List, ast.Tuple)):
        return None
    try:
        return ast.literal_eval(node)
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
        return None


def _from_json(text: str) -> list:
    """仿真脚本常直接 print 结果列表，优先按 JSON/Python 字面量解（键名最明确）。"""
    pts = []
    for m in re.finditer(r"[\[{]", text or ""):
        obj = _decode_at(text, m.start())
        if obj is None:
            continue
        for d in _iter_dicts(obj):
            p = _dict_point(d)
            if p:
                pts.append(p)
            else:
                pts.extend(_dict_columns(d))
    return pts


_EBN0_LABEL_RE = re.compile(
    r"(?:eb\s*/?\s*n0|ebn0|snr|sinr|信噪比)[^\d\-+]{0,10}(" + _NUM + r")", re.I)
_BER_LABEL_RE = re.compile(
    r"(?:ber|bler|误码率|误块率|误符号率|pe|pb)[^\d\-+]{0,10}(" + _NUM + r")", re.I)
_SCI_ANY_RE = re.compile(r"(" + _NUM + r")")


def _from_labeled(lines: list) -> list:
    """带标签的行，如 'Eb/N0 = 4 dB, BER = 1.23e-02'。"""
    pts = []
    for ln in lines:
        me = _EBN0_LABEL_RE.search(ln)
        if not me:
            continue
        mb = _BER_LABEL_RE.search(ln)
        ber = None
        if mb:
            ber = _as_float(mb.group(1))
        else:
            # 标签顺序颠倒（'BER=… at EbN0=…'）时，取行内除 EbN0 外的第一个小数
            for cand in _SCI_ANY_RE.findall(ln):
                if cand != me.group(1) and _as_float(cand) is not None:
                    ber = _as_float(cand)
                    break
        e = _as_float(me.group(1))
        if e is not None and ber is not None and ber > 0:
            pts.append({"ebn0_db": e, "ber": ber, "ber_theo": None, "nbits": None})
    return pts


_HDR_EBN0 = re.compile(r"(?:eb\s*/?\s*n0|ebn0|snr|sinr|信噪比)", re.I)
_HDR_BER = re.compile(r"(?:ber|bler|误码率|误块率)", re.I)
_HDR_THEO = re.compile(r"(?:理论|theo|theory|analyt|analytical)", re.I)
_ROW_RE = re.compile(r"^\s*(" + _NUM + r")[\s,;|]+(" + _NUM + r")(?:[\s,;|]+(" + _NUM + r"))?")


def _from_table(lines: list) -> list:
    """无标签的数值表：表头点名了 EbN0 与 BER，按列读出 EbN0 与误码率。

    表头里若有「理论/theory」一列且排在仿真列之后，第三列即理论值 ——
    认不出调制方式时这是唯一的比对基准。
    """
    pts = []
    for i, ln in enumerate(lines):
        if not (_HDR_EBN0.search(ln) and _HDR_BER.search(ln)):
            continue
        take_theory = bool(_HDR_THEO.search(ln))
        for row in lines[i + 1: i + 41]:
            if not row.strip():
                break
            m = _ROW_RE.match(row)
            if not m:
                break
            e = _as_float(m.group(1))
            b = _as_float(m.group(2))
            if e is None or b is None or b <= 0:
                continue
            bt = _as_float(m.group(3)) if take_theory else None
            # 表头若给的是 dB 列在前，直接用；反序表（BER 在前的）本启发式不认
            pts.append({"ebn0_db": e, "ber": b, "ber_theo": bt,
                        "nbits": _find_nbits("\n".join(lines))})
        if pts:
            break
    return pts


def _find_nbits(text: str) -> float | None:
    m = re.search(r"(?:nbits|n_bits|每点比特数|每点仿真比特数|仿真比特数|N\s*=\s*)"
                  r"[^\d]{0,8}(\d[\d_]*)", text or "", re.I)
    if not m:
        return None
    return _as_float(m.group(1).replace("_", ""))


def parse_ber_points(stdout: str) -> list:
    """从仿真 stdout 里抠出 (EbN0, BER) 数值点。三种格式依次尝试，去重后按 EbN0 排序。"""
    text = stdout or ""
    lines = text.splitlines()
    nbits = _find_nbits(text)

    for extractor, src in ((_from_json, text), (_from_labeled, lines), (_from_table, lines)):
        pts = extractor(src)
        if not pts:
            continue
        seen, uniq = set(), []
        for p in pts:
            key = round(p["ebn0_db"], 6)
            if key in seen:
                continue
            seen.add(key)
            if p.get("nbits") is None:
                p["nbits"] = nbits
            uniq.append(p)
        uniq.sort(key=lambda p: p["ebn0_db"])
        return uniq
    return []


# ── 容量/频谱效率数值点 ─────────────────────────────────────────────────────
# 与误码率那条链完全平行的一套解析器。之所以不复用：误码率的行/表解析器都
# 以「EbN0 + BER」为锚，容量脚本既没有误码率列，横轴也常写成 SNR 且量纲可能是
# bps 或 bps/Hz，强行复用会把容量值当成误码率去比对，静默给出错误结论。

_CAP_LABEL_RE = re.compile(
    r"(?:频谱效率|spectral\s*efficienc\w*|容量|capacity|吞吐|throughput)"
    r"[^\d\-+]{0,14}(" + _NUM + r")", re.I)
_BPS_HZ_HINT_RE = re.compile(r"bps\s*/?\s*hz|bpsperhz|比特每秒每赫兹|每赫兹", re.I)
_BPS_HINT_RE = re.compile(r"bps|bit/s|比特/秒|比特每秒", re.I)
# 出现即说明课题面向多天线：此时容量口径不能默认退到单天线 siso。
_MIMO_KW_RE = re.compile(r"mimo|多天线|天线阵列|大规模天线|massive|多流|"
                         r"空间复用|空分复用|波束赋形|波束成型|"
                         r"最大比合并|接收分集|各态历经", re.I)


def _cap_unit_of(*texts) -> str:
    """从键名/标签里判量纲：显式 bps/Hz 优先，其次 bps。默认 bps_per_hz。"""
    unit = "bps_per_hz"
    for t in texts:
        n = _norm_key(t)
        if _BPS_HZ_HINT_RE.search(n):
            return "bps_per_hz"
        if _BPS_HINT_RE.search(n):
            unit = "bps"
    return unit


def _from_cap_labeled(lines: list) -> tuple:
    """带标签的行，如 'SNR = 10 dB, 频谱效率 = 3.4594 bps/Hz'。"""
    pts, unit = [], "bps_per_hz"
    for ln in lines:
        mx = _EBN0_LABEL_RE.search(ln)
        if not mx:
            continue
        mc = _CAP_LABEL_RE.search(ln)
        if not mc:
            continue
        x, c = _as_float(mx.group(1)), _as_float(mc.group(1))
        if x is None or c is None or c <= 0:
            continue
        pts.append({"snr_db": x, "value": c})
        if len(pts) == 1:
            unit = _cap_unit_of(ln)
    return pts, unit


_HDR_CAP = re.compile(r"(?:频谱效率|spectral|容量|capacity|吞吐|throughput)", re.I)


def _from_cap_table(lines: list) -> tuple:
    """数值表：表头点名了 SNR 与容量/频谱效率，按列读出。"""
    pts, unit = [], "bps_per_hz"
    for i, ln in enumerate(lines):
        if not (_HDR_EBN0.search(ln) and _HDR_CAP.search(ln)):
            continue
        unit = _cap_unit_of(ln)
        for row in lines[i + 1: i + 41]:
            if not row.strip():
                break
            m = _ROW_RE.match(row)
            if not m:
                break
            x, c = _as_float(m.group(1)), _as_float(m.group(2))
            if x is None or c is None or c <= 0:
                continue
            pts.append({"snr_db": x, "value": c})
        if pts:
            break
    return pts, unit


def _find_bandwidth(text: str) -> float | None:
    m = re.search(r"(\d+(?:\.\d+)?)\s*(ghz|mhz|khz|hz)\b", text or "", re.I)
    if not m:
        return None
    mult = {"hz": 1.0, "khz": 1e3, "mhz": 1e6, "ghz": 1e9}[m.group(2).lower()]
    return float(m.group(1)) * mult


def _from_json_cap(text: str) -> tuple:
    """按 JSON/Python 字面量解容量结果，同时从键名判出量纲。"""
    pts, unit = [], "bps_per_hz"
    for m in re.finditer(r"[\[{]", text or ""):
        obj = _decode_at(text, m.start())
        if obj is None:
            continue
        for d in _iter_dicts(obj):
            if not isinstance(d, dict):
                continue
            got = _dict_cap_columns(d)
            if got:
                pts.extend(got)
                unit = _cap_unit_of(*d.keys())
    return pts, unit


def parse_capacity_points(stdout: str) -> tuple:
    """从仿真 stdout 抠出 (SNR, 频谱效率) 数值点。

    返回 (points, unit)，unit ∈ {"bps_per_hz", "bps"}：
      · 标签或键名里出现 bps/Hz、每赫兹 → bps_per_hz；
      · 出现 bps（无 /Hz）→ bps，此时用 bandwidth 折算。
    拿不准一律按 bps_per_hz —— 容量与频谱效率只差一个常数因子 B，比对时
    若两边都按同一口径算，偏差异常会被放大成假失败，故宁可保守判定。
    """
    text = stdout or ""
    lines = text.splitlines()

    pts, unit = [], "bps_per_hz"
    for extractor, src in ((_from_json_cap, text), (_from_cap_labeled, lines),
                           (_from_cap_table, lines)):
        got = extractor(src)
        if not got or not got[0]:
            continue
        pts, unit = got
        break
    if not pts:
        return [], unit

    seen, uniq = set(), []
    for p in pts:
        key = round(p["snr_db"], 6)
        if key in seen:
            continue
        seen.add(key)
        uniq.append(p)
    uniq.sort(key=lambda p: p["snr_db"])
    return uniq, unit


# ═════════════════════════ 2. 与理论值逐点比对 ═════════════════════════

def _stat_tolerance(ber: float, nbits: float | None) -> float | None:
    """由该点的蒙特卡洛统计涨落推出容差（数量级）。样本不足以判断时返回 None。"""
    if not nbits or ber <= 0:
        return STAT_FLOOR_DECADES
    events = ber * nbits
    if events < MIN_ERROR_EVENTS:
        return None                       # 观察到个位数误码，涨落远超结论本身
    rel = 1.0 / math.sqrt(events)         # 相对标准差
    return min(1.5, max(STAT_FLOOR_DECADES, 3.0 * rel / math.log(10)))


def compare_with_theory(points: list, theory, scheme: str,
                        channel: str) -> dict:
    """逐点算 log10(仿真/理论) 的偏差并逐点判通过。

    theory 可以是与 points 同序的列表，也可以是 {ebn0_db: ber} 的字典。
    字典必须显式按 Eb/N0 取值 —— 直接 zip 一个 dict 会迭代出它的键，
    把 Eb/N0 当成误码率去比，结果全错且不报错。
    """
    if isinstance(theory, dict):
        theory = [theory.get(p["ebn0_db"]) for p in points]
    rows, worst, n_fail, n_skip = [], 0.0, 0, 0
    for p, th in zip(points, theory):
        sim = p["ber"]
        if th is None or th <= 0:
            rows.append({**p, "ber_theo": th, "dev_decades": None,
                         "tolerance": None, "ok": None})
            n_skip += 1
            continue
        dev = math.log10(sim / th)
        tol = _stat_tolerance(sim, p.get("nbits"))
        if tol is None:
            ok = None
            n_skip += 1
        else:
            ok = (-TOL_DOWN_DECADES - tol) <= dev <= (TOL_UP_DECADES + tol)
            if not ok:
                n_fail += 1
            worst = max(worst, abs(dev))
        rows.append({**p, "ber_theo": th, "dev_decades": round(dev, 3),
                     "tolerance": tol, "ok": ok})

    judged = [r for r in rows if r["ok"] is not None]
    return {
        "scheme": scheme, "channel": channel,
        "points": rows,
        "worst_decades": round(worst, 3),
        "n_points": len(rows), "n_fail": n_fail, "n_skip": n_skip,
        "ok": bool(judged) and n_fail == 0,
        "judged": len(judged),
    }


def check_sim_vs_theory(answer: str, stdout: str) -> dict | None:
    """仿真 stdout ↔ comm_lib 理论值逐点比对。认不出调制方式或无有效数值点则返回 None。"""
    from core.tool_driver import _detect_channel, _detect_scheme
    from tools import execute as tool_execute

    points = parse_ber_points(stdout)
    if not points:
        return None

    scheme = _detect_scheme(answer) or _detect_scheme(stdout)
    if not scheme:
        # 认不出调制方式，退而求其次：若仿真脚本自己打了理论列，就拿它当基准
        if all(p.get("ber_theo") for p in points):
            res = compare_with_theory(
                points, [p["ber_theo"] for p in points], "unknown", "unknown")
            res["基准"] = "仿真脚本自报理论列"
            return res
        return None

    channel = _detect_channel(answer) or _detect_channel(stdout)
    if channel == "rayleigh" and scheme not in ("bpsk", "qpsk"):
        scheme = "qpsk"          # rayleigh 只内置 bpsk/qpsk 精确式，与预跑同一口径

    ebn0 = ",".join(str(p["ebn0_db"]) for p in points)
    out = tool_execute("comm_lib", {
        "action": "theo_ber", "scheme": scheme, "channel": channel,
        "ebn0_db": ebn0})
    if not out.get("ok"):
        log.warning("evidence.theory.unavailable", scheme=scheme,
                    channel=channel, result=str(out.get("result"))[:200])
        return None

    theory = (out.get("result") or {}).get("理论误码率") or []
    res = compare_with_theory(points, theory, scheme, channel)
    res["基准"] = f"comm_lib.theo_ber({scheme}/{channel})"
    return res


# ── 容量/频谱效率逐点比对 ───────────────────────────────────────────────────
# 与 compare_with_theory 同构，差异有三，都是容量特有的：
#   1) 被比量恒为频谱效率 η（bps/Hz）。仿真脚本若打的是比特率，先用带宽折回去，
#      折不了就不判 —— 混着比特率和频谱效率比会凭空造出 10^7 量级的假偏差。
#   2) 无统计涨落，故容差不用蒙特卡洛式推，直接给固定数量级（各态历经放宽一档）。
#   3) 同时记下等价容量比特率，报告里两个口径都好看。

def compare_with_capacity(points: list, theory_eta, mode: str,
                          ntx: int, nrx: int, bandwidth: float | None,
                          unit: str = "bps_per_hz") -> dict:
    """逐点算 log10(仿真η/理论η) 偏差并逐点判通过。"""
    if isinstance(theory_eta, dict):
        theory_eta = [theory_eta.get(p["snr_db"]) for p in points]
    tol = TOL_CAP_DECADES_MC if mode == "sm_ergodic" else TOL_CAP_DECADES

    rows, worst, n_fail, n_skip = [], 0.0, 0, 0
    for p, th in zip(points, theory_eta):
        val = p["value"]
        sim_eta = val / bandwidth if (unit == "bps" and bandwidth) else val
        if unit == "bps" and not bandwidth:
            rows.append({**p, "eta_sim": None, "eta_theo": th,
                         "dev_decades": None, "tolerance": None,
                         "ok": None, "note": "仿真给的是比特率但没写明带宽，无法折成频谱效率"})
            n_skip += 1
            continue
        if th is None or th <= 0:
            rows.append({**p, "eta_sim": round(sim_eta, 6), "eta_theo": th,
                         "dev_decades": None, "tolerance": None, "ok": None})
            n_skip += 1
            continue
        dev = math.log10(sim_eta / th)
        ok = abs(dev) <= tol
        if not ok:
            n_fail += 1
        worst = max(worst, abs(dev))
        rows.append({**p, "eta_sim": round(sim_eta, 6), "eta_theo": round(th, 6),
                     "dev_decades": round(dev, 3), "tolerance": tol, "ok": ok})

    judged = [r for r in rows if r["ok"] is not None]
    return {
        "kind": "capacity", "mode": mode, "天线": f"Nt={ntx}xNr={nrx}",
        "bandwidth_hz": bandwidth, "unit": unit,
        "points": rows,
        "worst_decades": round(worst, 3),
        "n_points": len(rows), "n_fail": n_fail, "n_skip": n_skip,
        "ok": bool(judged) and n_fail == 0,
        "judged": len(judged),
    }


def check_sim_vs_capacity(answer: str, stdout: str,
                          bandwidth: float = 0.0, mode: str = "",
                          ntx: int = 0, nrx: int = 0) -> dict | None:
    """仿真 stdout ↔ comm_lib.capacity 理论曲线逐点比对。

    参数缺省时自行从文本里认（带宽/口径/天线数）；口径认不出则返回 None ——
    不同口径的容量差约 0.2 数量级，猜错口径等于用错基准，比不判更糟。
    """
    from core.tool_driver import _detect_antennas, _detect_bandwidth, _detect_cap_mode
    from tools import execute as tool_execute

    points, unit = parse_capacity_points(stdout)
    if not points:
        return None

    text = (answer or "") + "\n" + (stdout or "")
    bw = float(bandwidth) or _detect_bandwidth(text) or 0.0
    md = mode or _detect_cap_mode(text)
    if not md:
        # 认不出口径时的唯一安全退路：整批单天线。Nt=Nr=1 下 bf/sm/mrc 都会退化
        # 到同一式子，故此时口径歧义不影响数值。但只要文本里还有半点"多天线"的
        # 字眼（MIMO/多天线/阵列/多流），退路即不成立 —— 那时 siso 与 sm/bf 差
        # 0.2 个数量级以上，猜 siso 就是用错基准，宁可返 None 不判。
        if _MIMO_KW_RE.search(text):
            log.info("evidence.capacity.mode_ambiguous", chars=len(text))
            return None
        n = _detect_antennas(text)
        if n and (n[0] > 1 or n[1] > 1):
            return None
        md = "siso"
    if not ntx or not nrx:
        d_ntx, d_nrx = _detect_antennas(text)
        ntx = int(ntx) or d_ntx
        nrx = int(nrx) or d_nrx
    if unit == "bps" and not bw:
        # 仿真的数值是比特率，却没写明带宽，折不成频谱效率，也就无从与理论列对表。
        # 这里绝不能拿 1 Hz 之类的占位带宽硬折 —— 那会把 ±10^7 的假偏差当真结论报出去。
        log.info("evidence.capacity.no_bandwidth", unit=unit, points=len(points))
        return None

    snr_pts = ",".join(str(p["snr_db"]) for p in points)
    out = tool_execute("comm_lib", {
        "action": "capacity", "mode": md, "ntx": ntx, "nrx": nrx,
        # 理论列本身与 B 无关（B 只缩放等价的容量比特率），故未写明带宽时
        # 传 1 Hz 占位不影响比对；上面已挡住"真要用到 B"的那条路径。
        "bandwidth": bw or 1.0, "snr_db": snr_pts})
    if not out.get("ok"):
        log.warning("evidence.capacity.unavailable", mode=md, ntx=ntx, nrx=nrx,
                    result=str(out.get("result"))[:200])
        return None

    res_payload = out.get("result") or {}
    theory = res_payload.get("频谱效率_bps_per_hz") or []
    res = compare_with_capacity(points, theory, md, ntx, nrx, bw, unit)
    res["基准"] = f"comm_lib.capacity({md}, Nt={ntx}xNr={nrx})"
    res["公式"] = res_payload.get("公式", "")
    return res


# ── RTL 仿真结果判定 ───────────────────────────────────────────────────────
# 与上面两个"逐点比对"不同：Verilog 没有可复算的理论列，能拿到的硬证据只有
# 编译器的裁决、仿真器的 stdout/stderr、以及 testbench 自己打的判定行。
# 所以这里判的是"仿真器说了什么"，而不是"模型说了什么"。
#
# 判定口径（宁可判"未判"，不替模型下定论）：
#   · 编译失败 / 仿真超时  → 判失败，证据确凿；
#   · 输出出现不定态 x/z   → 判失败（寄存器没真正复位，功能未成立）；
#   · testbench 打了 FAIL/$error/MISMATCH → 判失败；
#   · testbench 打了 PASS/OK              → 判通过；
#   · 有 testbench 但没打任何判定行       → 未判：跑了，但没人断言，不能算功能验证通过；
#   · 没有 testbench                      → 未判：只编译过，一个字都没验。
# 最后两条是刻意保守的：把"能编译"当成"功能正确"正是 hw_agent 之前的毛病。
_HW_FAIL_RE = re.compile(
    r"RESULT:\s*FAIL|^[ \t]*(FAIL|ERROR)\b|\$error\b|"
    r"Assertion\s+failed|MISMATCH|TEST\s+FAIL", re.I | re.M)
_HW_PASS_RE = re.compile(
    r"RESULT:\s*(PASS|OK)|ALL\s+TESTS?\s+PASS|TEST\s+PASS|"
    r"SIMULATION\s+PASS", re.I)
# 与 hw_tools._XDZ_RE 同口径的不定态特征
_HW_XDZ_RE = re.compile(r"[=:(,\s][xXzZ]{1,8}\b")
_HW_BENCHMARK_RE = re.compile(r"^Mismatches:\s*(\d+)\s+in\s+(\d+)\s+samples\s*$", re.I | re.M)


def check_hw_sim(answer: str, sim_out: dict) -> dict | None:
    """把 run_verilog 的返回判定成通过/不通过。

    sim_out 为 run_verilog 的完整返回（{"ok":..., "result": {...}}）。
    没有仿真结果可判时返回 None。
    """
    if not sim_out:
        return None
    res = sim_out.get("result")
    if not isinstance(res, dict):
        # 设计代码为空一类的前置失败：只有一句字符串说明
        return {
            "kind": "rtl", "工具可用": True, "compile_ok": False,
            "sim_ok": False, "has_testbench": False,
            "markers": [], "errors": [str(res or "无仿真结果")][:1],
            "n_fail": 1, "judged": 1, "ok": False,
            "基准": "Icarus Verilog (iverilog + vvp)",
            "summary": f"仿真未执行：{str(res or '')[:120]}",
        }

    out_text = str(res.get("仿真输出") or "")
    tool_ok = "编译通过" in res or "仿真输出" in res
    compile_ok = bool(res.get("编译通过"))

    if not tool_ok:
        # 本机没装仿真器 —— 环境问题，不是模型的错，不判、也不触发回退
        return {
            "kind": "rtl", "工具可用": False, "compile_ok": False,
            "sim_ok": None, "has_testbench": False,
            "markers": [], "errors": [],
            "n_fail": 0, "judged": 0, "ok": False,
            "基准": "Icarus Verilog (iverilog + vvp)",
            "summary": f"本机仿真器不可用，未做 RTL 验证：{str(res.get('错误', ''))[:120]}",
        }

    has_tb = str(res.get("激励文件", "")).startswith("有")
    benchmark = _HW_BENCHMARK_RE.search(out_text)
    def benchmark_summary(line):
        return bool(re.match(r"^\s*(?:Mismatches:\s*\d+\s+in\s+\d+\s+samples|"
                             r"Hint:\s*(?:Output .*? has (?:no|\d+) mismatches\.|"
                             r"Total mismatched samples is \d+ out of \d+ samples))", line, re.I))
    fail_hits = [ln.strip() for ln in out_text.splitlines()
                 if _HW_FAIL_RE.search(ln) and not (benchmark and benchmark_summary(ln))]
    if benchmark and int(benchmark.group(1)):
        fail_hits.append(benchmark.group(0))
    pass_hit = bool(_HW_PASS_RE.search(out_text))
    if benchmark and int(benchmark.group(1)) == 0 and int(benchmark.group(2)) > 0:
        pass_hit = True
    xdz = bool(_HW_XDZ_RE.search(out_text))

    errors, judged, sim_ok = [], 0, None
    timed_out = "超时" in str(res.get("错误") or "")

    if not compile_ok:
        judged = 1
        sim_ok = False
        errors.append("编译失败：" + str(res.get("编译错误") or "")[:400])
    elif timed_out:
        judged = 1
        sim_ok = False
        errors.append(str(res.get("错误")))
    elif res.get("仿真返回码", 0) != 0 or sim_out.get("ok") is False:
        judged = 1
        sim_ok = False
        errors.append("仿真进程异常退出：" + str(res.get("警告或错误") or res.get("仿真返回码") or "未知错误")[:400])
    elif fail_hits:
        judged = 1
        sim_ok = False
        errors.extend(fail_hits[:5])
    elif xdz:
        judged = 1
        sim_ok = False
        errors.append("仿真输出出现不定态 x/z，寄存器未真正复位或未初始化")
    elif pass_hit and has_tb:
        judged = 1
        sim_ok = True

    if judged == 0:
        summary = ("编译通过（%.0f 字符仿真输出），但"
                   % len(out_text)) + (
            "testbench 未输出任何判定行（既无 PASS/OK 也无 FAIL），无法据此认定功能正确"
            if has_tb else "未提供 testbench，仅编译+默认运行，功能未被验证")
    elif not compile_ok:
        summary = "编译失败：" + "；".join(errors[:2])
    elif sim_ok:
        summary = "编译通过，仿真运行完成，testbench 判定通过"
    else:
        summary = "编译通过但仿真判定不通过：" + "；".join(errors[:2])

    markers = (["PASS"] if pass_hit else []) + (["FAIL"] if fail_hits else []) \
        + (["x/z"] if xdz else [])
    return {
        "kind": "rtl", "工具可用": True,
        "compile_ok": compile_ok, "sim_ok": sim_ok, "has_testbench": has_tb,
        "timed_out": timed_out,
        "markers": markers, "errors": errors,
        "n_fail": 0 if sim_ok else judged, "judged": judged,
        "ok": bool(judged) and sim_ok is True,
        "基准": "Icarus Verilog (iverilog + vvp)",
        "summary": summary,
        "输出摘要": out_text[-1200:],
        "编译错误": str(res.get("编译错误") or "")[:800],
    }


# ═════════════════════════ 3. 结构化校验条目判定 ═════════════════════════

def extract_claims(text: str) -> list:
    """从 verify_agent 回答里取结构化校验条目。

    期望格式（提示词要求，标记内是 JSON 数组，与其他输出并存）：
        〔校验条目〕[{"claim": "...", "expert": "math", "tool": "comm_lib",
                      "args": {...}, "claimed": 199360000.0, "passed": true}]〔/校验条目〕
    取不到就返回空表 —— 校验退化为原行为，不阻断流水线。
    """
    m = _CLAIM_BLOCK_RE.search(text or "")
    raw = m.group(1) if m else ""
    if not raw:
        fence = re.search(r"```(?:json)?\s*(\[.*?\])\s*```", text or "", re.S)
        raw = fence.group(1) if fence else ""
    if not raw:
        arr = re.search(r"\[\s*\{.*?\}\s*\]", text or "", re.S)
        raw = arr.group(0) if arr else ""
    if not raw:
        return []
    try:
        data = json.loads(raw.strip())
    except (json.JSONDecodeError, ValueError):
        return []
    if isinstance(data, dict):
        data = data.get("claims") or data.get("条目") or []
    if not isinstance(data, list):
        return []

    claims = []
    for c in data:
        if not isinstance(c, dict):
            continue
        claim = str(c.get("claim") or c.get("结论") or c.get("条目") or "").strip()
        if not claim:
            continue
        args = c.get("args") or c.get("arguments") or {}
        claims.append({
            "claim": claim,
            "expert": str(c.get("expert") or c.get("专家") or "").replace("_agent", "").strip(),
            "tool": str(c.get("tool") or c.get("evidence_tool") or "").strip(),
            "args": args if isinstance(args, dict) else {},
            "output_field": str(c.get("output_field") or "").strip(),
            "claimed": _claimed_number_or_vector(c.get("claimed") if c.get("claimed") is not None
                                                  else c.get("数值")),
            "passed": c.get("passed") if isinstance(c.get("passed"), bool)
                      else c.get("通过") if isinstance(c.get("通过"), bool) else None,
            "reason": str(c.get("reason") or c.get("理由") or "").strip(),
        })
    return claims


def _claimed_number_or_vector(value):
    """Accept bounded flat numeric vectors without interpreting expressions."""
    if isinstance(value, list):
        if not 1 <= len(value) <= 64:
            return None
        if any(isinstance(v, bool) or not isinstance(v, (int, float))
               or not math.isfinite(float(v)) for v in value):
            return None
        return [float(v) for v in value]
    return _as_float(value)


def _result_numbers(res: dict) -> list:
    """工具结果里可用来对数的数值（含列表），返回 [(数值, 标签), ...]。"""
    payload = res.get("result", res)
    if not isinstance(payload, dict):
        return []

    def walk(node, label):
        if isinstance(node, (int, float)) and not isinstance(node, bool):
            yield (float(node), label)
        elif isinstance(node, list):
            for v in node:
                yield from walk(v, label)
        elif isinstance(node, dict):
            for k, v in node.items():
                kind = _classify_key(k)
                sub = label or (k if kind == "ber" else "")
                yield from walk(v, sub)

    return list(walk(payload, ""))


def _numeric_output_field(payload, path):
    """Read a bounded dictionary/list path; never evaluate an expression."""
    if not isinstance(path, str) or not path or len(path) > 120:
        return None
    node = payload
    parts = path.split('.')
    if len(parts) > 5:
        return None
    for part in parts:
        match = re.fullmatch(r'([^\[\].]{1,80})(?:\[(\d{1,4})\])?', part)
        if not match or not isinstance(node, dict) or match.group(1) not in node:
            return None
        node = node[match.group(1)]
        if match.group(2) is not None:
            index = int(match.group(2))
            if not isinstance(node, list) or index >= len(node):
                return None
            node = node[index]
    return node


def _safe_auto_sympy(arguments):
    """Allow only small numerical arithmetic for implicit symbolic rechecks.

    General integration, solving, symbols, functions and huge powers remain
    available as explicit tools, but must not be replayed from model-authored
    claim text without a bounded execution environment.
    """
    if (not isinstance(arguments, dict) or str(arguments.get('op', '')).lower() != 'evalf'
            or arguments.get('var', 'x') != 'x' or arguments.get('extra', '') != ''):
        return False
    expression = arguments.get('expression')
    if not isinstance(expression, str) or not 1 <= len(expression) <= 120:
        return False
    try:
        tree = ast.parse(expression, mode='eval')
    except (SyntaxError, ValueError, RecursionError):
        return False
    nodes = list(ast.walk(tree))
    if len(nodes) > 40 or sum(isinstance(node, ast.Pow) for node in nodes) > 1:
        return False
    allowed = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Add, ast.Sub,
               ast.Mult, ast.Div, ast.Pow, ast.UAdd, ast.USub, ast.Constant, ast.Load)
    for node in nodes:
        if not isinstance(node, allowed):
            return False
        if isinstance(node, ast.Constant) and (type(node.value) not in (int, float)
                or not math.isfinite(node.value) or abs(node.value) > 1e6):
            return False
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow):
            if not isinstance(node.right, ast.Constant) or type(node.right.value) is not int or not 0 <= node.right.value <= 8:
                return False
    return True


def _safe_auto_comm(arguments):
    """Limit implicit communication checks to small deterministic calculations."""
    if not isinstance(arguments, dict):
        return False
    action = str(arguments.get('action', '')).strip().lower()
    if action not in {'shannon', 'theo_ber', 'capacity'}:
        return False
    if action == 'capacity' and str(arguments.get('mode', 'siso')).lower() not in {'siso', 'mrc', 'bf', 'sm'}:
        return False
    try:
        if any(not 1 <= int(arguments.get(k, 1)) <= 64 for k in ('ntx', 'nrx')):
            return False
        bandwidth = float(arguments.get('bandwidth', 1e6))
        if not math.isfinite(bandwidth) or not 0 < bandwidth <= 1e12:
            return False
        for key in ('ebn0_db', 'snr_db'):
            raw = str(arguments.get(key, '')).strip()
            points = [float(x) for x in raw.split(',') if x.strip()]
            if len(points) > 32 or any(not math.isfinite(x) or abs(x) > 100 for x in points):
                return False
    except (TypeError, ValueError, OverflowError):
        return False
    return True


def adjudicate_claims(claims: list, agent_name: str = "verify_agent") -> list:
    """凡声明了工具与参数的条目，本地重跑工具并以其结果为准。

    这一步不是"再问一遍模型"，而是把模型自报的数值拿去和工具真实输出对表：
    对不上就直接判失败，模型说什么都不算。
    """
    from tools import execute as tool_execute

    for c in claims:
        c["模型原判"] = c.get("passed")
        c["本地复核"] = None
        tool = c.get("tool")
        # 先认「声明了工具算不了」——这类条目 args 是空的，若先判 args 会被误
        # 归为「未声明工具」，两者在报告台账里是不同的依据。
        if not tool or tool in ("none", "无", "-"):
            c["依据"] = "模型判断（语义类结论，本地工具算不了）"
            continue
        if tool not in _AUTO_RECHECK_TOOLS:
            c["本地复核"] = {"工具": tool, "执行": "未执行",
                             "说明": "该工具不属于允许自动复算的本地数值工具；需单独执行并核查证据。"}
            c["依据"] = "未验证（不自动重放该工具）"
            if c.get("passed") is True:
                c["passed"] = None
            continue
        if tool == 'sympy_compute' and not _safe_auto_sympy(c.get('args')):
            c['本地复核'] = {'工具': tool, '执行': '未执行',
                         '说明': '自动复算仅接受小规模纯数值表达式；复杂符号运算需单独执行和核查。'}
            c['依据'] = '未验证（自动符号复算超出限制）'
            if c.get('passed') is True:
                c['passed'] = None
            continue
        if tool == 'comm_lib' and not _safe_auto_comm(c.get('args')):
            c['本地复核'] = {'工具': tool, '执行': '未执行',
                         '说明': '自动复算仅支持受限的确定性通信公式；复杂仿真需单独执行和核查。'}
            c['依据'] = '未验证（自动通信复算超出限制）'
            if c.get('passed') is True:
                c['passed'] = None
            continue
        if not c.get("args"):
            c["依据"] = "模型判断（未声明复算参数）"
            if c.get("passed") is True:
                c["passed"] = None
            continue
        res = tool_execute(tool, c["args"], agent_name=agent_name)
        if not res.get("ok"):
            c["本地复核"] = {"工具": tool, "执行": "失败",
                             "说明": str(res.get("result"))[:200]}
            c["依据"] = "模型判断（本地复核执行失败）"
            if c.get("passed") is True:
                c["passed"] = None
            log.info("evidence.claim.tool_failed", tool=tool,
                     claim=c["claim"][:40])
            continue

        nums = _result_numbers(res)
        is_mc = "monte_carlo" in json.dumps(c["args"], ensure_ascii=False) \
            or any("monte" in str(k).lower() or "蒙卡" in str(k)
                   for k in (res.get("result") or {}))
        tol = TOL_REL_MC if is_mc else TOL_REL_DEFAULT

        verdict, detail = None, ""
        unique_values = {n for n, _ in nums}
        field = c.get("output_field")
        payload = res.get("result")
        selected = _numeric_output_field(payload, field) if field else None
        # SymPy exposes evaluated numeric results as strings. Accept only an
        # entire decimal/scientific literal, never evaluate arbitrary text.
        if isinstance(selected, str) and re.fullmatch(r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?', selected.strip()):
            selected = _as_float(selected.strip())
        claimed = c.get('claimed')
        if isinstance(claimed, list):
            actual = _claimed_number_or_vector(selected) if isinstance(selected, list) else None
            expected = _claimed_number_or_vector(claimed)
            if not field or expected is None or not isinstance(actual, list) or len(actual) != len(expected):
                detail = '数值序列缺少对应字段或长度不一致，无法逐项核对'
            else:
                deviations = [abs(a - b) / (abs(b) or 1.0) for a, b in zip(actual, expected)]
                verdict = all(d <= tol for d in deviations)
                detail = (f'指定字段 {field}：{len(expected)} 项逐一比较，'
                          f'最大相对偏差 {max(deviations) * 100:.2f}%（允差 {tol * 100:.0f}%）')
        elif field and (not isinstance(selected, (int, float)) or isinstance(selected, bool)
                      or not math.isfinite(float(selected))):
            detail = f"指定输出字段 {field} 不存在或不是有限数值，无法核对"
        elif field and c.get("claimed") is not None:
            hit = float(selected)
            rel = abs(hit - c["claimed"]) / (abs(c["claimed"]) or 1.0)
            verdict = rel <= tol
            detail = (f"指定字段 {field}：模型自报 {c['claimed']:.12g}，"
                      f"工具返回 {hit:.12g}，相对偏差 {rel * 100:.2f}%（允差 {tol * 100:.0f}%）")
        elif c.get("claimed") is not None and len(unique_values) == 1:
            hit = next(iter(unique_values))
            rel = abs(hit - c["claimed"]) / (abs(c["claimed"]) or 1.0)
            verdict = rel <= tol
            detail = (f"模型自报 {c['claimed']:g}，工具就近给出 {hit:g}，"
                      f"相对偏差 {rel * 100:.2f}%（允差 {tol * 100:.0f}%）")
        elif c.get("claimed") is not None and len(unique_values) > 1:
            detail = f"工具输出 {len(unique_values)} 个不同数值，未指定对应字段或索引，不能按最接近数值判定"
        elif nums:
            verdict = None
            detail = f"模型未给具体数值；工具输出 {len(nums)} 个数值可复核"
        c["本地复核"] = {"工具": tool, "执行": "成功",
                         "工具输出": [n for n, _ in nums[:6]],
                         "判定": verdict, "说明": detail}
        log.info("evidence.claim.checked", tool=tool, claim=c["claim"][:40],
                 verdict=verdict)

        # 工具判得了就以工具为准；判不了（模型没给数值）保留模型自己的说法
        if verdict is not None:
            c["passed"] = verdict
            c["依据"] = "本地工具复算"
        else:
            c["依据"] = "模型判断（工具输出未能唯一对应数值）" if c.get("claimed") is not None and len(unique_values) > 1 else "模型判断（数值未量化）"
            if c.get("passed") is True:
                c["passed"] = None
    return claims


def failing_claims(claims: list) -> list:
    """最终判失败的条目。"""
    return [c for c in claims if c.get("passed") is False and c.get("轮次状态") != "历史（后续已重查）"]


def claims_by_expert(claims: list) -> dict:
    """把失败条目按专家归堆 —— 只把本人那条意见发回本人，不再整篇转发。"""
    buckets: dict = {}
    for c in failing_claims(claims):
        buckets.setdefault(c.get("expert") or "", []).append(c)
    return buckets


def render_sim_check(check: dict) -> str:
    """比对结果压成一段中文文本，注入提示词或写进报告。"""
    if not check:
        return ""
    lines = [f"基准：{check.get('基准', '')}；"
             f"共 {check['n_points']} 个数值点，"
             f"判失败 {check['n_fail']} 点，样本不足不判 {check['n_skip']} 点；"
             f"最大偏差 {check['worst_decades']} 个数量级"]
    for p in check["points"]:
        if p["ok"] is True:
            tag = "通过"
        elif p["ok"] is False:
            tag = "**不通过**"
        else:
            tag = "样本不足"
        dev = "—" if p["dev_decades"] is None else f"{p['dev_decades']:+.2f} 数量级"
        theo = "—" if not p["ber_theo"] else f"{p['ber_theo']:.3e}"
        lines.append(f"  Eb/N0={p['ebn0_db']:g} dB  仿真 {p['ber']:.3e}  "
                     f"理论 {theo}  偏差 {dev}  [{tag}]")
    return "\n".join(lines)


def attach_synth_check(check: dict, synth_out: dict) -> dict:
    """把 Yosys 综合体检并进 hw_check，不改变既有的 ok/judged 语义。

    设计取舍：综合体检**不翻转**仿真的 ok。仿真是功能裁决，综合是结构体检，
    两件事分开报；仿真通过但检出锁存器时，ok 仍为 True，但 summary 里明说
    “功能仿真通过，但综合检出问题”，并写入 check["synth"]，让下游（报告/返工提示）
    都能看到，而不是被一个“通过”盖掉。
    """
    if not check or not synth_out:
        return check
    res = synth_out.get("result")
    if not isinstance(res, dict) or "综合完成" not in res:
        # 工具不可用 / 代码为空等：如实记一笔“未做”，绝不当作通过
        check["synth"] = {"done": False, "note": str(res)[:160]}
        return check
    if res.get("综合完成") is False:
        check["synth"] = {"done": True, "ok": False, "problems": list(res.get("错误") or [])[:3]}
        note = "综合失败：" + "；".join(str(x) for x in (res.get("错误") or [])[:2])[:180]
    else:
        problems = []
        if isinstance(res.get("锁存器"), dict):
            problems.append("检出锁存器 " + str(res["锁存器"]))
        if res.get("告警") not in (None, "无"):
            problems.append("告警 " + str(res["告警"]))
        check["synth"] = {"done": True, "ok": not problems, "problems": problems,
                          "cells": res.get("单元总数"), "ffs": res.get("触发器数")}
        note = ("可综合，" + f"触发器 {res.get('触发器数')}、单元 {res.get('单元总数')}（Yosys 通用库，非器件资源）"
                if not problems else "综合检出问题：" + "；".join(problems))
    base = check.get("summary", "")
    check["summary"] = (base + " ｜ " if base else "") + "综合体检：" + note
    return check


def render_hw_check(check: dict) -> str:
    """RTL 仿真判定压成中文文本，注入提示词或写进报告。"""
    if not check:
        return ""
    if not check.get("工具可用", True):
        return check.get("summary", "")
    lines = [f"基准：{check.get('基准', '')}；"
             f"编译{'通过' if check.get('compile_ok') else '失败'}；"
             f"{'有 testbench' if check.get('has_testbench') else '无 testbench'}；"
             f"判定：{check.get('summary', '')}"]
    if check.get("markers"):
        lines.append("  痕迹：" + " / ".join(check["markers"]))
    for e in check.get("errors", [])[:5]:
        lines.append("  · " + str(e)[:300])
    if check.get("judged") == 0 and check.get("编译错误"):
        lines.append("  编译错误：" + str(check["编译错误"])[:400])
    syn = check.get("synth")
    if syn and syn.get("done") and not syn.get("ok"):
        for p in (syn.get("problems") or [])[:3]:
            lines.append("  · 综合：" + str(p)[:300])
    return "\n".join(lines)


def render_claims(claims: list) -> str:
    """校验条目压缩成中文文本，供提示词引用 / 报告展示。"""
    if not claims:
        return ""
    out = []
    for c in claims:
        mark = "通过" if c.get("passed") else ("不通过" if c.get("passed") is False else "未判")
        who = f"[{c['expert']}] " if c.get("expert") else ""
        line = f"- {who}{c['claim']} —— {mark}"
        if c.get("本地复核") and c["本地复核"].get("说明"):
            line += f"（本地工具复核：{c['本地复核']['说明']}）"
        elif c.get("reason"):
            line += f"（理由：{c['reason']}）"
        out.append(line)
    return "\n".join(out)
