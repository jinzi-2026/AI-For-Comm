# -*- coding: utf-8 -*-
"""hw 终答“自称仿真结果”的核验与机械改写。

问题（2026-10-23 实测）：hw_agent 先用 run_verilog 跑过一版代码（ok=True、RESULT: PASS），
终答阶段又重写了代码，却仍“逐字引用”第一版的仿真输出，并自称“一致”。终答里的
design 实际编译不过（第 22 行复制拼接语法错误）。模型自评不可信。

做法：不让模型“引用”，由系统在 hw 终答末尾附上**对终答代码本身**的真实验证记录：
  · 用与流水线相同的 extract_verilog_code 抽出终答里的设计/激励
  · 真编译真仿真（+ Yosys 综合体检），把结果写成一段带标记的“系统核验”
  · 若终答里模型自述了“通过”，而核验显示编译失败/仿真未过，则在核验段显式标注“与自述不符”
这样下游（流水线判定、报告、校验 agent）看到的是工具说的话，而不是模型说的话。
"""
import re

from core.logger import log

_CLAIM_PASS_RE = re.compile(r"RESULT:\s*PASS|编译通过\W{0,6}(?:true|是|通过)|仿真通过", re.I)
VERIFY_MARK = "〔系统核验〕"


def _conclusion(sim_out: dict) -> dict:
    res = sim_out.get("result") if isinstance(sim_out.get("result"), dict) else {}
    text = str(res.get("仿真输出") or "")
    m = re.search(r"RESULT:\s*(PASS|FAIL[^\n]*)", text, re.I)
    return {
        "tool_ok": "编译通过" in res or "仿真输出" in res,
        "compile_ok": bool(res.get("编译通过")),
        "result_line": m.group(0).strip() if m else None,
        "errors": str(res.get("编译错误") or res.get("错误") or "")[:300],
        "tail": text[-500:],
    }


def verify_hw_answer(answer: str, run_verilog, synth_verilog, extract_verilog_code) -> str:
    """返回追加了“系统核验”段的终答；没有可核验的代码时原样返回。"""
    if not answer or VERIFY_MARK in answer:
        return answer
    design, tb = extract_verilog_code(answer)
    if not design:
        return answer

    sim = run_verilog(design, tb, timeout=60)
    c = _conclusion(sim)
    from core.evidence import check_hw_sim
    judgement = check_hw_sim(answer, sim) or {}
    lines = [VERIFY_MARK + " 以下由系统对**上面终答里的代码本身**重新编译仿真得到，以此为准，"
             "与前文自述冲突时以本段为准："]

    if not c["tool_ok"]:
        lines.append("- 仿真器不可用或未执行，无法核验。")
    elif not c["compile_ok"]:
        lines.append(f"- 编译：**失败**。{c['errors']}")
    else:
        lines.append("- 编译：通过。")
        if not tb.strip():
            lines.append("- 仿真：终答里没有 testbench，功能未验证。")
        elif c["result_line"]:
            lines.append(f"- 仿真结论行：`{c['result_line']}`")
        elif judgement.get("ok"):
            lines.append("- 仿真：基准测试输出表明通过。")
        else:
            lines.append("- 仿真：已运行，但输出里没有 `RESULT:` 结论行，功能无法判定。")

    if c["compile_ok"]:
        try:
            syn = synth_verilog(design)
            r = syn.get("result") if isinstance(syn.get("result"), dict) else {}
            if r.get("综合完成"):
                bad = isinstance(r.get("锁存器"), dict) or r.get("告警") not in (None, "无")
                lines.append("- 综合体检（Yosys 通用库，非器件资源）："
                             + (f"**检出问题** 锁存器={r.get('锁存器')} 告警={r.get('告警')}" if bad
                                else f"通过，触发器 {r.get('触发器数')}、无锁存器。"))
            else:
                lines.append(f"- 综合体检：失败 {str(r.get('错误') or syn.get('result'))[:160]}")
        except Exception as e:  # noqa: BLE001
            lines.append(f"- 综合体检：未执行（{str(e)[:80]}）")

    verified_pass = bool(judgement.get("ok"))
    if c["compile_ok"] and tb.strip() and not verified_pass:
        lines.append("- 系统判定：未通过或无法判定。" + str(judgement.get("summary", "")))
    claimed_pass = bool(_CLAIM_PASS_RE.search(answer))
    if claimed_pass and not verified_pass:
        lines.append("- **⚠ 与终答自述不符**：终答声称编译/仿真通过，但对终答代码的核验未通过。"
                     "自述的仿真输出可能来自更早的版本。")
        log.warning("hw.claim_mismatch", compile_ok=c["compile_ok"], result=c["result_line"])
    return answer.rstrip() + "\n\n" + "\n".join(lines) + "\n"
