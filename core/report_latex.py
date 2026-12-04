# -*- coding: utf-8 -*-
"""
LaTeX 报告生成器 —— 与 core/report.py 的 HTML 报告同源同内容，换一种排版出口。

为什么单独一条线（而不是把 HTML 转成 PDF）：
  HTML 那条路为了让 KaTeX 在浏览器里渲染，必须先过 core.report.sanitize_math /
  balance_math —— 一旦定界符未闭合或误配，它就把公式**降级成纯文本**
  （\\frac{a}{b} → (a)/(b)、\\alpha → α），这正是「报告看起来像纯文本」的根因。
  走 LaTeX 时公式交给 TeX 引擎自己排版，这边只需：
    · restore_latex_ctrl 还原被 JSON 吃掉的反斜杠（"\\theta" 曾被 json.loads 当成制表符）；
    · 只把**真正无法配平**的 $ 转义成字面量，公式源码一个字符都不改写。
  所以 LaTeX 出口的公式保真度严格高于 HTML 出口。

产物：<output_dir>/latex_<ts>/report.tex（+ 图片 + 编译出的 report.pdf）。
编译失败不抛异常——.tex 仍然可用，可自行 xelatex 重编或拖进 Overleaf。
"""
import base64
import os
import re
import shutil
import subprocess
from datetime import datetime
from uuid import uuid4

from core.report import _TOOL_CN, latex_to_plain, restore_latex_ctrl

# ══════════════════════════════════════════════════════════════════
#  公式隔离：只动定界符，不动公式内容
# ══════════════════════════════════════════════════════════════════
_MATH_SPLIT = re.compile(r"(\$\$[^$]*?\$\$|\$[^$\n]*?\$)")


def _balance_math_tex(text: str) -> str:
    """把**无法配平**的 $ 转义成字面美元号，其余原样保留。

    取向与 core.report.balance_math 正相反：那边为让网页能看，把公式残骸转纯文本；
    这边只要定界符配对就把公式源码原样交给 TeX。奇数个 $ 时只转义最末一个——
    它前面成对的公式照常排版，多出来的那个不会把后半篇全拖进数学模式。
    """
    s = str(text or "")
    if s.count("$") % 2 == 0:
        return s
    return s[::-1].replace("$", r"\$"[::-1], 1)[::-1]


# ══════════════════════════════════════════════════════════════════
#  转义与轻量 Markdown
# ══════════════════════════════════════════════════════════════════
_BS_SENTINEL = "\x00BS\x00"

# 反斜杠必须最先换走，否则后两步插入的 \textbackslash{} 之类的花括号会被再转义一次
_ESCAPES = (("&", r"\&"), ("%", r"\%"), ("$", r"\$"), ("#", r"\#"),
            ("_", r"\_"), ("{", r"\{"), ("}", r"\}"),
            ("~", r"\textasciitilde{}"), ("^", r"\textasciicircum{}"))

_MD_BOLD = re.compile(r"\*\*(.+?)\*\*")
_MD_CODE = re.compile(r"`([^`]+)`")
_MD_LINK = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")


def _escape_md(s: str) -> str:
    """转义 LaTeX 特殊字符，再把残留的 Markdown 记号换成 LaTeX 命令。

    下划线一律转义成字面下划线（不认 _斜体_）：通信文本里 x_i / H_0 这类下标标识符
    远比斜体常见，认错一次就会毁掉一整段公式。
    """
    s = str(s or "").replace("\\", _BS_SENTINEL)
    for a, b in _ESCAPES:
        s = s.replace(a, b)
    s = s.replace(_BS_SENTINEL, r"\textbackslash{}")
    s = _MD_CODE.sub(r"\\texttt{\1}", s)
    s = _MD_BOLD.sub(r"\\textbf{\1}", s)
    s = _MD_LINK.sub(r"\\href{\2}{\1}", s)
    return s


def _inline(raw_line: str) -> str:
    """行内转换：数学片段原样透传，其余片段转义 + 轻量 Markdown。"""
    parts = _MATH_SPLIT.split(str(raw_line if raw_line is not None else ""))
    return "".join(_balance_math_tex(p) if i % 2 else _escape_md(p)
                   for i, p in enumerate(parts))


def _plain_fragment(s: str) -> str:
    """无法配平的公式残骸：先纯文本化再转义，免得 TeX 报未知命令。"""
    return _escape_md(latex_to_plain(str(s or "")))


# ══════════════════════════════════════════════════════════════════
#  Markdown → LaTeX 正文
# ══════════════════════════════════════════════════════════════════
_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
_ULIST = re.compile(r"^\s*[-*+]\s+(.*)$")
_OLIST = re.compile(r"^\s*(\d+)[.)]\s+(.*)$")
_RULE = re.compile(r"^\s*([-*_])\1{2,}\s*$")
_TABLE_SEP = re.compile(r"^\s*\|?[\s:|-]+\|[\s:|-]*$")

# LLM 输出里 # 与 ## 混用很常见，统一压低一级，让它们落在 section 之下不抢章节号
_HEAD_CMD = {1: "subsection", 2: "subsubsection", 3: "paragraph",
             4: "subparagraph", 5: "subparagraph", 6: "subparagraph"}


def _table_block(rows: list) -> str:
    """Markdown 管道表 → booktabs 表格。首行表头，第二行分隔线丢弃。"""
    def cells(ln):
        return [c.strip() for c in ln.strip().strip("|").split("|")]

    body = [r for r in rows if not _TABLE_SEP.match(r)]
    if len(body) < 2:
        return ""
    head = cells(body[0])
    ncol = len(head)
    rest = [(cells(r) + [""] * ncol)[:ncol] for r in body[1:]]
    # Markdown tables often contain long prose even with only two columns.
    # Wrap every column within the page width instead of expanding tabular.
    spec = "".join([r">{\raggedright\arraybackslash}X"] * ncol)
    lines = ["\\begin{center}\\small",
             f"\\begin{{tabularx}}{{\\linewidth}}{{{spec}}}", "\\toprule",
             " & ".join(_inline(h) for h in head) + " \\\\", "\\midrule"]
    lines += [" & ".join(_inline(c) for c in r) + " \\\\" for r in rest]
    lines += ["\\bottomrule", "\\end{tabularx}", "\\end{center}"]
    return "\n".join(lines)


def md_to_tex(text) -> str:
    """把 Agent 产出的 Markdown 正文转成 LaTeX 片段（公式保真）。"""
    lines = restore_latex_ctrl(str(text if text is not None else "")).split("\n")
    out, i = [], 0
    while i < len(lines):
        ln = lines[i]

        # 围栏代码：原样进 lstlisting，内部特殊字符不转义
        if ln.lstrip().startswith("```"):
            lang = ln.lstrip()[3:].strip()
            body, i = [], i + 1
            while i < len(lines) and not lines[i].lstrip().startswith("```"):
                body.append(lines[i])
                i += 1
            i += 1
            out.append("\\begin{lstlisting}[language=%s,breaklines=true]\n%s\n\\end{lstlisting}"
                       % (lang if lang.isalnum() else "text", "\n".join(body)))
            continue

        # 独立公式块 $$...$$
        if ln.strip().startswith("$$"):
            stripped = ln.strip()
            if stripped.endswith("$$") and stripped != "$$":
                out.append(stripped)
                i += 1
                continue
            body, i = [stripped[2:]], i + 1
            while i < len(lines) and "$$" not in lines[i]:
                body.append(lines[i])
                i += 1
            if i < len(lines):
                body.append(lines[i].split("$$")[0])
                i += 1
                out.append("\\begin{equation*}\n" + "\n".join(body).strip()
                           + "\n\\end{equation*}")
            else:
                out.append(_plain_fragment(" ".join(body)))   # 未闭合：整块降级，不报错
            continue

        # 管道表
        if ln.strip().startswith("|"):
            rows, j = [], i
            while j < len(lines) and lines[j].strip().startswith("|"):
                rows.append(lines[j])
                j += 1
            tbl = _table_block(rows)
            if tbl:
                out.append(tbl)
                i = j
                continue

        if not ln.strip():
            out.append("")
            i += 1
            continue

        if _RULE.match(ln):
            out.append("\\par\\noindent\\textcolor{rulegray}{\\rule{\\linewidth}{0.4pt}}\\par")
            i += 1
            continue

        m = _HEADING.match(ln)
        if m:
            out.append(f"\\{_HEAD_CMD[len(m.group(1))]}*{{{_inline(m.group(2))}}}")
            i += 1
            continue

        if ln.lstrip().startswith(">"):
            body, j = [], i
            while j < len(lines) and lines[j].lstrip().startswith(">"):
                body.append(re.sub(r"^\s*>\s?", "", lines[j]))
                j += 1
            out.append("\\begin{quote}\n" + "\n\n".join(_inline(b) for b in body)
                       + "\n\\end{quote}")
            i = j
            continue

        # 列表：同类连续行合成一个环境；遇到任何不匹配的行立即收尾（不吞掉后文）
        if _ULIST.match(ln) or _OLIST.match(ln):
            ordered = bool(_OLIST.match(ln))
            pat = _OLIST if ordered else _ULIST
            idx = 2 if ordered else 1
            items, j = [], i
            while j < len(lines):
                mo = pat.match(lines[j])
                if not mo:
                    break
                items.append(_inline(mo.group(idx)))
                j += 1
            env = "enumerate" if ordered else "itemize"
            out.append(f"\\begin{{{env}}}\n"
                       + "\n".join(f"  \\item {it}" for it in items)
                       + f"\n\\end{{{env}}}")
            i = j
            continue

        out.append(_inline(ln))
        i += 1

    # 连续空行压成一个，免得段落间距被撑开
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()


# ══════════════════════════════════════════════════════════════════
#  结构化区块（与 HTML 版 _sim_check_html / _claims_section_html 同构）
# ══════════════════════════════════════════════════════════════════
def _verdict_tex(verdict: str):
    """三级评级 → (短语, 颜色名)，判定口径与 HTML 版完全一致。"""
    from core.verdict import verdict_level
    level = verdict_level(verdict)
    if level == 'fail':
        return "不通过", "badred"
    if level == 'warn':
        return "有条件通过", "warnorange"
    if level == 'pass':
        return "通过", "passgreen"
    return "待评审", "softgray"


def _fmt_cap(v) -> str:
    """容量数值列：频谱效率 4 位小数，比特率科学计数法（与 HTML 版 _cap_num 同口径）。"""
    if v is None:
        return "—"
    try:
        f = float(v)
    except (TypeError, ValueError):
        return "—"
    return f"{f:.4f}" if abs(f) < 1e5 else f"{f:.4e}"


def _sim_check_tex(check: dict) -> str:
    """仿真↔理论逐点比对表。误码率与容量两种口径共用一张表，按 kind 分派列名。"""
    if not check or not check.get("points"):
        return ""
    cap = check.get("kind") == "capacity"
    unit = check.get("unit", "bps_per_hz")
    rows = []
    for p in check["points"]:
        if cap:
            x = p.get("snr_db")
            vs, th = _fmt_cap(p.get("eta_sim")), _fmt_cap(p.get("eta_theo"))
        else:
            x = p.get("ebn0_db")
            vs = "%.3e" % p["ber"] if p.get("ber") is not None else "—"
            th = "%.3e" % p["ber_theo"] if p.get("ber_theo") is not None else "—"
        dev = p.get("dev_decades")
        if p.get("ok") is None:
            mark = "未判"
        elif p.get("ok"):
            mark = "\\textcolor{passgreen}{$\\checkmark$}"
        else:
            mark = "\\textcolor{badred}{$\\times$}"
        rows.append(" & ".join([
            f"{x:g}" if x is not None else "—", vs, th,
            f"{dev:+.2f}" if dev is not None else "—",
            mark, _inline(p.get("note") or ""),
        ]) + " \\\\")

    if check.get("ok"):
        head, color = "仿真与理论一致", "passgreen"
    elif not check.get("judged"):
        head, color = ("无可用判定点" if cap else "样本量不足，未作判定"), "warnorange"
    else:
        head, color = f"{check.get('n_fail', 0)}/{check.get('judged')} 点超差", "badred"
    basis = check.get("基准") or ("comm_lib.capacity" if cap else "comm_lib 理论曲线")
    meta = (f"最大偏差 {check.get('worst_decades', 0):+.2f} 数量级 $\\cdot$ 比照基准："
            + _inline(basis))
    for key, label in (("天线", "天线配置"), ("公式", "公式")):
        if check.get(key):
            meta += " $\\cdot$ " + label + "：" + _inline(str(check[key]))

    if cap:
        vh = "仿真频谱效率 (bps/Hz)" if unit == "bps_per_hz" else "仿真容量 (bps)"
        cols = ["SNR (dB)", vh, "理论频谱效率 (bps/Hz)", "偏差(数量级)", "判定", "说明"]
        note = ("偏差 $=\\log_{10}$(仿真频谱效率/理论频谱效率)；容量与频谱效率只相差带宽"
                "这一常数因子，故统一折到频谱效率口径。「未判」表示该点口径或带宽无法折算。")
    else:
        cols = ["Eb/N0 (dB)", "仿真误码率", "理论误码率", "偏差(数量级)", "判定", "说明"]
        note = ("偏差 $=\\log_{10}$(仿真/理论)；「未判」表示该点观察到的误码事件少于既定门限，"
                "统计涨落过大，不作通过/失败结论。")

    return "\n".join([
        "\\begin{tcolorbox}[colback=white,colframe=%s,boxrule=0.5pt,arc=2pt," % color,
        "  title={\\textbf{仿真$\\leftrightarrow$理论逐点定量比对}\\hfill "
        "\\normalfont\\scriptsize %s}]" % meta,
        "\\scriptsize",
        "\\begin{tabular}{l r r r c p{4.0cm}}", "\\toprule",
        " & ".join(cols) + " \\\\", "\\midrule",
        *rows, "\\bottomrule", "\\end{tabular}",
        "\\\\[2pt]\\raggedright\\scriptsize " + note,
        "\\end{tcolorbox}",
    ])


def _hw_check_tex(check: dict) -> str:
    """RTL 编译仿真判定卡。与仿真对照组不同：这里只有仿真器的裁决，没有理论列。"""
    if not check:
        return ""
    if not check.get("工具可用", True):
        return ("\\begin{tcolorbox}[colback=white,colframe=warnorange,boxrule=0.5pt,"
                "arc=2pt,title={\\textbf{RTL 验证未执行}}]\\scriptsize "
                + _inline(check.get("summary", "")) + "\n\\end{tcolorbox}")

    if check.get("ok"):
        color, head = "passgreen", "RTL 编译仿真通过"
    elif check.get("judged") == 0:
        color, head = "warnorange", "RTL 已编译，功能未判定"
    else:
        color, head = "badred", "RTL 编译/仿真不合格"

    bits = [f"编译{'通过' if check.get('compile_ok') else '失败'}",
            "含 testbench" if check.get("has_testbench") else "无 testbench（仅编译）"]
    if check.get("timed_out"):
        bits.append("仿真超时")
    if check.get("markers"):
        bits.append("痕迹 " + " / ".join(check["markers"]))

    lines = [
        "\\begin{tcolorbox}[colback=white,colframe=%s,boxrule=0.5pt,arc=2pt," % color,
        "  title={\\textbf{%s}\\hfill \\normalfont\\scriptsize %s $\\cdot$ 基准：%s}]"
        % (head, " $\\cdot$ ".join(bits), _inline(check.get("基准", "Icarus Verilog"))),
        "\\scriptsize", _inline(check.get("summary", "")),
    ]
    for e in (check.get("errors") or [])[:5]:
        lines.append("\\\\[2pt]\\textcolor{badred}{$\\times$} " + _inline(str(e)[:400]))
    if not check.get("errors") and check.get("编译错误"):
        lines.append("\\\\[2pt]\\textcolor{badred}{$\\times$} "
                     + _inline(str(check["编译错误"])[:600]))
    lines += ["\n\\end{tcolorbox}"]
    return "\n".join(lines)


def _claims_tex(claims: list) -> str:
    """结论复核台账：模型自报数值 vs 本地工具真跑结果（工具证据优先）。"""
    if not claims:
        return ""
    rows = []
    for c in claims:
        passed = c.get("passed")
        mark = ("\\textcolor{passgreen}{通过}" if passed is True and c.get("依据") == "本地工具复算"
                else "\\textcolor{warnorange}{模型认为通过}" if passed is True
                else "\\textcolor{badred}{不通过}" if passed is False
                else "\\textcolor{warnorange}{未核实}")
        if c.get("校验轮次") is not None:
            mark += "\\newline " + _inline(f"第{c['校验轮次']}轮 " + str(c.get("轮次状态", "")))
        tool = c.get("tool") or "none"
        tool_txt = "—" if tool == "none" else _TOOL_CN.get(tool, tool)
        claimed, local = c.get("claimed"), c.get("本地复核")
        if isinstance(local, dict):
            local = local.get("说明") or ("执行失败" if local.get("执行") == "失败" else "未得到可量化判定")
        rows.append(" & ".join([
            _inline(str(c.get("claim", ""))),
            _inline(str(c.get("expert", "") or "—")),
            _inline(tool_txt),
            _inline("—" if claimed is None else str(claimed)),
            _inline("—" if local is None else str(local)),
            mark, _inline(str(c.get("依据", ""))),
        ]) + " \\\\")
    current = [c for c in claims if c.get("轮次状态") == "本轮"]
    unknown = sum(1 for c in claims if c.get("轮次状态") is None)
    n_bad = sum(1 for c in current if c.get("passed") is False)
    n_unverified = sum(1 for c in current if c.get("passed") is None)
    n_proven = sum(1 for c in current if c.get("passed") is False and c.get("依据") == "本地工具复算")
    pending = sum(1 for c in claims if c.get("passed") is False and c.get("轮次状态") == "历史（后续未逐条重查）")
    head = ("待核结论 & 专家 & 复算工具 & 自报数值 & 工具输出 & 判定 & 依据 \\\\ \\midrule")
    return "\n".join([
        "\\section{结论复核台账}",
        f"台账共 {len(claims)} 条记录，当前轮 {n_bad} 条不通过（{n_proven} 条由工具复算）、{n_unverified} 条未核实；历史未逐条重查的不通过记录 {pending} 条，轮次未知 {unknown} 条。"
        "历史未重查不能视为已解决；模型判断与工具结论请按依据列区分。",
        "\\scriptsize\\begin{longtable}{p{2.8cm} p{0.7cm} p{1.3cm} p{0.8cm} p{2.5cm} p{0.9cm} p{2.2cm}}", "\\toprule",
        head, "\\endfirsthead", "\\toprule", head, "\\endhead",
        *rows, "\\bottomrule", "\\end{longtable}",
    ])


_STEP_NAMES = {"plan": "问题拆解", "literature": "文献调研", "experts": "专家论证",
               "correction": "闭环修正", "verify": "综合校验", "compile": "报告统稿"}


def _trace_tex(steps, experts, literature, verdict, draft) -> str:
    """附录：星型拓扑消息轨迹 + 各环节材料体量清单（过程可追溯、原文可定位）。"""
    steps = steps or []
    parts = []
    if steps:
        head = ("\\# & 环节 & 发送方 & 接收方 & 消息类型 & 字符数 \\\\ \\midrule")
        parts += ["本次研究共 %d 条星型拓扑消息（所有中转方均为 orchestrator，"
                  "智能体之间不直接对话）。" % len(steps),
                  "\\scriptsize\\begin{longtable}{r p{2.4cm} p{2.5cm} p{2.5cm} p{2.0cm} r}",
                  "\\toprule", head, "\\endfirsthead", "\\toprule", head, "\\endhead"]
        for i, s in enumerate(steps, 1):
            parts.append(" & ".join([
                str(i), _inline(_STEP_NAMES.get(s.get("step"), s.get("step", ""))),
                _inline(s.get("from", "")), _inline(s.get("to", "")),
                _inline(s.get("type", "")), str(s.get("chars", 0)),
            ]) + " \\\\")
        parts += ["\\bottomrule", "\\end{longtable}"]

    mat = []

    def add(label, text, note=""):
        if text:
            mat.append(f"{_inline(label)} & {len(text)} 字 & {_inline(note)} \\\\")

    add("文献综述", literature, "全文见「文献综述」章")
    for e in experts:
        add(f"{e.get('expert')}_agent 论证原文", e.get("answer"), "全文见「核心发现」章对应小节")
    add("综合校验意见", verdict, "全文见「综合校验」章")
    if draft:
        add("统稿正文（核心发现合计）",
            "".join(f.get("content", "") for f in draft.get("findings", [])),
            f"{len(draft.get('findings', []))} 节·「核心发现」章")
    if mat:
        parts += ["\\vspace{6pt}", "材料体量清单：",
                  "\\scriptsize\\begin{longtable}{p{4.6cm} r p{5.0cm}}", "\\toprule",
                  "材料 & 体量 & 全文位置 \\\\ \\midrule", "\\endfirsthead",
                  "\\toprule", "材料 & 体量 & 全文位置 \\\\ \\midrule", "\\endhead",
                  *mat, "\\bottomrule", "\\end{longtable}"]
    return "\n".join(parts) if parts else "无过程记录。"


# ══════════════════════════════════════════════════════════════════
#  文档模板
# ══════════════════════════════════════════════════════════════════
_PREAMBLE = r"""\documentclass[12pt,a4paper,fontset=windows]{ctexart}

\usepackage{amsmath,amssymb}
\usepackage{booktabs}
\usepackage{longtable}
\usepackage{tabularx}
\usepackage{array}
\usepackage{graphicx}
\usepackage{geometry}
\usepackage{xcolor}
\usepackage{listings}
\usepackage{tcolorbox}
\usepackage{titlesec}
\usepackage[hidelinks]{hyperref}

\geometry{left=2.6cm,right=2.6cm,top=2.8cm,bottom=2.6cm}
\linespread{1.35}

\definecolor{passgreen}{HTML}{2E7D32}
\definecolor{badred}{HTML}{C62828}
\definecolor{warnorange}{HTML}{E65100}
\definecolor{softgray}{HTML}{6B7280}
\definecolor{inkblue}{HTML}{1A237E}
\definecolor{rulegray}{HTML}{D8DEE9}
\definecolor{codebg}{HTML}{F6F8FA}

\setlength{\parskip}{0.35em}
\setlength{\parindent}{2em}

\titleformat{\section}{\normalfont\Large\bfseries\color{inkblue}}{\thesection}{0.7em}{}
\titleformat{\subsection}{\normalfont\large\bfseries\color{inkblue}}{\thesubsection}{0.6em}{}
\titleformat{\subsubsection}{\normalfont\normalsize\bfseries}{\thesubsubsection}{0.5em}{}

\lstset{
  basicstyle=\ttfamily\scriptsize,
  breaklines=true,
  breakatwhitespace=false,
  columns=fullflexible,
  keepspaces=true,
  backgroundcolor=\color{codebg},
  frame=single,
  rulecolor=\color{rulegray},
  framexleftmargin=4pt,
  xleftmargin=6pt,
  showstringspaces=false,
}

\newtcolorbox{leadbox}{colback=codebg,colframe=rulegray,boxrule=0.4pt,
  arc=2pt,left=8pt,right=8pt,top=6pt,bottom=6pt}

\begin{document}
"""

_SIGN = ("\\vspace{1.2em}\\par\\noindent\\textcolor{softgray}{\\small "
         "本报告由 AI for Comm 多智能体科研协作系统自动生成：本地编排器负责流程编排与"
         "工具调用。模型论证、工具实测与未核实内容须按证据记录分别辨认；"
         "台账包含历史结论，不代表每条数值均已通过复算。}")


# ══════════════════════════════════════════════════════════════════
#  图片：PNG 落盘为独立文件，供 \includegraphics 引用
# ══════════════════════════════════════════════════════════════════
def _write_images(images: list, work_dir: str) -> list:
    """base64 PNG → 文件。LaTeX 不认 data URI，必须落盘。返回文件名列表。"""
    names = []
    for i, b64 in enumerate(images or [], 1):
        name = f"figure_{i}.png"
        try:
            with open(os.path.join(work_dir, name), "wb") as f:
                f.write(base64.b64decode(b64))
            names.append(name)
        except Exception:
            continue
    return names


def _figures_tex(names: list) -> str:
    if not names:
        return ""
    return "\n".join(
        "\\begin{center}\\includegraphics[width=0.82\\linewidth]{%s}\\\\[2pt]"
        "\\textcolor{softgray}{\\small 图 %d\\quad 仿真结果}\\end{center}" % (n, i)
        for i, n in enumerate(names, 1))


# ══════════════════════════════════════════════════════════════════
#  主入口
# ══════════════════════════════════════════════════════════════════
def generate_latex_report(
    topic: str,
    plan: dict,
    literature: str,
    experts: list,
    verdict: str,
    total_time: str = "—",
    output_dir: str = "outputs",
    draft: dict = None,
    steps: list = None,
    claims: list = None,
    compile_pdf: bool = True,
) -> str:
    """渲染科研任务流水线的 LaTeX 报告，返回 .tex 路径。

    入参与 core.report.generate_research_report 完全一致——两者是同一份内容的两个
    出口：HTML 供网页浏览，LaTeX 供打印/投稿。

    Args:
        compile_pdf: True 时用 xelatex 编译 PDF（产物在同目录）；编译失败只告警，
                     .tex 照常返回，不阻断流水线。
    """
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    work_dir = os.path.join(output_dir, f"latex_{stamp}_{uuid4().hex}")
    os.makedirs(work_dir)

    body = []
    verdict_short, verdict_color = _verdict_tex(verdict)
    experts_line = "、".join(e["expert"] for e in experts) or "—"
    angles = plan.get("angles", [])
    n_agents = (1 + (1 if literature and not literature.startswith("(") else 0)
                + len(experts) + (1 if verdict and not verdict.startswith("(") else 0)
                + (1 if draft else 0))

    # ── 题名页 ──
    body += [
        "\\begin{titlepage}\\centering",
        "\\vspace*{2.2cm}",
        "{\\color{inkblue}\\Huge\\bfseries 通信领域多智能体\\par}",
        "\\vspace{0.35cm}",
        "{\\color{inkblue}\\Huge\\bfseries 科研协作报告\\par}",
        "\\vspace{0.9cm}",
        "\\noindent\\textcolor{rulegray}{\\rule{\\linewidth}{1.2pt}}",
        "\\vspace{0.9cm}",
        "{\\Large\\bfseries " + _inline(topic) + "\\par}",
        "\\vspace{0.9cm}",
        "{\\normalsize 评审结论：\\textcolor{%s}{\\bfseries %s}\\par}"
        % (verdict_color, verdict_short),
        "\\vspace{1.4cm}",
        "\\begin{tabular}{r l}",
        f"参与智能体 & {len(experts) + 2} 个（本次出证 {n_agents} 个）\\\\",
        f"子问题拆解 & {len(angles)} 个 \\\\",
        f"领域专家 & {_inline(experts_line)} \\\\",
        f"规划者 & {_inline(plan.get('planner', '—') or '—')} \\\\",
        f"总耗时 & {total_time} 秒 \\\\",
        f"生成时间 & {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} \\\\",
        "\\end{tabular}",
        "\\vfill",
        "{\\small\\textcolor{softgray}{多模型智能体 $\\times$ "
        "本地编排器与工具链}\\par}",
        "\\end{titlepage}",
        "\\tableofcontents",
        "\\newpage",
    ]

    # ── 执行摘要 ──
    if draft and draft.get("summary"):
        body += ["\\section*{执行摘要}",
                 "\\addcontentsline{toc}{section}{执行摘要}",
                 "\\begin{leadbox}", md_to_tex(draft["summary"]), "\\end{leadbox}"]
        if draft.get("keywords"):
            body.append("\\vspace{2pt}\\noindent\\textbf{关键词：}"
                        + "；".join(_inline(k) for k in draft["keywords"]))

    # ── Ⅰ 课题与拆解 ──
    body += ["\\section{课题与拆解}", "\\noindent\\textbf{研究课题：}" + _inline(topic), ""]
    if draft and draft.get("background"):
        body.append(md_to_tex(draft["background"]))
    body += ["\\subsection*{子问题与专家归属}",
             "\\begin{center}\\small\\begin{tabular}{r p{9.2cm} l}\\toprule",
             "\\# & 子问题 & 承担专家 \\\\ \\midrule"]
    for i, a in enumerate(angles, 1):
        body.append(f"{i} & {_inline(a['question'])} & {_inline(a['expert'])} \\\\")
    body.append("\\bottomrule\\end{tabular}\\end{center}")

    # ── Ⅱ 文献综述 ──
    body.append("\\section{文献综述}")
    if literature and not literature.startswith("("):
        body.append(md_to_tex(literature))
    else:
        body.append("\\textcolor{softgray}{（本轮未获得文献综述）}")

    # ── Ⅲ 核心发现 ──
    by_expert = {e.get("expert"): e for e in experts}
    body.append("\\section{核心发现}")
    if draft and draft.get("findings"):
        for i, f in enumerate(draft["findings"], 1):
            ekey = str(f.get("expert", "")).replace("_agent", "").strip()
            src = by_expert.get(ekey) or (experts[i - 1] if i - 1 < len(experts) else {})
            title = f.get("title") or src.get("question", "")
            body.append(f"\\subsection{{{i}. {_inline(title)}}}")
            if f.get("degraded"):
                body.append("\\textcolor{warnorange}{\\small（本节为原文直录，未经主编提炼）}")
            body.append(md_to_tex(f.get("content", "")))
            figs = _figures_tex(_write_images(src.get("images"), work_dir))
            if figs:
                body.append(figs)
            sc = _sim_check_tex(src.get("sim_check"))
            if sc:
                body.append(sc)
            hc = _hw_check_tex(src.get("hw_check"))
            if hc:
                body.append(hc)
            if src.get("answer"):
                body += ["\\begin{quote}\\small\\textbf{专家原文全貌（%d 字）}"
                         "\\end{quote}" % len(src["answer"]),
                         md_to_tex(src["answer"])]
    else:
        for i, e in enumerate(experts, 1):
            body.append(f"\\subsection{{{i}. {_inline(e['question'])}}}")
            body.append("\\textcolor{warnorange}{\\small（未统稿，以下为专家原文）}")
            body.append(md_to_tex(e.get("answer", "")))
            figs = _figures_tex(_write_images(e.get("images"), work_dir))
            if figs:
                body.append(figs)
            sc = _sim_check_tex(e.get("sim_check"))
            if sc:
                body.append(sc)
            hc = _hw_check_tex(e.get("hw_check"))
            if hc:
                body.append(hc)

    # ── Ⅳ 交叉分析 ──
    if draft and draft.get("cross_analysis"):
        body += ["\\section{交叉分析}", md_to_tex(draft["cross_analysis"])]

    # ── Ⅴ 综合校验 ──
    body += ["\\section{综合校验}",
             "\\noindent\\textbf{评审结论：}\\textcolor{%s}{\\bfseries %s}"
             % (verdict_color, verdict_short), ""]
    body.append(md_to_tex(re.sub(r"〔校验条目〕.*?〔/校验条目〕", "", verdict, flags=re.S)) if verdict
                else "\\textcolor{softgray}{（本轮未执行综合校验）}")

    # ── Ⅵ 结论与展望 ──
    if draft and (draft.get("conclusion") or draft.get("outlook")):
        body.append("\\section{综合结论与展望}")
        if draft.get("conclusion"):
            body += ["\\begin{leadbox}", md_to_tex(draft["conclusion"]), "\\end{leadbox}"]
        if draft.get("outlook"):
            body += ["\\subsection*{后续展望}", md_to_tex(draft["outlook"])]

    # ── 附录：复核台账 + 过程留痕 ──
    body += ["\\newpage", "\\appendix"]
    ck = _claims_tex(claims)
    if ck:
        body.append(ck)
    body += ["\\section{过程留痕}",
             _trace_tex(steps, experts, literature, verdict, draft),
             "\\vspace{1.0em}", _SIGN]

    tex_path = os.path.join(work_dir, "report.tex")
    with open(tex_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(_PREAMBLE + "\n".join(body) + "\n\n\\end{document}\n")

    if compile_pdf:
        pdf = compile_tex(tex_path)
        if pdf:
            print(f"[LaTeX] PDF 已生成: {pdf}")
        else:
            print("[LaTeX] [WARN] PDF 编译未通过，.tex 已保留，可自行用 xelatex 重编")
    return tex_path


# ══════════════════════════════════════════════════════════════════
#  编译
# ══════════════════════════════════════════════════════════════════
def compile_tex(tex_path: str, engine: str = "") -> str:
    """用 xelatex 编译，返回 PDF 路径（失败返回空串）。

    用 xelatex 而非 pdflatex：正文含中文，ctexart 要走 xeCJK 才不出豆腐块。
    跑两遍是必须的——目录页码与 longtable 列宽在第一遍之后才稳定。
    """
    work_dir = os.path.dirname(os.path.abspath(tex_path))
    if not engine:
        engine = "xelatex" if shutil.which("xelatex") else "latexmk"
    if not shutil.which(engine):
        return ""
    cmd = ([engine, "-xelatex", "-interaction=nonstopmode", "report.tex"]
           if engine == "latexmk"
           else [engine, "-interaction=nonstopmode", "-file-line-error", "report.tex"])
    for _ in range(2):
        try:
            subprocess.run(cmd, cwd=work_dir, capture_output=True, timeout=300)
        except Exception:
            return ""
    pdf = os.path.join(work_dir, "report.pdf")
    if os.path.exists(pdf) and os.path.getsize(pdf) > 1024:
        # 中间产物清掉，只留 .tex / .pdf / 图，目录干净
        for ext in (".aux", ".log", ".out", ".toc", ".synctex.gz",
                    ".fls", ".fdb_latexmk"):
            try:
                os.remove(os.path.join(work_dir, "report" + ext))
            except OSError:
                pass
        return pdf
    return ""
