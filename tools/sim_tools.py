# -*- coding: utf-8 -*-
"""
仿真执行工具 —— 真实运行 Python 仿真代码并回收结果与图表

核心执行函数 execute_python_code 从 core/pipeline.py 的 _execute_sim_code
抽出，工具层与流水线共用同一套安全执行逻辑：
- 独立临时目录运行，注入中文字体与 Agg 后端设置（防窗口阻塞，已知教训）
- 超时强杀（默认 90 秒，上限 300 秒，可用环境变量 SIM_MAX_TIMEOUT 调整；超时保留已打印的输出）
- savefig 自动重定向到临时目录，PNG 以 base64 回收
"""
import base64
import glob
import os
import re
import subprocess
import sys
import tempfile
import textwrap
import threading

from tools.registry import tool

# 单次执行的超时上限（秒）。原为 180：实测空间耦合 LDPC 的密度进化（ε=0.46、L=1000、w=3
# 需 3658 次迭代，临界慢化）一次就要数分钟，180 秒让阈值扫描被迫缩规模，进而把阈值
# 系统性低估（w=2：预算不足 0.4771，预算充足 0.4875）。放宽到 5 分钟。
# 可用环境变量 SIM_MAX_TIMEOUT 覆盖。
MAX_TIMEOUT = int(os.environ.get("SIM_MAX_TIMEOUT", "300"))
DEFAULT_TIMEOUT = 90


def _run_with_partial_output(cmd, timeout, env, cwd):
    """跑子进程；超时则杀掉，但**保留超时前已打印的 stdout**。

    subprocess.run(timeout=...) 超时会抛异常且丢掉已捕获的输出——sim 跑了 100 秒、已打印
    好几个 w 的阈值，到 120 秒被杀，这些数字全部丢失，流水线只看到“执行超时”四个字。
    这里改用 Popen + 读线程：超时 kill 后把已收集的输出一并返回。
    Returns: (returncode | None, stdout, stderr, timed_out)
    """
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, encoding="utf-8", errors="replace", env=env, cwd=cwd)
    out_buf, err_buf = [], []

    def pump(stream, buf):
        for line in iter(stream.readline, ""):
            buf.append(line)

    threads = [threading.Thread(target=pump, args=(proc.stdout, out_buf), daemon=True),
               threading.Thread(target=pump, args=(proc.stderr, err_buf), daemon=True)]
    for t in threads:
        t.start()
    timed_out = False
    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        proc.kill()
        proc.wait()
    for t in threads:
        t.join(timeout=3)
    return (None if timed_out else proc.returncode), "".join(out_buf), "".join(err_buf), timed_out


def execute_python_code(code: str, timeout: int = DEFAULT_TIMEOUT):
    """在临时目录执行 Python 代码。

    Returns:
        {"ok": bool, "stdout": str, "stderr": str, "images": [base64...], "timed_out": bool}
        超时时 ok=False，但 stdout 仍是超时前已打印的内容，图表也照常回收。
    """
    timeout = max(10, min(int(timeout or DEFAULT_TIMEOUT), MAX_TIMEOUT))
    with tempfile.TemporaryDirectory(prefix="tool_sim_") as tmpdir:
        script_path = os.path.join(tmpdir, "script.py")

        preamble = (
            "import matplotlib\n"
            "matplotlib.use('Agg')\n"
            "import matplotlib.pyplot as plt\n"
            "plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei']\n"
            "plt.rcParams['axes.unicode_minus'] = False\n"
            f"_output_dir = r'{tmpdir}'\n"
            "import os\n"
            "def _figure_output_path(name):\n"
            "    name = os.path.basename(str(name).replace('\\\\', '/'))\n"
            "    return os.path.join(_output_dir, name or 'figure.png')\n"
        )
        # Literal savefig paths from generated code may use another OS's absolute
        # directory. Collect the filename inside this execution's temp folder.
        code_fixed = re.sub(
            r"savefig\(['\"]([^'\"]+)['\"]",
            r"savefig(_figure_output_path(r'\1')",
            code)

        with open(script_path, "w", encoding="utf-8") as f:
            f.write(preamble + code_fixed)

        env = os.environ.copy()
        env["MPLBACKEND"] = "Agg"
        # 编码必须显式指定 UTF-8：中文 Windows 上 text=True 会按系统默认 GBK 解码，
        # 而模型生成的 print("误码率…") 是 UTF-8 —— 解码失败会让 reader 线程抛
        # UnicodeDecodeError，stdout 静默变成空字符串，仿真结果看似"没输出"。
        env["PYTHONIOENCODING"] = "utf-8"
        try:
            rc, out_s, err_s, timed_out = _run_with_partial_output(
                [sys.executable, script_path], timeout, env, tmpdir)
        except Exception as e:
            return {"ok": False, "stdout": "", "images": [], "stderr": str(e), "timed_out": False}

        images = []
        for png in sorted(glob.glob(os.path.join(tmpdir, "*.png"))):
            with open(png, "rb") as f:
                images.append(base64.b64encode(f.read()).decode("ascii"))

        stdout = (out_s or "").strip()
        stderr = (err_s or "").strip()[-1500:]
        if timed_out:
            stderr = (f"执行超时（{timeout}秒），进程已终止。超时前已打印的输出（{len(stdout)} 字符）"
                      f"和已保存的图表（{len(images)} 张）已保留；请减小仿真规模，或分批运行"
                      f"（例如一次只跑一个 w），并在每个结果算完后立即 print(..., flush=True)。"
                      + (("\n" + stderr) if stderr else ""))
        return {
            "ok": (not timed_out) and rc == 0,
            "stdout": stdout[-3000:],           # 截断防爆 token
            "stderr": stderr,
            "images": images,
            "图表数": len(images),
            "timed_out": timed_out,
        }


@tool(
    "run_python",
    "真实执行一段 Python 仿真/数值计算代码，返回标准输出与生成的图表数量（代码必须自行 print 关键数值结果）",
    {"code": "完整可运行的 Python 代码，多行用 \\n 分隔；出图请 plt.savefig('xxx.png')，不要 plt.show()",
     "timeout": "超时秒数，30~300，默认 90。长计算（阈值扫描等）请设 300，并分批运行、每个结果算完立即 print(..., flush=True)"},
)
def run_python(code: str, timeout: int = DEFAULT_TIMEOUT):
    code = str(code or "").strip()
    if not code:
        return {"ok": False, "result": "代码为空"}
    # 容错：模型偶尔无视禁围栏规则带 ```python 标记，剥掉
    code = re.sub(r"^```(?:python)?\s*|\s*```$", "", code, flags=re.M)
    out = execute_python_code(code, timeout=timeout)
    from core.execution import record_evidence
    record_evidence("simulation", {"tool": "run_python", "code": code, "output": out})
    # 图表 base64 体积大，不回传给模型，只报数量与文件名（报告嵌入走流水线原有通道）
    result = {
        "执行成功": out["ok"],
        "标准输出": out["stdout"],
    }
    if out.get("timed_out"):
        result["超时"] = "是（上面的“标准输出”是超时前已打印的部分结果，可直接引用，但要注明未跑完）"
    if out["images"]:
        result["生成图表"] = f"{out['图表数']} 张 PNG（已回收进报告，无需在回答中重复）"
    if not out["ok"]:
        result["错误信息"] = out["stderr"]
    return {"ok": out["ok"], "result": result}


def extract_python_code(answer: str) -> list:
    """从 Agent 回答中提取 Python 代码块（供流水线复用）。

    支持四种形态：```python 围栏、无语言围栏、【代码】章节 4 空格缩进纯文本
    （平台禁围栏后 sim_agent 的常见输出形态）、import 行起手的裸代码回退
    （2026-09-02 交付包实测教训：平台输出 4 空格缩进裸代码无围栏无章节标记）。
    """
    blocks = re.findall(r"```python\s*\n(.*?)```", answer, re.S)
    if not blocks:
        blocks = re.findall(r"```\s*\n(.*?)```", answer, re.S)
    if not blocks:
        m_section = re.search(
            r"【代码】\s*\n((?:[ \t]*\n|    .+\n?)+)", answer, re.M)
        if m_section:
            dedented = []
            for ln in m_section.group(1).splitlines():
                if ln.startswith("    "):
                    dedented.append(ln[4:])
                elif ln.strip() == "":
                    dedented.append("")
            if dedented:
                blocks = ["\n".join(dedented)]
    if not blocks:
        # 裸代码回退：从第一行 import/from 起，截到下一个【章节】标记前；
        # 用 textwrap.dedent 统一缩进（首行与其余行缩进不一致时直接 strip 会 IndentationError）
        lines = answer.splitlines()
        start = next((i for i, ln in enumerate(lines)
                      if re.match(r"^\s*(import|from)\s+\w+", ln)), None)
        if start is not None:
            code_lines = []
            for ln in lines[start:]:
                if re.match(r"^【", ln.strip()):
                    break
                code_lines.append(ln)
            code = textwrap.dedent("\n".join(code_lines)).strip()
            if code:
                blocks = [code]
    return blocks
