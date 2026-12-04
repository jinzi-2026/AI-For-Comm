# -*- coding: utf-8 -*-
"""
硬件仿真工具 —— 真实编译并运行 Verilog 代码（Icarus Verilog / Verilator）

补上 hw_agent 缺失的 RTL 验证闭环：Agent 生成 Verilog 后不再"纸上谈兵"，
而是本地真编译真仿真，拿回真实仿真输出。

仿真器探测顺序：iverilog+vvp（轻量，Windows 友好）→ verilator。
未安装时返回中文安装指引，绝不静默失败。
"""
import glob
import os
import re
import shutil
import subprocess
import tempfile
import textwrap

from tools.registry import tool

# 常见安装位置兜底（winget/msys2 装完可能不在当前会话 PATH 里）
_EXTRA_DIRS = [
    os.path.expanduser(r"~\AppData\Local\Microsoft\WinGet\Packages"),
    r"C:\msys64\usr\bin", r"C:\msys64\mingw64\bin",
    r"C:\iverilog\bin", r"C:\Program Files\Icarus Verilog\bin",
]


def _find_tool(exe: str):
    p = shutil.which(exe)
    if p:
        return p
    for d in _EXTRA_DIRS:
        if not os.path.isdir(d):
            continue
        hits = glob.glob(os.path.join(d, "**", exe), recursive=True)
        if hits:
            return hits[0]
    return None


@tool(
    "run_verilog",
    "真实编译并仿真 Verilog 代码（Icarus Verilog），返回仿真器实际输出。用于验证模块功能、测试激励结果",
    {"verilog_code": "设计代码（纯 Verilog 文本，多行用 \\n 分隔，不要包含测试激励）",
     "testbench_code": "测试激励代码（含 initial 块和 $display/$finish，可选但强烈建议）",
     "timeout": "仿真超时秒数，10~120，默认 60"},
)
def run_verilog(verilog_code: str, testbench_code: str = "", timeout: int = 60):
    iverilog = _find_tool("iverilog.exe") or _find_tool("iverilog")
    vvp = _find_tool("vvp.exe") or _find_tool("vvp")
    if not iverilog or not vvp:
        return {"ok": False, "result": {
            "错误": "本机未安装 Icarus Verilog 仿真器",
            "安装方法": "管理员 PowerShell 执行: winget install Icarus_Verilog 或从 icarus.com 下载 Windows 版",
        }}

    timeout = max(10, min(int(timeout or 60), 120))
    design = str(verilog_code or "").strip()
    tb = str(testbench_code or "").strip()
    if not design:
        return {"ok": False, "result": "设计代码为空"}

    with tempfile.TemporaryDirectory(prefix="hw_sim_") as tmpdir:
        files = [os.path.join(tmpdir, "design.v")]
        with open(files[0], "w", encoding="utf-8") as f:
            f.write(design)
        if tb:
            tb_path = os.path.join(tmpdir, "tb.v")
            with open(tb_path, "w", encoding="utf-8") as f:
                f.write(tb)
            files.append(tb_path)

        exe_path = os.path.join(tmpdir, "sim.vvp")
        # 编译：timeout 参数原先只保护 vvp，编译阶段固定 60 秒且不随参数变化；
        # 这里改为同样受 timeout 控制（上限另设 120 秒，编译不该比仿真还久）。
        compile_timeout = max(10, min(int(timeout or 60), 120))
        try:
            cp = subprocess.run([iverilog, "-g2012", "-o", exe_path] + files,
                                capture_output=True, text=True, timeout=compile_timeout,
                                encoding="utf-8", errors="replace")
        except subprocess.TimeoutExpired:
            return {"ok": False, "result": {"编译通过": False, "编译错误": f"编译超时（{compile_timeout}s）"}}
        if cp.returncode != 0:
            return {"ok": False, "result": {
                "编译通过": False,
                "编译错误": (cp.stderr or cp.stdout).strip()[:2000],
                "说明": "Verilog 编译失败，请修正语法后重新申请",
            }}
        # 仿真
        try:
            sp = subprocess.run([vvp, exe_path], capture_output=True,
                                text=True, timeout=timeout, cwd=tmpdir,
                                encoding="utf-8", errors="replace")
        except subprocess.TimeoutExpired:
            return {"ok": False, "result": {
                "编译通过": True,
                "仿真输出": "",
                "错误": f"仿真运行超时（{timeout}s），检查 testbench 是否缺少 $finish/结束条件",
            }}
        return {"ok": sp.returncode == 0, "result": _with_xdz_hint({
            "编译通过": True,
            "仿真返回码": sp.returncode,
            "仿真输出": (sp.stdout or "").strip()[-3000:],
            "警告或错误": (sp.stderr or "").strip()[:1000],
            "激励文件": "有 testbench" if tb else "无 testbench（仅编译+默认运行）",
        })}


# 不定态特征：$display 打出的 x/z（如 "Q=x"、"data=xxxx"、"bin=01xz"）
_XDZ_RE = re.compile(r"[=:(,\s][xXzZ]{1,8}\b")


def _with_xdz_hint(result: dict) -> dict:
    """仿真输出含不定态时附中文定位提示。

    实测教训：testbench 里写 `reg rst = 1;` 这类声明式初始化不产生 x→1 跳变，
    异步复位 always 块永不触发，寄存器一直保持 x；必须写成 initial 块内赋值。
    """
    out = result.get("仿真输出", "")
    if out and _XDZ_RE.search(out):
        result["重要提示"] = (
            "仿真结果出现不定态 x/z，通常是寄存器没有真正复位。"
            "请检查 testbench：① 复位信号要在 initial 块内赋值（rst = 1; #3 rst = 0;），"
            "不要写 `reg rst = 1;`——声明式初始化不产生 x→1 跳变，异步复位不会触发；"
            "② 或给设计模块加同步复位/寄存器初始化。"
        )
    return result


_VERILOG_FENCE_RE = re.compile(
    r"```(?:verilog|systemverilog|sv|v)\s*\n(.*?)```", re.S | re.I)
_BARE_FENCE_RE = re.compile(r"```\s*\n(.*?)```", re.S)
# 设计/激励各自起手的特征行。设计侧 module 声明常带 #( 参数表；
# 激励侧靠 initial 块里的 $display/$finish/时钟翻转（always # 或 forever）识别。
_TB_HINT_RE = re.compile(r"\$finish|\$display|always\s+#|forever\s+#|"
                         r"\btimescale\b.*\n.*\binitial\b", re.S | re.I)


def _looks_like_tb(code: str) -> bool:
    """粗判一段 Verilog 是 testbench 还是设计。

    只看起手 module 名与特征行为：testbench 起手名多为 tb/bench/test，
    且几乎必然含 $finish/$display 或时钟翻转 —— 设计与激励的分法只要在
    "设计不带激励、激励不含 DUT 定义"这一点上够用即可，不求精确建模。
    """
    head = code[:400]
    m = re.search(r"\bmodule\s+(\w+)", head)
    if m and (re.match(r"(tb|bench|test)", m.group(1), re.I)
              or re.search(r"(?:_tb|_testbench)$", m.group(1), re.I)):
        return True
    return bool(_TB_HINT_RE.search(code))


def extract_verilog_code(answer: str) -> tuple:
    """从 Agent 回答中提取 Verilog 代码块，按设计/激励分开返回。

    支持三种形态（与 extract_python_code 同构，按平台实际输出形态收编）：
    ```verilog 围栏、无语言围栏、以及裸 module 段（平台偶发去围栏）。
    多块时按 _looks_like_tb 逐块归位；同一类有多块就按出现顺序拼接
    （顶层 DUT 与子模块分开成块是常见写法，拼回去才能一起编译）。

    Returns: (design_code, tb_code)，任一为空串表示没抽出该类内容。
    """
    blocks = _VERILOG_FENCE_RE.findall(answer)
    if not blocks:
        blocks = _BARE_FENCE_RE.findall(answer)
    if not blocks:
        # 裸 module 段回退：从每处 `module` 起截到配对 `endmodule`
        blocks = re.findall(r"(\bmodule\b.*?\bendmodule\b)", answer, re.S)
    blocks = [b.strip() for b in blocks if b and b.strip()]
    if not blocks:
        return "", ""

    # A model may show an initial module and then a corrected version in a
    # separate fenced block. Keep the last standalone definition of each
    # module; concatenating both inevitably causes duplicate-definition errors.
    # Multi-module blocks are left intact because splitting can change scope.
    standalone = []
    last = {}
    for index, block in enumerate(blocks):
        names = re.findall(r"(?m)^[ \t]*module\s+([A-Za-z_$][\w$]*)", block)
        name = names[0] if len(names) == 1 else None
        standalone.append(name)
        if name:
            last[name] = index
    blocks = [b for i, b in enumerate(blocks) if standalone[i] is None or last[standalone[i]] == i]

    design, tb = [], []
    for b in blocks:
        if not re.search(r"\bmodule\b", b):
            continue
        # Models often put both DUT and testbench in one fenced block. Split
        # only when the text between modules is whitespace, so helper code or
        # conditional compilation is not silently discarded.
        modules = list(re.finditer(r"(?ms)^[ \t]*module\b.*?^[ \t]*endmodule\b[^\n]*", b))
        if len(modules) > 1 and all(not b[a.end():z.start()].strip() for a, z in zip(modules, modules[1:])):
            pieces = [m.group(0).strip() for m in modules]
            kinds = [_looks_like_tb(piece) for piece in pieces]
            prefix, suffix = b[:modules[0].start()], b[modules[-1].end():]
            if any(kinds) and not all(kinds) and not suffix.strip():
                for piece, is_tb in zip(pieces, kinds):
                    (tb if is_tb else design).append(prefix + piece)
                continue
        (tb if _looks_like_tb(b) else design).append(b)
    return "\n\n".join(design), "\n\n".join(tb)


# ═══════════════════════════════════════════════════════════════
#  综合检查（Yosys）—— 把"可综合"从模型自称变成工具实测
# ═══════════════════════════════════════════════════════════════
#
# 仿真通过 ≠ 可综合：iverilog 对锁存器、多驱动、组合环路、`initial`/`#延时` 一律照跑不误。
# 这里用 Yosys 通用综合（synth，不绑定具体器件）并读统计：
#   · 出现 $_DLATCH_* / $dlatch → 有锁存器（组合块没给全分支赋值）
#   · 出现 "multiple conflicting drivers" / "Found logic loop" → 多驱动 / 组合环
#   · 读入阶段就报错 → 语法不在可综合子集内
# 只做结构性体检，不给 LUT/频率承诺——通用库的单元数不等于任何一款 FPGA 的资源占用。
#
# Yosys 来源（按序探测）：PATH 上的 yosys → pip 安装的 yowasp-yosys（纯 Python 包装，
# 无需系统安装；首次运行会解压，约十秒）。

_YOSYS_CMD_CACHE = []


def _yosys_command():
    """返回可执行的 yosys 命令前缀列表；都没有返回 None。"""
    if _YOSYS_CMD_CACHE:
        return _YOSYS_CMD_CACHE[0]
    cmd = None
    exe = _find_tool("yosys.exe") or _find_tool("yosys")
    if exe:
        cmd = [exe]
    else:
        try:
            import yowasp_yosys  # noqa: F401
            import sys as _sys
            cmd = [_sys.executable, "-c",
                   "import sys; from yowasp_yosys import run_yosys; sys.exit(run_yosys(sys.argv[1:]))"]
        except ImportError:
            cmd = None
    _YOSYS_CMD_CACHE.append(cmd)
    return cmd


_LATCH_RE = re.compile(r"\$_?(?:DLATCH|ALDFF|DLATCHSR)\w*|\$dlatch\w*", re.I)
# stat 单元行：`        2   $_DFF_PN0_`（缩进 + 数量 + 空白 + 单元名）。
# 总数行：`        2 cells`。纯组合设计在新版 Yosys 里可能没有 "Printing statistics" 段，
# 解析不到就如实留空，不拿 0 冒充"没有单元"。
_CELL_LINE_RE = re.compile(r"^\s+(\d+)\s+(\$\S+)\s*$", re.M)
_NUM_CELLS_RE = re.compile(r"^\s+(\d+)\s+cells\s*$", re.M)
# 只认 Yosys 真正的"发现问题"措辞。注意 "No latch inferred for signal ..." 是 proc 在说
# "没有锁存器"，绝不能当告警；锁存器本身以综合后的 $_DLATCH_* 单元为准（见 _LATCH_RE）。
_SYNTH_ISSUE_RE = re.compile(
    r"multiple conflicting drivers|Found logic loop|has no driver|"
    r"(?<!No )latch inferred for signal|Replacing memory", re.I)


def _top_module(design: str):
    names = re.findall(r"\bmodule\s+(\w+)", design)
    return names[0] if names else None


@tool(
    "synth_verilog",
    "用 Yosys 对设计代码做通用综合体检：检查是否可综合、有无锁存器/多驱动/组合环路，返回单元统计。"
    "只传设计代码，不要包含 testbench",
    {"verilog_code": "设计代码（不含 testbench；多个模块可一起给）",
     "top": "顶层模块名，可选，默认取第一个 module"},
)
def synth_verilog(verilog_code: str, top: str = ""):
    cmd = _yosys_command()
    if not cmd:
        return {"ok": False, "result": {
            "错误": "本机未安装 Yosys",
            "安装方法": "pip install yowasp-yosys（无需系统安装），或安装 OSS CAD Suite",
        }}
    design = str(verilog_code or "").strip()
    if not design:
        return {"ok": False, "result": "设计代码为空"}
    top = (top or _top_module(design) or "").strip()
    if not top:
        return {"ok": False, "result": "找不到 module 声明"}

    with tempfile.TemporaryDirectory(prefix="hw_syn_") as tmpdir:
        src = os.path.join(tmpdir, "design.v")
        with open(src, "w", encoding="utf-8") as f:
            f.write(design)
        script = f"read_verilog -sv design.v; hierarchy -check -top {top}; proc; synth -top {top}; check -assert; stat"
        # 用 -l 写日志文件、再读文件，不读 stdout：yowasp-yosys 经管道时 stdout 会在 ABC 之后
        # 被截断（实测 2026-10-23：returncode=0 但 "Printing statistics" 段整个丢失，
        # 同一次运行的 -l 日志是完整的）。读 stdout 会把"有触发器的设计"误判成"0 个单元"。
        # -l 用相对路径（cwd 即 tmpdir）：yowasp 的 WASM 运行时打不开带反斜杠的 Windows 绝对路径
        logfile = os.path.join(tmpdir, "yosys.log")
        try:
            cp = subprocess.run(cmd + ["-l", "yosys.log", "-p", script], capture_output=True, text=True,
                                timeout=120, cwd=tmpdir, encoding="utf-8", errors="replace")
        except subprocess.TimeoutExpired:
            return {"ok": False, "result": {"综合完成": False, "错误": "Yosys 超时（120s）"}}

        logtext = ""
        if os.path.exists(logfile):
            with open(logfile, encoding="utf-8", errors="replace") as f:
                logtext = f.read()
        out = logtext + "\n" + (cp.stdout or "") + "\n" + (cp.stderr or "")
        if cp.returncode != 0:
            errs = [ln.strip() for ln in out.splitlines()
                    if re.search(r"ERROR|error:", ln)][:6]
            return {"ok": False, "result": {
                "综合完成": False,
                "错误": errs or [out.strip()[-400:]],
                "说明": "读入或检查阶段失败：语法超出可综合子集、层次/端口不匹配，或存在多驱动/组合环路",
            }}

        # 只取最后一个 stat 块（synth 里会多次打印）；没有 stat 段时单元数留 None
        tail = out[out.rfind("Printing statistics"):] if "Printing statistics" in out else ""
        cells = {m.group(2): int(m.group(1)) for m in _CELL_LINE_RE.finditer(tail)}
        latches = {k: v for k, v in cells.items() if _LATCH_RE.search(k)}
        # "Replacing memory" 只是 Yosys 把小数组转成寄存器堆的提示，不是缺陷：并入说明，不算告警
        issues = sorted({m.group(0) for m in _SYNTH_ISSUE_RE.finditer(out)} - {"Replacing memory"})
        mt = _NUM_CELLS_RE.search(tail)
        total = int(mt.group(1)) if mt else (sum(cells.values()) if cells else None)
        ffs = sum(v for k, v in cells.items() if "DFF" in k.upper())
        res = {
            "综合完成": True, "顶层": top, "单元总数": total, "触发器数": ffs,
            "锁存器": latches or "无", "告警": issues or "无",
            "单元明细": dict(sorted(cells.items(), key=lambda kv: -kv[1])[:12]),
            "基准": "Yosys 通用综合 (synth)，非具体器件；单元数不是 FPGA LUT 数",
        }
        if total is None:
            res["注"] = "Yosys 未输出单元统计（纯组合逻辑或 stat 段缺失），单元数未知"
        bad = bool(latches) or bool(issues)
        if bad:
            res["说明"] = "检出锁存器或驱动问题：组合块请给全分支赋值并带 default，每个信号只在一处被赋值"
        return {"ok": not bad, "result": res}
