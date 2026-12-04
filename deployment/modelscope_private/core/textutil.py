# -*- coding: utf-8 -*-
"""文本截断与“要求取值是否被覆盖”的小工具（无外部依赖，可离线测试）。"""
import re

ELLIPSIS = "\n……（中间省略 {n} 字）……\n"


def clip_head_tail(text: str, limit: int, tail_ratio: float = 0.5) -> str:
    """保头保尾地截断到约 limit 字。

    为什么不用 text[:limit]：模型的长答复结构通常是“旧结论 → 推导 → 修正后的最终结论/表”，
    结论在末尾。只留开头会让校验员看到的恰是被推翻前的版本，让统稿丢掉最终数值表
    （2026-10-23 实测：校验只看 600/20633 字，统稿只收 6000/20633 字，末尾最终表被切掉）。

    text 不超过 limit 原样返回；否则开头占 (1-tail_ratio)、结尾占 tail_ratio，中间标明省略字数。
    返回长度 ≈ limit（含省略标记），不会超出预算。
    """
    if not text or limit <= 0 or len(text) <= limit:
        return text or ""
    marker = ELLIPSIS.format(n=0)
    budget = max(limit - len(marker) - 4, 2)
    tail_n = max(1, int(budget * tail_ratio))
    head_n = max(1, budget - tail_n)
    omitted = len(text) - head_n - tail_n
    return text[:head_n] + ELLIPSIS.format(n=omitted) + text[-tail_n:]


# 课题里“w=1,2,3,4,6”“N=8,16,32”“SNR=0,5,10 dB”这类显式取值清单
_LIST_RE = re.compile(
    r"(?P<var>[A-Za-z][A-Za-z0-9_]{0,3})\s*[=∈]\s*\{?\s*(?P<vals>-?\d+(?:\.\d+)?(?:\s*[,，、/]\s*-?\d+(?:\.\d+)?){2,})\s*\}?")


def required_values(text: str) -> dict:
    """从课题/子问题文字里抽取“变量=显式取值清单”，如 {'w': ['1','2','3','4','6']}。
    只认至少 3 个取值的清单（避免把 “L=200, w=3” 这种单点参数当成清单）。"""
    out = {}
    for m in _LIST_RE.finditer(text or ""):
        vals = [v.strip() for v in re.split(r"[,，、/]", m.group("vals")) if v.strip()]
        if len(vals) >= 3:
            out.setdefault(m.group("var"), vals)
    return out


def missing_values(answer: str, required: dict) -> dict:
    """在 answer 里找不到的取值。判定“出现过”= 以 `var=值`、`var = 值`、`var:值`、表格行首列 `| 值 |`
    或 `$var=值$` 等形式出现。返回 {var: [缺失值...]}，全覆盖时为空 dict。"""
    miss = {}
    for var, vals in required.items():
        bad = []
        for v in vals:
            pat = (rf"{re.escape(var)}\s*[=:：]\s*{re.escape(v)}(?![\d.])"
                   rf"|\|\s*{re.escape(v)}\s*\|"
                   rf"|\b{re.escape(var)}\s*\{{?\s*{re.escape(v)}\s*\}}?(?![\d.])")
            if not re.search(pat, answer or ""):
                bad.append(v)
        if bad:
            miss[var] = bad
    return miss
