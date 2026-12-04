# -*- coding: utf-8 -*-
"""
科研任务流水线 —— 多智能体协作完成一次完整调研

双模式架构中的"科研任务"模式（快问快答见 main.py 关键词路由）。流程：
  1. plan       问题拆解     —— 规划者 Agent 把课题拆成若干带专家归属的子问题(JSON)
  2. literature 文献调研     —— lit_review_agent 公网检索 + 平台KB 综述
  3. experts    并行领域专家 —— 子问题按 expert 字段分发给 math/comm/hw/sim（线程池并发）
  4. verify     综合校验     —— verify_agent 核对交叉一致性，给出【通过】/【需修正】
  5. compile    报告统稿     —— report_agent 分段统稿：每位专家各 1 次分节统稿（保留其完整论证）
                                + 1 次全局统稿（摘要/背景/交叉/结论），本地合并；失败降级为机械拼装
  6. report     HTML + LaTeX —— core/report 渲染高审美 HTML，core/report_latex 另出一份
                                .tex 并编译成 PDF（公式交给 TeX 引擎排版，不经网页降级链）

星型拓扑：各步产物全部经本类内存聚合，Agent 两两之间不直接对话，天然避免消息环；
主干 LLM 调用固定 ≤ 6 次（每对节点 ≤3 轮）；各 Agent 的回答若申请工具，
由 core.tool_driver 额外最多 2 轮本地回环（不新增 Agent 间消息，不破防循环约束）。
"""
import contextvars
import copy
import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from core.execution import check_control, record_evidence, before_tool, request_review
from core.agent_node import is_retryable_error
from core.evidence import (adjudicate_claims, attach_synth_check, check_hw_sim,
                           check_sim_vs_capacity,
                           check_sim_vs_theory, claims_by_expert, extract_claims,
                           failing_claims, render_claims, render_hw_check,
                           render_sim_check)
from core.hw_verify import verify_hw_answer
from core.textutil import clip_head_tail, missing_values, required_values
from core.logger import log
from core.report import generate_research_report, restore_latex_ctrl
from core.report_latex import generate_latex_report
from core.tool_driver import ask_with_tools
from tools import label as tool_label
from tools.hw_tools import extract_verilog_code, run_verilog, synth_verilog
from tools.registry import execute as tool_execute

# 通用兜底后缀：防网关通道"终答只剩收尾语"（2026-08-27 sim_agent 教训，对所有 LLM 调用生效）
FULL_ANSWER_SUFFIX = (
    "\n\n注意：请把完整回答内容直接写在你本次最终答复的正文中一次性输出，"
    "不要只给摘要，也不要说\"见上方输出\"。"
)

# 子问题 expert 字段 → Agent 注册表键名
EXPERT_AGENTS = {
    "math": "math_agent",
    "comm": "comm_agent",
    "hw":   "hw_agent",
    "sim":  "sim_agent",
}

# 规划者候选顺序（comm 是通信通才，优先做拆解；不可用则逐个回退）
PLANNER_CANDIDATES = ["comm_agent", "math_agent"]

MAX_ANGLES = 5  # 子问题上限，防止 token 爆炸
SIM_ACCEPT_TIMEOUT = 300  # 流水线对 sim 终稿代码的验收执行上限（秒），与 run_python 工具上限一致
MIN_ANGLES = 3          # 子问题下限：少于这个数就重新拆解/本地回填
MIN_EXPERT_TYPES = 3    # 至少覆盖几类专家，避免报告只有一两位专家在论证
MAX_CORRECTION_ROUNDS = 2  # 闭环修正最大轮次（验证不通过→修正→重新校验）

# verify 载荷截断上限（字符）。平台网关对单次流式请求的正文长度有隐性上限：
# 实测 5291 字符 10/10 通过，10040 字符必挂 180 秒流式推送超时。
# 生产日志里专家回答中位数 1248、最大 6362，按 1500 截断时五位专家合计
# 均值 7754、最坏 10300——正落在失败带上。收到 600 后均值 5239、最坏 5800。
VERIFY_EXPERT_CAP = 600        # 每位专家回答的截断上限（OpenTrek 平台网关）
VERIFY_LITERATURE_CAP = 800    # 文献综述截断上限（OpenTrek 平台网关）
VERIFY_EXPERT_CAP_RETRY = 400  # 首次超时后收紧重试用的上限
VERIFY_RETRY_BACKOFF = 8       # 两次校验尝试之间的等待秒数，避开平台的瞬时拥塞
# 直连 LLM（provider=openai/anthropic）没有平台网关的 ~1 万字符隐性限制，600 字上限
# 只会让校验员读不到专家长答复末尾的最终结论（实测 sim 20633 字、校验只看到 3%）。
# 直连时放宽；保头保尾（clip_head_tail），所以即便超限也能看到末尾的最终表。
VERIFY_EXPERT_CAP_DIRECT = 3500
VERIFY_LITERATURE_CAP_DIRECT = 1500

# 专家覆盖不足时的本地回填子问题（与各专家职责严格对应，不引入课题外信息）
_EXPERT_BACKFILL = {
    "math": "给出本课题涉及的关键公式推导、适用条件与量级估算（含单位换算）。",
    "comm": "相关 3GPP 规范对本课题涉及的特性是如何规定的？写明规范编号、版本与关键条款。",
    "hw": "本方案的硬件实现（FPGA/ASIC）复杂度、资源开销与时序瓶颈在哪里？",
    "sim": "用蒙特卡洛仿真对上述理论结论做数值验证，并给出与理论曲线的偏差分析。",
}

# ── 统稿预算（2026-09-02 内容量恢复：单次大输入统稿改为"分段统稿"）──
# 旧方案把全部材料塞进一次调用并压到 1200 字/专家 + 输出 ≤1900 字，代价是
# math/comm 的推导与条款论证在报告正文里几乎不剩东西；现改为每次调用只装
# 一位专家的完整论证，单次输入输出都很小，既不再撞平台 180 秒硬超时，
# 又能把字段字数恢复到 prompts/report_system.md 的规定量级。
DIGEST_ANSWER_LIMIT = 6000    # 单专家原文送入分节统稿的字符上限
DIGEST_CONTENT_BUDGET = "600~800 字"  # 分节统稿正文的目标字数
GLOBAL_LIT_LIMIT = 1800       # 全局统稿里文献综述的字符上限
GLOBAL_VERDICT_LIMIT = 900    # 全局统稿里校验意见的字符上限
GLOBAL_PREVIEW_LIMIT = 260    # 全局统稿里每位专家论证摘要的预览字符数
COMPILE_ATTEMPTS = 3          # 每个统稿子任务（分节/全局）的尝试次数
                              # 定为 3 的依据：平台侧 LLM 的单次抽样失败率约 60%
                              # （「无规划任务结果」，实测首次成功率 25%），而统稿失败
                              # 的代价只是回落到 _digest_fallback 原文直录（内容一字不丢，
                              # 见该函数的 degraded 标记）——多两次尝试只花时间，不丢内容。
COMPILE_DIGEST_MAX = 5        # 核心发现条目上限

_PLANNER_PROMPT = (
    "你是科研规划专家。请把下面的研究课题拆解成 3~{max_n} 个关键子问题，"
    "并要求：子问题总数不得少于 3 个，且必须覆盖至少 3 类不同的领域专家，"
    "同一类专家最多负责 1 个子问题。\n"
    "每个子问题标注最适合解答的领域专家，expert 只能取: math(信息论/数学推导), "
    "comm(3GPP 协议/标准化/组网), hw(FPGA/硬件实现), sim(蒙特卡洛仿真/数值验证)。\n"
    "拆解时请优先保证四类视角齐备：原理推导、规范依据、硬件落地、数值验证。\n\n"
    "课题：{topic}\n\n"
    "严格按以下 JSON 格式输出，不要有任何其他文字：\n"
    '{{"topic": "<课题名>",\n'
    ' "angles": [{{"question": "<子问题1>", "expert": "comm"}}, '
    '{{"question": "<子问题2>", "expert": "sim"}}, '
    '{{"question": "<子问题3>", "expert": "hw"}}]}}'
)

# 拆解不合格时的补正指令（同一次会话内重问一遍，比直接本地造题质量好）
_PLANNER_RETRY_HINT = (
    "你上一次的拆解不合格：子问题少于 3 个，或全部集中在同一类专家身上。\n"
    "请重新拆解，硬要求：3~{max_n} 个子问题、至少 3 个不同的 expert 取值、"
    "每个 expert 最多出现一次，且必须覆盖原理推导/规范依据/硬件落地/数值验证"
    "中的至少三类。仍按原 JSON 格式输出，不要任何其他文字。"
)


def _report_full_answer_suffix() -> str:
    """report_agent 的"一次性交付完整 JSON"指令：优先用 config.json 里的
    个性化措辞（已针对统稿场景写明"唯一交付物是 JSON"），缺省回退通用后缀。"""
    from core.config import AGENTS
    return AGENTS.get("report_agent", {}).get("requireFullAnswer", FULL_ANSWER_SUFFIX)


_REVIEW_NOTE_MARKER = "\n\n【人工注记（不改变科学校验结论）】\n"


def _append_review_note(text, note):
    """标明人工意见来源；审核重放时同一注记不重复追加。"""
    text = text or ""
    for part in str(note).split(_REVIEW_NOTE_MARKER):
        if part and part not in text.split(_REVIEW_NOTE_MARKER)[1:]:
            text += _REVIEW_NOTE_MARKER + part
    return text


def _run_simulation(tool, fn, *args, **kwargs):
    """验收/返工均留存原始工具输出，包含失败、超时和部分结果。"""
    check_control()
    payload = {"tool": tool, "args": args, "kwargs": kwargs}
    before_tool(tool, {"args": args, "kwargs": kwargs}, "pipeline")
    try:
        output = fn(*args, **kwargs)
    except Exception as err:
        record_evidence("simulation", {**payload, "error": str(err),
                                       "error_type": type(err).__name__})
        raise
    record_evidence("simulation", {**payload, "output": output})
    check_control()
    return output


class ResearchPipeline:
    """科研任务流水线编排器（星型拓扑中枢）"""

    def __init__(self, orch, agents: dict):
        """
        orch:   core.orchestrator.Orchestrator 实例（复用其消息路由能力）
        agents: 全量 Agent 字典 {"name": AgentNode}
        """
        self.orch = orch
        self.agents = agents
        self.lit = agents.get("lit_review_agent")
        self.steps = []  # 消息协议轨迹：(step, sender, receiver, type, chars)
        self._last_claims = []  # 最近一次校验经本地工具复算后的条目，供报告渲染
        self._verify_degraded = False  # 校验环节是否因平台不可用被整体跳过

    # ═══════════════════════════════════════════════════
    #  主入口
    # ═══════════════════════════════════════════════════

    def run(self, topic: str, use_web: bool = True, make_report: bool = True,
            on_progress=None, make_latex: bool = False, *, checkpoint=None,
            on_checkpoint=None, on_review=None) -> dict:
        """恢复时仅跳过已完成阶段；审批重放去重由运行层负责。"""
        check_control()
        t0 = time.time()
        saved = copy.deepcopy(checkpoint or {})
        completed = saved.get("stage", 0)
        if type(completed) is not int or not 0 <= completed <= 6:
            raise ValueError("checkpoint.stage must be an integer from 0 to 6")
        previous_elapsed = float(saved.get("elapsed", 0))
        self.steps = saved.get("steps", [])
        self._last_claims = saved.get("claims", []) if completed >= 4 else []
        self._verify_degraded = bool(saved.get("verify_degraded", False)) if completed >= 4 else False
        plan = saved.get("plan") if completed >= 1 else None
        literature = saved.get("literature", "") if completed >= 2 else ""
        experts = saved.get("experts", []) if completed >= 3 else []
        verdict = saved.get("verdict", "") if completed >= 4 else ""
        draft = saved.get("draft") if completed >= 5 else None
        report_path = saved.get("report_path", "") if completed >= 6 else ""
        tex_path = saved.get("tex_path", "") if completed >= 6 else ""
        pdf_path = saved.get("pdf_path", "") if completed >= 6 else ""
        log.info("pipeline.start", topic=topic[:80], stage=completed)

        def _elapsed():
            return previous_elapsed + time.time() - t0

        def _save(stage=None):
            nonlocal completed
            check_control()
            if stage is not None:
                completed = stage
            if on_checkpoint:
                # 深拷贝隔离回调持有的快照，后续返工/审核不能改写历史检查点。
                on_checkpoint(copy.deepcopy({
                    "stage": completed, "plan": plan, "literature": literature,
                    "experts": experts, "verdict": verdict,
                    "verify_degraded": self._verify_degraded,
                    "claims": self._last_claims, "draft": draft,
                    "report_path": report_path, "tex_path": tex_path,
                    "pdf_path": pdf_path, "steps": self.steps, "elapsed": _elapsed(),
                }))
            check_control()

        def _review(kind, payload):
            check_control()
            response = on_review(kind, copy.deepcopy(payload)) if on_review else None
            check_control()
            return response if isinstance(response, dict) else {}

        def _call(fn, *args, **kwargs):
            check_control()
            result = fn(*args, **kwargs)
            check_control()
            return result

        def _notify(sid, name, status, detail=""):
            # 控制检查必须在 UI 回调的容错边界外，取消不能当成通知失败吞掉。
            check_control()
            if on_progress:
                try:
                    on_progress(sid, name, status, detail)
                except Exception:
                    pass
            check_control()

        # 1. 问题拆解（已完成的审核也重放，运行层负责去重）
        if completed < 1:
            _notify(1, "问题拆解", "start")
            plan = _call(self._plan, topic)
            print(f"\n[1/6] 问题拆解 → {len(plan['angles'])} 个子问题（规划者: {plan['planner']}）")
            _save(1)
            _notify(1, "问题拆解", "done", f"{len(plan['angles'])} 个子问题")
        revision = _review("plan", plan)
        if isinstance(revision.get("plan"), dict):
            plan = copy.deepcopy(revision["plan"])
            _save()
        questions = [a["question"] for a in plan["angles"]]

        # 2. 文献调研（lit_agent 缺席时降级为无综述继续）
        if completed < 2:
            _notify(2, "文献调研", "start")
            if self.lit:
                print("[2/6] 文献调研中…（lit_review_agent，公网+平台KB，约 1~2 分钟）")
                try:
                    literature = _call(self.lit.survey_with_angles,
                                       plan["topic"], questions, use_web=use_web)
                    self._record("literature", "lit_review_agent", "orchestrator", "summary", literature)
                except Exception as e:
                    log.error("pipeline.literature.failed", error=str(e))
                    literature = "(文献调研失败，已降级继续；请检查本地服务日志。)"
                    print("      [WARN] 文献调研失败，已降级继续")
            else:
                literature = "(lit_review_agent 未配置，跳过文献调研)"
                print("[2/6] 跳过文献调研（lit_review_agent 未配置）")
            _save(2)
            _notify(2, "文献调研", "done")

        # 3. 专家、仿真验收和返工是一个原子检查点，恢复时不得重跑附加验收。
        if completed < 3:
            _notify(3, "并行专家", "start")
            n_experts = sum(1 for a in plan["angles"] if self._resolve_expert(a["expert"]))
            print(f"[3/6] 并行领域专家中…（{n_experts} 个专家并行）")
            experts = _call(self._experts, plan, literature)

            # 3.5 仿真代码执行、逐点比对，保留原有容量兜底和返工逻辑。
            for e in experts:
                check_control()
                if e.get("expert") == "sim":
                    imgs, stdout = _call(self._execute_sim_code, e["answer"])
                    if imgs:
                        e["images"] = imgs
                        print(f"      仿真执行完成，生成 {len(imgs)} 张图表")
                    check = _call(check_sim_vs_theory, e["answer"], stdout)
                    if not check:
                        check = _call(check_sim_vs_capacity, e["answer"], stdout)
                    if check:
                        e["sim_check"] = check
                        log.info("pipeline.sim.check", ok=check["ok"],
                                 kind=check.get("kind", "ber"),
                                 n_points=check["n_points"], n_fail=check["n_fail"],
                                 worst=check["worst_decades"])
                        if check["ok"]:
                            print(f"      仿真↔理论逐点比对通过（{check['n_points']} 点，"
                                  f"最大偏差 {check['worst_decades']} 数量级）")
                        elif check["judged"] == 0:
                            print(f"      仿真数值点样本量不足（{check['n_skip']} 点未判），"
                                  f"已记录偏差")
                        else:
                            print(f"      [WARN] 仿真↔理论比对不合格："
                                  f"{check['n_fail']}/{check['judged']} 点超差，"
                                  f"最大 {check['worst_decades']} 数量级 → 回退 sim_agent 返工")
                            e = _call(self._rework_sim, topic, plan, e, check)
                    elif stdout.strip():
                        log.info("pipeline.sim.no_points", chars=len(stdout))

            # 3.6 RTL 编译仿真 + 综合体检 + 终稿核验。
            for e in experts:
                check_control()
                if e.get("expert") != "hw":
                    continue
                design, tb = extract_verilog_code(e.get("answer") or "")
                if not design:
                    log.info("pipeline.hw.no_code", chars=len(e.get("answer") or ""))
                    continue
                sim_out = _run_simulation("run_verilog", run_verilog, design, tb, timeout=60)
                check = _call(check_hw_sim, e.get("answer") or "", sim_out)
                if not check:
                    continue
                # 综合失败不影响主流程，但完整的失败证据必须留档。
                if check.get("compile_ok"):
                    try:
                        attach_synth_check(check, _run_simulation("synth_verilog", synth_verilog, design))
                    except Exception as err:  # noqa: BLE001
                        log.warning("pipeline.hw.synth_failed", error=str(err)[:120])
                e["hw_check"] = check
                log.info("pipeline.hw.check", ok=check["ok"],
                         compile_ok=check.get("compile_ok"),
                         judged=check.get("judged"),
                         has_tb=check.get("has_testbench"))
                res = sim_out.get("result") if isinstance(sim_out.get("result"), dict) else {}
                if res.get("仿真输出"):
                    e["仿真输出"] = res["仿真输出"]
                if check["ok"]:
                    print("      RTL 编译仿真通过（testbench 判定 PASS）")
                elif not check.get("工具可用", True):
                    print("      [WARN] 本机无 Verilog 仿真器，跳过 RTL 验证")
                elif check.get("judged") == 0:
                    print(f"      [WARN] RTL {check['summary'][:60]}…")
                else:
                    print("      [WARN] RTL 编译/仿真不合格 → 回退 hw_agent 返工")
                    e = _call(self._rework_hw, topic, plan, e, check)
                e["answer"] = _call(
                    verify_hw_answer, e.get("answer") or "",
                    lambda *a, **kw: _run_simulation("run_verilog", run_verilog, *a, **kw),
                    lambda *a, **kw: _run_simulation("synth_verilog", synth_verilog, *a, **kw),
                    extract_verilog_code)
            _save(3)
            _notify(3, "并行专家", "done", f"{len(experts)} 位专家完成")

        # 4. 综合校验（含闭环修正）
        if completed < 4:
            _notify(4, "综合校验", "start")
            if "verify_agent" in self.agents and experts:
                print("[4/6] verify_agent 综合校验中…")
                verdict = None
                self._verify_degraded = False
                for attempt in (1, 2):
                    try:
                        verdict, experts = _call(self._verify_with_correction, topic, literature, experts)
                        break
                    except Exception as e:
                        log.error("pipeline.verify.failed", attempt=attempt, error=str(e))
                        if attempt == 1:
                            print(f"      [WARN] 校验首次失败，3 秒后重试: {str(e)[:60]}")
                            _call(time.sleep, 3)
                if verdict is None:
                    print("      [WARN] 综合校验失败，降级继续")
                    verdict = "(综合校验被跳过：平台侧校验环节暂时不可用)"
                    self._verify_degraded = True
            else:
                verdict = "(verify_agent 未配置或无专家产出，跳过校验)"
                self._verify_degraded = True
                print("[4/6] 跳过综合校验")
            _save(4)
            _notify(4, "综合校验", "done")
        review = _review("verification", {
            "verdict": verdict, "experts": experts, "claims": self._last_claims,
            "verify_degraded": self._verify_degraded,
        })
        if review.get("note"):
            verdict = _append_review_note(verdict, review["note"])
            _save()
        # 评级/统稿只读科学结论，避免人工注记中的评级字样改变通过状态。
        scientific_verdict, _, verification_notes = verdict.partition(_REVIEW_NOTE_MARKER)
        if completed >= 5 and verification_notes:
            conclusion = _append_review_note(draft.get("conclusion", ""), verification_notes)
            if conclusion != draft.get("conclusion"):
                draft["conclusion"] = conclusion
                _save()

        # 5. 报告统稿（保留三次尝试和机械拼装降级）
        if completed < 5:
            _notify(5, "报告统稿", "start")
            draft = None
            if "report_agent" in self.agents:
                print("[5/6] report_agent 分段统稿中…（每位专家 1 次分节 + 1 次全局）")
                last_err = ""
                for attempt in (1, 2, 3):
                    try:
                        draft = _call(self._compile_report, plan, literature, experts, scientific_verdict)
                        if draft:
                            break
                        last_err = "统稿返回空结果"
                        log.warning("pipeline.compile.empty", attempt=attempt)
                    except Exception as e:
                        last_err = str(e)
                        log.error("pipeline.compile.failed", attempt=attempt, error=last_err)
                    if attempt < 3:
                        print(f"      [WARN] 统稿第 {attempt} 次未成功，3 秒后重试: {last_err[:60]}")
                        _call(time.sleep, 3)
                if draft:
                    findings = draft.get("findings") or []
                    avg = sum(len(f.get("content", "")) for f in findings) // len(findings) if findings else 0
                    print(f"      统稿完成：核心发现 {len(findings)} 节（平均 {avg} 字/节）、"
                          f"摘要 {len(draft.get('summary', ''))} 字")
                    compile_detail = f"{len(findings)} 节"
                else:
                    draft = _call(self._fallback_draft, plan, literature, experts, scientific_verdict)
                    print("      [WARN] 报告统稿降级为本地机械拼装")
                    compile_detail = "降级"
            else:
                print("[5/6] 跳过报告统稿（report_agent 未配置），本地机械拼装")
                draft = _call(self._fallback_draft, plan, literature, experts, scientific_verdict)
                compile_detail = "降级"
            if verification_notes:
                draft["conclusion"] = _append_review_note(draft.get("conclusion", ""), verification_notes)
            _save(5)
            _notify(5, "报告统稿", "done", compile_detail)
        review = _review("report", draft)
        if review.get("note"):
            draft["conclusion"] = _append_review_note(draft.get("conclusion", ""), review["note"])
            _save()

        # 6. HTML 与 LaTeX 同属渲染阶段；失败沿用原降级返回，但不标记为已完成。
        if completed < 6:
            _notify(6, "报告渲染", "start")
            render_ok = True
            if make_report:
                try:
                    report_path = _call(generate_research_report,
                        topic=plan["topic"], plan=plan, literature=literature,
                        experts=experts, verdict=scientific_verdict,
                        total_time=f"{_elapsed():.0f}", draft=draft,
                        steps=list(self.steps), claims=self._last_claims)
                    print(f"[6/6] 报告已生成: {report_path}")
                except Exception as e:
                    render_ok = False
                    log.error("pipeline.report.failed", error=str(e))
                    print("[6/6] [WARN] 报告生成失败，请检查本地服务日志")
                    _notify(6, "报告渲染", "error", "报告生成失败，请检查本地服务日志。")
            if make_latex:
                try:
                    tex_path = _call(generate_latex_report,
                        topic=plan["topic"], plan=plan, literature=literature,
                        experts=experts, verdict=scientific_verdict,
                        total_time=f"{_elapsed():.0f}", draft=draft,
                        steps=list(self.steps), claims=self._last_claims)
                    pdf_path = os.path.splitext(tex_path)[0] + ".pdf"
                    pdf_path = pdf_path if os.path.exists(pdf_path) else ""
                    print(f"[6/6] LaTeX 已生成: {tex_path}"
                          + (f" → {pdf_path}" if pdf_path else "（PDF 编译未通过）"))
                except Exception as e:
                    render_ok = False
                    log.error("pipeline.latex.failed", error=str(e))
                    print("[6/6] [WARN] LaTeX 报告生成失败，请检查本地服务日志")
                    _notify(6, "报告渲染", "error", "LaTeX 报告生成失败，请检查本地服务日志。")
            check_control()
            if render_ok:
                _save(6)
                _notify(6, "报告渲染", "done", report_path or tex_path or "跳过")

        check_control()
        result = {
            "topic": plan["topic"], "plan": plan, "literature": literature,
            "experts": experts, "verdict": verdict,
            "verify_degraded": self._verify_degraded, "claims": self._last_claims,
            "draft": draft, "report_path": report_path, "tex_path": tex_path,
            "pdf_path": pdf_path, "elapsed": round(_elapsed(), 1),
            "render_complete": completed == 6, "steps": list(self.steps),
        }
        log.info("pipeline.done", topic=topic[:80], elapsed=result["elapsed"],
                 experts=len(experts), passed=("通过" in scientific_verdict))
        return result

    # ═══════════════════════════════════════════════════
    #  各阶段实现
    # ═══════════════════════════════════════════════════

    def _plan(self, topic: str) -> dict:
        """步骤1：规划者 Agent 拆解课题。

        两道质量门：① 拆解结果必须 ≥MIN_ANGLES 题且覆盖 ≥MIN_EXPERT_TYPES 类专家，
        不合规则带补正指令重问一次（并换下一个候选规划者）；② 仍不合规则按缺失
        视角本地回填模板子问题，保证报告至少有三类专家在论证。
        （2026-09-02 实测教训：旧提示词只写“≤5 个”，规划者常常只拆 2 题且全给
        math/sim，导致七智能体系统实际只有两个人在论证。）
        """
        candidates = [n for n in PLANNER_CANDIDATES if n in self.agents]
        prompt_base = _PLANNER_PROMPT.format(max_n=MAX_ANGLES, topic=topic) \
                      + FULL_ANSWER_SUFFIX
        retry_prompt = (prompt_base + "\n\n" + _PLANNER_RETRY_HINT.format(max_n=MAX_ANGLES))

        angles: list = []
        planner_name = candidates[0] if candidates else "(none)"
        for cand in candidates:
            for attempt, prompt in ((1, prompt_base), (2, retry_prompt)):
                try:
                    raw = self.agents[cand].think(prompt)
                except Exception as e:
                    log.error("pipeline.plan.failed", planner=cand, error=str(e))
                    raw = ""
                parsed = self._parse_angles(raw, topic)
                if len(parsed) > len(angles):
                    angles = parsed
                if self._coverage_ok(angles):
                    planner_name = cand
                    break
                log.warning("pipeline.plan.weak_coverage", planner=cand, attempt=attempt,
                            angles=len(parsed), types=len({a["expert"] for a in parsed}))
            if self._coverage_ok(angles):
                break

        angles = self._diversify(angles)
        if not angles:
            angles = self._diversify([{"question": topic, "expert": "comm"}])
        for a in angles:
            self._record("plan", planner_name, "orchestrator", f"angle@{a['expert']}", a["question"])
        types = sorted({a["expert"] for a in angles})
        print(f"      拆解得到 {len(angles)} 个子问题，覆盖专家：{'、'.join(types)}"
              + ("" if planner_name != "(none)" else "（规划者不可用，本地回填）"))
        return {"topic": topic, "angles": angles, "planner": planner_name}

    @staticmethod
    def _coverage_ok(angles: list) -> bool:
        """拆解质量门：题数与专家类型数都达标记为合格。"""
        return (len(angles) >= MIN_ANGLES
                and len({a["expert"] for a in angles}) >= MIN_EXPERT_TYPES)

    @staticmethod
    def _diversify(angles: list) -> list:
        """按缺失视角本地回填子问题：题数未满则追加，已满则顶掉一个重复专家的多余题。"""
        out = list(angles)[:MAX_ANGLES]
        have = {a["expert"] for a in out}
        for key in ("math", "comm", "hw", "sim"):
            if key in have:
                continue
            if len(out) < MAX_ANGLES and (len(out) < MIN_ANGLES
                                          or len(have) < MIN_EXPERT_TYPES):
                out.append({"question": _EXPERT_BACKFILL[key], "expert": key})
                have.add(key)
                log.info("pipeline.plan.backfill", expert=key)
                continue
            if len(have) >= MIN_EXPERT_TYPES:
                break
            seen = set()          # 题数已满：找一位领了两题的专家，把第二题换成本次缺失视角
            for i in range(len(out) - 1, -1, -1):
                e = out[i]["expert"]
                if e in seen and e != key:
                    out[i] = {"question": _EXPERT_BACKFILL[key], "expert": key}
                    have.add(key)
                    log.info("pipeline.plan.replace", expert=key, dropped=e)
                    break
                seen.add(e)
        return out

    @staticmethod
    def _parse_angles(text: str, topic: str) -> list:
        """从容错解析规划者输出的 JSON（容忍 ```json 围栏与前后杂文）。"""
        data = None
        fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text or "", re.S)
        for candidate in ([fence.group(1)] if fence else []) + (
                [re.search(r"\{.*\}", text or "", re.S).group(0)]
                if re.search(r"\{.*\}", text or "", re.S) else []):
            try:
                data = json.loads(candidate)
                break
            except (json.JSONDecodeError, ValueError):
                continue
        data = ResearchPipeline._undo_json_escapes(data)

        clean = []
        if isinstance(data, dict):
            for a in (data.get("angles") or [])[:MAX_ANGLES]:
                if not (isinstance(a, dict) and str(a.get("question", "")).strip()):
                    continue
                exp = str(a.get("expert", "comm")).strip().lower()
                clean.append({"question": str(a["question"]).strip(),
                              "expert": exp if exp in EXPERT_AGENTS else "comm"})
        if not clean:  # 兜底：整题交给 comm
            clean = [{"question": topic, "expert": "comm"}]
        return clean

    def _resolve_expert(self, expert_key: str) -> str | None:
        """expert 标签 → 可用 Agent 名；目标缺席时回退到任意可用专家。"""
        name = EXPERT_AGENTS.get(expert_key, "comm_agent")
        if name in self.agents:
            return name
        return next((n for n in ("comm_agent", "math_agent", "sim_agent", "hw_agent")
                     if n in self.agents), None)

    def _experts(self, plan: dict, literature: str) -> list:
        """步骤3：并行咨询领域专家。同一 Agent 至多领 1 题（避免并发 session 竞态），
        多余子问题合并进该 Agent 的提问文本。"""
        assignments = {}   # agent_name -> {"main": question, "extra": [...]}
        seen_questions = set()
        for a in plan["angles"]:
            name = self._resolve_expert(a["expert"])
            if not name:
                continue
            q = a["question"]
            if q in seen_questions:
                continue
            seen_questions.add(q)
            slot = assignments.setdefault(name, {"main": q, "extra": []})
            if slot["main"] != q:
                slot["extra"].append(q)

        def work(agent_name: str, main_q: str, extra_qs: list) -> dict:
            extra_txt = ("\n补充子问题（一并简要回答）：\n  - "
                         + "\n  - ".join(extra_qs)) if extra_qs else ""
            tools_used = []      # 本地工具轨迹（预跑 + Agent 自主申请），报告里作为证据展示
            # 预跑上下文：课题 + 子问题，驱动器据此本地真跑 comm_lib / protocol_lookup，
            # 把真实数值压进提示词（仅靠模型自愿申请工具实测为 0 次，回答会退化成纯文本）
            pre_ctx = f"{plan['topic']} {main_q} {' '.join(extra_qs)}"

            def _ask(p):
                return ask_with_tools(
                    self.agents[agent_name], p,
                    on_event=lambda r, c, b: tools_used.extend(x["name"] for x in c),
                    preflight_ctx=pre_ctx)

            # sim_agent 任务规划器无法处理含文献综述的复合提示词（已知 pitfall），
            # 改用精简提示词：仅给课题+子问题，不注入完整文献综述
            if agent_name == "sim_agent":
                from core.config import AGENTS as _AGENTS
                sim_suffix = _AGENTS.get("sim_agent", {}).get(
                    "requireFullAnswer", FULL_ANSWER_SUFFIX)
                prompt = (
                    f"研究课题：{plan['topic']}\n"
                    f"你负责的子问题：{main_q}{extra_txt}\n\n"
                    f"要求：给出完整的仿真方案、可运行 Python 代码、理论对照与运行说明。"
                ) + sim_suffix
                log.info("pipeline.expert.start", agent=agent_name, question=main_q[:60])
                # 三级候选提示词：完整版 → 去补充子问题 → 极简（只有子问题本身）
                attempts = [prompt]
                if extra_qs:
                    attempts.append((
                        f"研究课题：{plan['topic']}\n"
                        f"你负责的子问题：{main_q}\n\n"
                        f"要求：给出完整的仿真方案、可运行 Python 代码、理论对照与运行说明。"
                    ) + sim_suffix)
                attempts.append(
                    f"{main_q}。请给出完整的仿真方案、可运行 Python 代码、理论对照与运行说明。"
                )
                answer, last_err = None, None
                for lvl, p in enumerate(attempts):
                    try:
                        answer = _ask(p)
                        break
                    except Exception as err:
                        last_err = err
                        log.warning("pipeline.expert.sim_fallback",
                                    agent=agent_name, level=lvl + 1,
                                    error=str(err)[:120])
                        if lvl + 1 < len(attempts):
                            print(f"      [INFO] sim_agent 降级重试（第 {lvl + 1} 轮，精简提示词）")
                if answer is None:
                    raise last_err
            else:
                prompt = (
                    f"你作为领域专家，请结合以下调研资料回答子问题，给出有依据的专业结论。\n\n"
                    f"{literature}\n\n"
                    f"研究课题：{plan['topic']}\n"
                    f"你负责的子问题：{main_q}{extra_txt}\n\n"
                    f"要求：结论先行、论据标注来源；如资料不足请明确指出缺口。"
                ) + FULL_ANSWER_SUFFIX
                log.info("pipeline.expert.start", agent=agent_name, question=main_q[:60])
                answer = _ask(prompt)
            self._record("experts", "orchestrator", agent_name, "sub_question", main_q)
            self._record("experts", agent_name, "orchestrator", "answer", answer)
            return {"question": main_q, "extra": extra_qs,
                    "expert": agent_name.replace("_agent", ""), "agent": agent_name,
                    "answer": answer,
                    "tools_used": [tool_label(n) for n in dict.fromkeys(tools_used)]}

        results, failed = [], []
        # 并发度 2：降低同时打开的网关 SSE 连接，避免触发网关限流（WinError 10054/10051）
        with ThreadPoolExecutor(max_workers=min(len(assignments), 2) or 1) as pool:
            futures = {pool.submit(contextvars.copy_context().run, work, n, s["main"], s["extra"]): n
                       for n, s in assignments.items()}
            for fut in as_completed(futures):
                try:
                    results.append(fut.result())
                except Exception as e:
                    failed.append((futures[fut], str(e)))
                    log.error("pipeline.expert.failed", agent=futures[fut], error=str(e))

        for name, err in failed:
            print(f"      [WARN] 专家 {name} 失败: {err[:120]}")
        print(f"      完成 {len(results)}/{len(assignments)} 位专家"
              + (f"，失败 {len(failed)} 位" if failed else ""))
        return results

    def _verify(self, topic: str, literature: str, experts: list,
                *, expert_cap: int = None, literature_cap: int = None) -> str:
        """步骤4：verify_agent 汇总交叉校验，输出【通过】/【有条件通过】/【不通过】开头的意见。

        载荷必须控量：平台网关对单次流式请求正文长度有隐性上限，超了会报
        「流式内容推送超时180秒」或「无规划任务结果」，与客户端 300s 超时无关。
        expert_cap / literature_cap 供超时后收紧重试用，见 _verify_resilient。
        """
        direct = getattr(self.agents.get("verify_agent"), "_provider", None) is not None
        e_cap = expert_cap if expert_cap is not None else (
            VERIFY_EXPERT_CAP_DIRECT if direct else VERIFY_EXPERT_CAP)
        l_cap = literature_cap if literature_cap is not None else (
            VERIFY_LITERATURE_CAP_DIRECT if direct else VERIFY_LITERATURE_CAP)

        blocks = []
        if literature and not literature.startswith("("):
            blocks.append(f"【文献综述】\n{literature[:l_cap]}")
        for i, e in enumerate(experts, 1):
            extra = "".join(f"\n补充问题：{q}" for q in e.get("extra") or [])
            # 保头保尾：专家长答复的最终结论/最终表常在末尾，只截开头会让校验员只看到被推翻前的版本
            ans = clip_head_tail(e.get("answer") or "", e_cap)
            blocks.append(f"【专家回答{i} · {e['expert']}】\n问：{e['question']}{extra}\n答：{ans}")

        prompt = (
            f"以下是一份关于「{topic}」的多智能体协作产出材料，请你做综合交叉校验：\n"
            "1) 各结论之间是否矛盾；\n"
            "2) 是否有明显的事实、公式或标准条款错误；\n"
            "3) 引用来源是否可信、编号是否一致；\n"
            "4) 指出尚存的缺口与建议的后续验证手段。\n"
            "最终校验意见必须以【通过】【有条件通过】或【不通过】开头。\n"
            "请严格按三级评级判断：\n"
            "- 【通过】：核心结论正确，无原理性错误（轻微瑕疵可附带提示）\n"
            "- 【有条件通过】：存在中等问题，不影响核心结论但应修正\n"
            "- 【不通过】：存在原理性错误或严重事实错误\n\n"
            "另外，除评级意见外，请把逐条校验结论写成下面的结构化条目块"
            "（放在回答末尾，标记内只放 JSON 数组，不要放别的文字）：\n"
            "〔校验条目〕[{\"claim\": \"待核结论\", \"expert\": \"math|comm|hw|sim\", "
            "\"tool\": \"comm_lib|sympy_compute|sympy_check_equality|run_python\", "
            "\"args\": {\"参数名\": \"与工具说明书一致\"}, "
            "\"claimed\": 结论自报的数值, \"passed\": true, \"reason\": \"理由\"}]〔/校验条目〕\n"
            "填写规则：\n"
            "- 凡是能用本地工具复算的结论（数值、公式、误码率、容量、恒等式），"
            "务必填 tool 与 args，系统会在本地真跑一遍并以工具输出为准；\n"
            "- 属于语义表述、标准条款一类工具算不了的结论，tool 填 \"none\"；\n"
            "- claimed 填该结论自报的数值，没有具体数值就填 null；\n"
            "- expert 填产出该结论的专家，系统只把失败条目发回给对应专家。\n\n"
            + "\n\n".join(blocks)
        ) + FULL_ANSWER_SUFFIX

        # 预跑上下文：课题 + 各子问题，让校验者手里先拿到标准算法库的真实数值，
        # 不至于只能“读着专家的文本对文本”
        pre_ctx = topic + " " + " ".join(e.get("question", "") for e in experts)
        verdict = ask_with_tools(self.agents["verify_agent"], prompt,
                                 preflight_ctx=pre_ctx)
        self._record("verify", "verify_agent", "orchestrator", "verdict", verdict)
        return verdict

    def _verify_resilient(self, topic: str, literature: str, experts: list,
                          pre_ctx: str) -> tuple:
        """校验调用的载荷感知重试：超时类失败时收紧截断再试，而不是原样重发。

        平台侧「流式内容推送超时180秒」「无规划任务结果」与正文长度强相关，
        原样重发等于再赌一次同样的概率。这里先按当前上限试，失败则把专家回答
        砍到 VERIFY_EXPERT_CAP_RETRY 重试。

        Returns:
            (verdict, degraded)。degraded=True 表示三条路全挂、返回的是降级占位串，
            调用方据此区分「平台不可用」与「校验判不通过」，不要混为一谈。
        """
        # 三次尝试而非两次：实测「无规划任务结果」在同一载荷下会随机出现——
        # 第 3 次连打时 600 与 400 两档连续失败，而同一载荷前两次都过了。
        # 说明除载荷之外还有平台侧的瞬时因素，只收紧载荷会白等一个 180 秒周期。
        direct = getattr(self.agents.get("verify_agent"), "_provider", None) is not None
        first = ((VERIFY_EXPERT_CAP_DIRECT, VERIFY_LITERATURE_CAP_DIRECT) if direct
                 else (VERIFY_EXPERT_CAP, VERIFY_LITERATURE_CAP))
        attempts = [
            first,
            (VERIFY_EXPERT_CAP_RETRY, VERIFY_LITERATURE_CAP // 2),
            (VERIFY_EXPERT_CAP_RETRY, VERIFY_LITERATURE_CAP // 4),
        ]
        last_err = None
        for cap, lcap in attempts:
            try:
                return self._verify(topic, literature, experts,
                                    expert_cap=cap, literature_cap=lcap), False
            except Exception as e:
                last_err = e
                log.error("pipeline.verify.failed", expert_cap=cap, error=str(e))
                if not is_retryable_error(e):
                    break
                print(f"      [WARN] 校验失败（专家回答上限 {cap}），"
                      f"收紧载荷后重试: {str(e)[:60]}")
                time.sleep(VERIFY_RETRY_BACKOFF)
        print(f"      [WARN] 校验环节不可用，降级继续: {str(last_err)[:60]}")
        log.error("pipeline.verify.degraded", error=str(last_err))
        return "(综合校验被跳过：平台侧校验环节暂时不可用)", True

    def _rework_sim(self, topic: str, plan: dict, expert: dict, check: dict) -> dict:
        """仿真数值与理论曲线对不上时，带真实偏差数字回退给 sim_agent 返工一次。

        关键点：返工提示里放的是工具算出来的逐点偏差表，不是"你的曲线看起来不对"
        这种空话；返工后的代码照样本地重跑并重新比对，结果覆盖原产物。
        """
        if expert.get("sim_reworked"):
            print("      [WARN] 已返工过一次仍有偏差，保留当前结果并记录偏差")
            return expert
        if "sim_agent" not in self.agents:
            return expert

        print(f"      [返工] 把逐点偏差表发回 sim_agent 修正仿真…")
        prompt = (
            f"研究课题：{topic}\n"
            f"你负责的子问题：{expert['question']}\n\n"
            f"你上一轮给出的仿真代码在本地实际运行后，输出数值与理论曲线逐点比对"
            f"不合格。以下是系统用 comm_lib 标准算法库算出的真实比对结果"
            f"（不是估计值）：\n\n{render_sim_check(check)}\n\n"
            f"请定位代码中的问题（常见原因：能量归一化把 Eb/N0 口径弄错、解调判决"
            f"门限写错、瑞利信道只做幅值未做相位补偿、误码统计用了符号错误率而非"
            f"比特错误率），修正后重新给出完整可运行代码，并说明改了哪几处。"
        )
        try:
            new_answer = ask_with_tools(
                self.agents["sim_agent"], prompt,
                preflight_ctx=f"{topic} {expert['question']}")
        except Exception as e:
            log.error("pipeline.sim.rework_failed", error=str(e))
            print(f"      [WARN] sim_agent 返工失败，保留原结果: {str(e)[:100]}")
            return expert
        if not new_answer or not new_answer.strip():
            return expert

        expert["answer"] = new_answer
        expert["sim_reworked"] = True
        self._record("correction", "sim_agent", "orchestrator", "sim_rework", new_answer)

        imgs, stdout = self._execute_sim_code(new_answer)
        if imgs:
            expert["images"] = imgs
        recheck = check_sim_vs_theory(new_answer, stdout)
        if not recheck:
            recheck = check_sim_vs_capacity(new_answer, stdout)
        if recheck:
            expert["sim_check"] = recheck
            log.info("pipeline.sim.recheck", ok=recheck["ok"],
                     n_fail=recheck["n_fail"], worst=recheck["worst_decades"])
            print(f"      返工后重新比对：{'通过' if recheck['ok'] else '仍有偏差'}"
                  f"（{recheck['n_fail']}/{recheck['judged']} 点超差）")
        return expert

    def _rework_hw(self, topic: str, plan: dict, expert: dict, check: dict) -> dict:
        """RTL 编译/仿真不过时，带仿真器原话回退给 hw_agent 返工一次。

        与 _rework_sim 同构，但证据形态不同：Verilog 没有可复算的理论列，
        返工提示里放的是 iverilog/vvp 的真实编译错误或 testbench 判定行 ——
        这是仿真器说的，不是模型自评。返工后照样本地重编重仿。
        """
        if expert.get("hw_reworked"):
            print("      [WARN] 已返工过一次仍不合格，保留当前结果并记录证据")
            return expert
        if "hw_agent" not in self.agents:
            return expert

        print("      [返工] 把仿真器真实报错发回 hw_agent 修正 RTL…")
        cause = ("编译不过" if not check.get("compile_ok")
                 else "仿真判定不通过")
        prompt = (
            f"研究课题：{topic}\n"
            f"你负责的子问题：{expert['question']}\n\n"
            f"你上一轮给出的 Verilog 代码在本地用 Icarus Verilog 真实编译仿真后"
            f"{cause}。以下是仿真器返回的原始证据（不是估计值）：\n\n"
            f"{render_hw_check(check)}\n\n"
            f"请定位问题（常见原因：位宽不匹配或缺位宽声明导致隐式截断、阻塞/非阻塞"
            f"赋值用反、时钟沿与复位极性写错、复位写成声明式初始化 reg rst = 1 而不"
            f"产生 x→1 跳变导致寄存器全程不定态、testbench 缺少 $finish、握手/满空"
            f"标志组合逻辑写错），修正后重新给出完整设计与 testbench，并说明改了哪几处。"
        )
        try:
            new_answer = ask_with_tools(
                self.agents["hw_agent"], prompt,
                preflight_ctx=f"{topic} {expert['question']}")
        except Exception as e:
            log.error("pipeline.hw.rework_failed", error=str(e))
            print(f"      [WARN] hw_agent 返工失败，保留原结果: {str(e)[:100]}")
            return expert
        if not new_answer or not new_answer.strip():
            return expert

        expert["answer"] = new_answer
        expert["hw_reworked"] = True
        self._record("correction", "hw_agent", "orchestrator", "hw_rework", new_answer)

        design, tb = extract_verilog_code(new_answer)
        if not design:
            return expert
        sim_out = _run_simulation("run_verilog", run_verilog, design, tb, timeout=60)
        recheck = check_hw_sim(new_answer, sim_out)
        if recheck and recheck.get("compile_ok"):
            try:
                attach_synth_check(recheck, _run_simulation("synth_verilog", synth_verilog, design))
            except Exception as err:  # noqa: BLE001
                log.warning("pipeline.hw.synth_failed", error=str(err)[:120])
        if recheck:
            expert["hw_check"] = recheck
            res = sim_out.get("result") if isinstance(sim_out.get("result"), dict) else {}
            if res.get("仿真输出"):
                expert["仿真输出"] = res["仿真输出"]
            log.info("pipeline.hw.recheck", ok=recheck["ok"],
                     compile_ok=recheck.get("compile_ok"),
                     judged=recheck.get("judged"))
            print(f"      返工后重新编译仿真：{'通过' if recheck['ok'] else '仍不合格'}"
                  f"（{recheck.get('summary', '')[:60]}）")
        return expert

    def _verify_with_correction(self, topic: str, literature: str, experts: list) -> tuple:
        """综合校验 + 闭环修正：验证不通过时自动修正，最多 MAX_CORRECTION_ROUNDS 轮。

        校验条目先过一遍本地工具复算（adjudicate_claims），凡模型自报了工具与参数
        的结论，一律以工具真实输出为准；修正时只把失败条目发回对应专家本人。

        Returns:
            (verdict, experts)  最终校验意见与（可能已修正的）专家产出
        """
        verdict = self._verify(topic, literature, experts)
        if self._verify_degraded:
            # 平台校验环节整体不可用：verdict 是占位串，不是校验意见。
            # 拿它去触发闭环修正只会让专家照着占位串改写本来正确的结论。
            log.warning("pipeline.verify.correction_skipped", reason="verdict_degraded")
            self._last_claims = []
            return verdict, experts
        claims = adjudicate_claims(extract_claims(verdict))
        if claims:
            n_bad = len(failing_claims(claims))
            log.info("pipeline.verify.claims", total=len(claims), failed=n_bad)
            print(f"      校验条目 {len(claims)} 条，本地工具复算后 {n_bad} 条不通过")

        for round_num in range(1, MAX_CORRECTION_ROUNDS + 1):
            # 触发条件：校验判【不通过】，或结构化条目里有工具证伪的结论
            failed_by_expert = claims_by_expert(claims)
            fatal = "【不通过】" in verdict
            if not fatal and not failed_by_expert:
                if round_num == 1:
                    print(f"      校验结论：{'通过' if '【通过】' in verdict else '有条件通过'}")
                break

            reason = "校验判【不通过】" if fatal else "本地工具复算证伪了部分结论"
            request_review("conflict", {
                "message": "校验与专家结论存在冲突，是否按校验意见继续修正？可附上人工要求。",
                "round": round_num, "verdict": verdict, "claims": claims,
                "experts": experts,
            })
            print(f"      [修正轮次 {round_num}/{MAX_CORRECTION_ROUNDS}] {reason}，自动修正中…")
            log.info("pipeline.correction.start", round=round_num, fatal=fatal,
                     failed_claims=sum(len(v) for v in failed_by_expert.values()))

            # 逐个专家修正：只把该专家自己那几条失败意见发回去。
            # 整篇校验意见转发给所有专家是旧行为 —— 无关专家会照着别人的意见
            # 改写自己的结论，既浪费一轮 LLM 调用也污染本来正确的论证。
            targets = set(failed_by_expert) if failed_by_expert else None
            for idx, expert in enumerate(experts):
                agent_name = expert.get("agent", f"{expert['expert']}_agent")
                if agent_name not in self.agents:
                    continue
                ekey = str(expert.get("expert", "")).replace("_agent", "")
                if targets is not None and ekey not in targets:
                    continue

                mine = failed_by_expert.get(ekey, []) if targets is not None else []
                if mine:
                    feedback = "本轮只针对以下被本地工具复核推翻的结论：\n" \
                               + render_claims(mine)
                else:
                    feedback = f"verify_agent 的校验意见：\n{verdict}"
                # 机械检查：课题/子问题里显式要求的取值清单（如 w=1,2,3,4,6）在你的回答里
                # 有没有出现。缺项直接点名，让修正聚焦“补缺的数据”而不是整体重写论证。
                gaps = missing_values(
                    expert.get("answer") or "",
                    required_values(f"{topic} {expert['question']}"))
                if gaps:
                    feedback += ("\n\n【系统机械检查：任务要求的取值你的回答里没有出现】\n"
                                 + "；".join(f"{v} 缺 {', '.join(vs)}" for v, vs in gaps.items())
                                 + "\n请优先补齐这些取值的实测结果（逐个运行，别重写已正确的部分）；"
                                   "实在算不出就如实写“未实测”，不要沿用被推翻的旧数字。")
                    log.info("pipeline.correction.gaps", agent=agent_name, gaps=gaps)

                correction_tools = []

                def _ask_fix(p):
                    return ask_with_tools(
                        self.agents[agent_name], p,
                        on_event=lambda r, c, b: correction_tools.extend(
                            x["name"] for x in c),
                        preflight_ctx=f"{topic} {expert['question']}")

                correction_prompt = (
                    f"你之前回答的子问题存在以下校验意见，请根据反馈修正后重新给出完整回答。\n\n"
                    f"研究课题：{topic}\n"
                    f"你的子问题：{expert['question']}\n\n"
                    f"你的原回答：\n{expert['answer']}\n\n"
                    f"{feedback}\n\n"
                    f"请修正上述问题后重新给出完整回答，不需要重复未出错的部分。"
                ) + FULL_ANSWER_SUFFIX

                try:
                    corrected_answer = _ask_fix(correction_prompt)
                    if corrected_answer and corrected_answer.strip():
                        experts[idx]["answer"] = corrected_answer
                        if correction_tools:
                            experts[idx]["tools_used"] = list(dict.fromkeys(
                                (experts[idx].get("tools_used") or [])
                                + [tool_label(n) for n in correction_tools]))
                        self._record(
                            "correction", agent_name, "orchestrator",
                            f"corrected_r{round_num}", corrected_answer
                        )
                        log.info("pipeline.correction.done",
                                 agent=agent_name, round=round_num)
                except Exception as e:
                    log.error("pipeline.correction.failed",
                              agent=agent_name, round=round_num, error=str(e))
                    print(f"      [WARN] {agent_name} 修正失败: {e}")

            # 重新校验
            print(f"      重新校验中…")
            pre_ctx = topic + " " + " ".join(e.get("question", "") for e in experts)
            verdict, degraded = self._verify_resilient(topic, literature, experts, pre_ctx)
            if degraded:
                # 复验也挂：保留上一轮已复算的条目台账，直接收尾出一份带降级说明的报告
                self._verify_degraded = True
                break
            re_claims = adjudicate_claims(extract_claims(verdict))
            log.info("pipeline.correction.reverify", round=round_num,
                     passed="不通过" not in verdict)

            # 复核台账已记下的条目以证据为准，不能被复验轮次悄悄抹掉：
            # 复验回答者未必重述整张条目块，而「上一轮被工具证伪了什么」正是
            # 报告里最该留下的东西。同一结论按待核文本去重，新结果覆盖旧结果。
            if re_claims:
                merged = {str(c.get("claim")): c for c in claims}
                merged.update({str(c.get("claim")): c for c in re_claims})
                claims = list(merged.values())

            if "【不通过】" not in verdict:
                conclusion = "通过" if "【通过】" in verdict else "有条件通过"
                print(f"      修正轮次 {round_num} 完成，校验结论：{conclusion}")
                break

        self._last_claims = claims
        return verdict, experts

    @staticmethod
    def _execute_sim_code(answer: str) -> tuple:
        """从 sim_agent 回答中提取 Python 代码，本地执行，收集图表与标准输出。

        提取与执行逻辑已收敛到工具层（tools/sim_tools），与 run_python 工具
        共用同一套安全执行实现。
        Returns: (base64 图片列表, stdout 文本)；失败返回 ([], "")。
        stdout 要留下来做数值比对 —— 旧版只把它写进日志就丢掉了，
        仿真到底跑出什么数字、和理论差多少，报告和校验环节全都看不到。
        """
        from tools.sim_tools import extract_python_code, execute_python_code

        code_blocks = extract_python_code(answer)
        if not code_blocks:
            log.warning("pipeline.sim.no_code", msg="未从 sim_agent 回答中找到 Python 代码")
            return [], ""

        # 验收执行与对话内 run_python 同一上限（原写死 120 秒，sim 的阈值扫描一超时，
        # 终稿代码就没被验收过、也没有图表和数值点可供下游比对）
        out = _run_simulation("run_python", execute_python_code,
                              "\n\n".join(code_blocks), timeout=SIM_ACCEPT_TIMEOUT)
        if not out["ok"]:
            log.error("pipeline.sim.exec_failed", stderr=out["stderr"][:500],
                      timed_out=out.get("timed_out", False),
                      partial_stdout_chars=len(out.get("stdout") or ""))
            print(f"      [WARN] 仿真代码执行失败: {out['stderr'][:200]}")
            # 超时时 stdout/图表是保留下来的“部分结果”：照样回传给下游做比对，
            # 不再整个丢弃（下游据此能看到跑到哪一步，而不是只剩一句“执行超时”）
            return out.get("images", []), out.get("stdout", "")
        stdout = out.get("stdout") or ""
        if stdout:
            log.info("pipeline.sim.stdout", output=stdout[:300])
        return out["images"], stdout

    def _record(self, step: str, sender: str, receiver: str, msg_type: str, content: str):
        """星型拓扑消息轨迹（内存聚合 + 总线留档），替代点对点直接对话。"""
        self.steps.append({
            "task_id": id(self),
            "step": step, "from": sender, "to": receiver,
            "type": msg_type, "chars": len(content),
            "reply_ref": f"{sender}->{receiver}",
        })
        record_evidence("agent_output", {
            "step": step, "agent": sender, "receiver": receiver,
            "type": msg_type, "content": content,
        })

    # ══════════════════════════════════════════════════
    #  报告统稿（步骤5：report_agent）
    # ══════════════════════════════════════════════════

    def _compile_report(self, plan: dict, literature: str,
                        experts: list, verdict: str) -> dict | None:
        """分段统稿：每位专家各 1 次分节统稿（输入为其完整论证原文）+ 1 次全局统稿，
        本地合并为结构化 draft。平台完全不可用时返回 None，由调用方机械拼装兜底。"""
        digests = self._compile_digests(plan, experts)
        glob = self._compile_global(plan, literature, experts, verdict, digests)
        if glob is None and all(d.get("degraded") for d in digests):
            return None      # 分节与全局都没走通平台 → 整篇交给本地兜底
        return self._merge_draft(glob, digests, plan, literature, experts, verdict)

    # ── 分节统稿：一位专家一次调用 ────────────────────

    def _compile_digests(self, plan: dict, experts: list) -> list:
        """对每位专家并发做一次分节统稿（结果与 experts 同序对齐）。
        单节失败退化为原文直录，绝不为平台限制而丢掉专家论证内容。"""
        results: list = [None] * len(experts)

        def work(idx: int) -> dict:
            e = experts[idx]
            for attempt in range(1, COMPILE_ATTEMPTS + 1):
                content = ""
                try:
                    raw = ask_with_tools(self.agents["report_agent"],
                                         self._build_digest_prompt(plan, e))
                    self._record("compile", "report_agent", "orchestrator",
                                 f"digest@{e['expert']}", raw or "")
                    parsed = self._parse_draft(raw, require_field="findings")
                    if parsed and parsed.get("findings"):
                        f = parsed["findings"][0]
                        content = str(f.get("content", "")).strip()
                        if len(content) >= 150:
                            return {
                                "title": str(f.get("title", "")).strip()
                                         or self._short_title(e["question"]),
                                "expert": e["expert"], "content": content,
                            }
                    log.warning("pipeline.compile.digest_weak",
                                agent=e["agent"], attempt=attempt, chars=len(content))
                    # 注意：weak（解析成功但正文过短）不是平台拒绝，重发有意义，
                    # 不在此处判断也不退避。
                except Exception as err:
                    log.warning("pipeline.compile.digest_failed", agent=e["agent"],
                                attempt=attempt, error=str(err)[:120])
                    # 「无规划任务结果 / JSON Schema 解析失败」是平台侧 LLM 的概率性
                    # 抽样失败（实测重试救回率 17% ≈ 首次成功率 25%），重发有意义。
                    # 只有 is_retryable_error 判为不可重试时（如 Agent 离线）才直接
                    # 降到「原文直录」——即便如此内容也不丢。
                    if not is_retryable_error(err):
                        break
                    if attempt < COMPILE_ATTEMPTS:
                        time.sleep(2 ** attempt)   # 背靠背重发会加剧网关限流
            return self._digest_fallback(e)

        with ThreadPoolExecutor(max_workers=min(len(experts), 2) or 1) as pool:
            futures = {pool.submit(contextvars.copy_context().run, work, i): i
                       for i in range(len(experts))}
            for fut in as_completed(futures):
                i = futures[fut]
                try:
                    results[i] = fut.result()
                except Exception as err:      # work() 内部已兜底，此处仅为保险
                    log.error("pipeline.compile.digest_crash", index=i, error=str(err)[:120])
                    results[i] = self._digest_fallback(experts[i])
        n_fb = sum(1 for d in results if d and d.get("degraded"))
        if n_fb:
            print(f"      [INFO] {n_fb} 节统稿未走通平台，已按专家原文直录保留")
        return results

    @staticmethod
    def _short_title(question: str, n: int = 18) -> str:
        """从子问题提短标题（分节统稿未给 title 时的回填）。"""
        s = re.sub(r"\s+", "", str(question or "")).strip("？?。；，")
        return (s[:n] + "……") if len(s) > n else (s or "专家论证")

    @classmethod
    def _digest_fallback(cls, expert: dict) -> dict:
        """分节统稿失败时的保内容兜底：直接录专家原文（去空行、上限 2500 字）。"""
        raw = re.sub(r"\n{3,}", "\n\n", (expert.get("answer") or "").strip())
        content = raw[:2500] + ("\n\n……（原文较长，完整论证见本章末尾展开区）"
                                if len(raw) > 2500 else "")
        return {"title": cls._short_title(expert.get("question", "")),
                "expert": expert.get("expert", ""),
                "content": content or "（该专家未产出有效论证）",
                "degraded": True}

    @staticmethod
    def _build_digest_prompt(plan: dict, expert: dict) -> str:
        """分节统稿提示词：只送一位专家的完整论证，只回填 findings 一个字段
        （沿用 report_agent 的输出协议，避免自定义格式被在线角色手册拒收）。"""
        answer = (expert.get("answer") or "").strip()
        extra = "".join(f"\n补充子问题：{q}" for q in expert.get("extra") or [])
        return (
            "【分节统稿子任务】本次只统稿下面这一位专家的材料，不要总览全文。\n"
            f"研究课题：{plan.get('topic', '')}\n"
            f"来源专家：{expert['expert']}_agent\n"
            f"该专家的子问题：{expert['question']}{extra}\n"
            f"该专家论证原文（共 {len(answer)} 字，超长保留开头与结尾）：\n"
            + clip_head_tail(answer, DIGEST_ANSWER_LIMIT)
            + "\n\n输出要求：仍按你的输出协议给出单个 JSON 对象，但本次只填 findings——"
              "findings 输出且仅输出 1 条：title 为该发现短标题（15 字以内），"
              f"expert 固定填 {expert['expert']}，content 由该专家论证整理成报告正文段"
              f"（{DIGEST_CONTENT_BUDGET}）：必须保留原文里全部关键公式（LaTeX 记法）、"
              "关键数值、规范与文献编号、分步推导要点与结论，删去口语与重复表述，"
              "禁止引入材料以外的信息，禁止写“见上文”“如上”这类指代。"
              "summary、background、cross_analysis、conclusion、outlook 一律输出空字符串，"
              "keywords 输出空数组。"
        ) + _report_full_answer_suffix()

    # ── 全局统稿：只出摘要/背景/交叉/结论/展望/关键词 ────

    def _compile_global(self, plan: dict, literature: str, experts: list,
                        verdict: str, digests: list) -> dict | None:
        """全局章节统稿（输入为各专家的分节摘要而非原文，单次体量很小）。"""
        prompt = self._build_global_prompt(plan, literature, experts, verdict, digests)
        for attempt in range(1, COMPILE_ATTEMPTS + 1):
            try:
                raw = ask_with_tools(self.agents["report_agent"], prompt)
                self._record("compile", "report_agent", "orchestrator",
                             "global", raw or "")
                parsed = self._parse_draft(raw)
                if parsed and parsed.get("summary"):
                    return parsed
                log.warning("pipeline.compile.global_weak", attempt=attempt)
            except Exception as err:
                log.warning("pipeline.compile.global_failed",
                            attempt=attempt, error=str(err)[:120])
                if not is_retryable_error(err):
                    break     # 资源不可用（Agent 离线）→ 立即交上层兜底，别再打一次
                if attempt < COMPILE_ATTEMPTS:
                    time.sleep(2 ** attempt)
        return None

    @staticmethod
    def _build_global_prompt(plan: dict, literature: str, experts: list,
                             verdict: str, digests: list) -> str:
        """全局统稿输入：任务拆解表 + 综述节选 + 各专家论证要点预览 + 校验意见。"""
        parts = [f"研究课题：{plan.get('topic', '')}", "\n【任务拆解表】"]
        for i, a in enumerate(plan.get("angles", []), 1):
            parts.append(f"{i}. {a['question']}（负责专家：{a['expert']}）")
        parts.append("\n【文献综述】\n"
                     + (literature[:GLOBAL_LIT_LIMIT] if literature and not literature.startswith("(")
                        else "(文献调研未产出有效材料)"))
        parts.append("\n【各专家论证要点（完整正文已由分节统稿写入核心发现，此处仅供写交叉分析参照）】")
        for i, e in enumerate(experts, 1):
            dg = digests[i - 1] if i - 1 < len(digests) and digests[i - 1] else {}
            preview = (dg.get("content") or e.get("answer") or "")[:GLOBAL_PREVIEW_LIMIT]
            parts.append(f"- 专家{i} {e['expert']}_agent｜问：{e['question']}\n  论证要点：{preview}")
        parts.append("\n【综合校验意见（verify_agent）】\n" + (verdict or "(无)")[:GLOBAL_VERDICT_LIMIT])
        return (
            "【全局统稿子任务】本次只统稿报告的总体章节，findings 输出空数组"
            "（各专家的分节正文已由前序分节统稿完成，不要在此重复）。\n"
            "请按你的输出协议给出单个 JSON 对象，各字段一律按手册规定的满额字数写："
            "summary 300 字、background 400 字（保留关键文献标注与规范编号）、"
            "cross_analysis 400 字（逐条指出各专家结论是否互相印证、理论值与仿真值是否一致、"
            "存在哪些张力与缺口）、conclusion 300 字（必须以 verify_agent 的三级评级开头、"
            "忠实转述评级与理由）、outlook 200 字、keywords 3~6 个。\n\n" + "\n".join(parts)
        ) + _report_full_answer_suffix()

    def _merge_draft(self, glob: dict | None, digests: list, plan: dict,
                     literature: str, experts: list, verdict: str) -> dict | None:
        """合并分节与全局两部分：全局字段缺失时仅对该字段走本地拼装补齐。"""
        glob = dict(glob or {})
        if not (glob.get("summary") and glob.get("conclusion")):
            local = self._fallback_draft(plan, literature, experts, verdict)
            for k in ("summary", "background", "cross_analysis",
                      "conclusion", "outlook", "keywords"):
                if not str(glob.get(k, "")).strip():
                    glob[k] = local[k]
        findings = [d for d in digests if d and d.get("content")][:COMPILE_DIGEST_MAX]
        draft = {
            "summary": str(glob.get("summary", "")).strip(),
            "background": str(glob.get("background", "")).strip(),
            "findings": findings,
            "cross_analysis": str(glob.get("cross_analysis", "")).strip(),
            "conclusion": str(glob.get("conclusion", "")).strip(),
            "outlook": str(glob.get("outlook", "")).strip(),
            "keywords": [str(k).strip() for k in (glob.get("keywords") or [])
                         if str(k).strip()][:8],
        }
        if not (draft["summary"] or draft["findings"]):
            return None
        log.info("pipeline.compile.done", summary_len=len(draft["summary"]),
                 findings=len(draft["findings"]),
                 digest_chars=sum(len(d["content"]) for d in draft["findings"]))
        return draft

    @staticmethod
    def _parse_draft(raw: str, require_field: str = "summary") -> dict | None:
        """容错解析 report_agent 的结构化输出：容忍围栏、前后杂文与单引号。
        require_field 指定本次必须非空的字段（分节统稿传 findings，全局统稿传 summary）。"""
        if not raw or not raw.strip():
            return None
        text = raw.strip()
        fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
        candidates = ([fence.group(1)] if fence else []) + [
            m.group(0) for m in [re.search(r"\{.*\}", text, re.S)] if m]
        data = None
        for c in candidates:
            for variant in (c, ResearchPipeline._fix_escapes(c), c.replace("'", '"')):
                try:
                    data = json.loads(variant)
                    break
                except (json.JSONDecodeError, ValueError):
                    continue
            if data:
                break
        if data is None and "{" in text:
            # 截断修复：网关流被平台超时掐断时，从尾部补齐闭合符号抢救已生成字段
            data = ResearchPipeline._repair_truncated(text[text.index("{"):])
            if data:
                log.warning("pipeline.compile.truncated_repaired",
                            fields=len(data))
        if not isinstance(data, dict):
            return None
        data = ResearchPipeline._undo_json_escapes(data)
        need = data.get(require_field)
        if not ((need if isinstance(need, list) else str(need or "").strip())):
            return None
        findings = [f for f in (data.get("findings") or [])
                    if isinstance(f, dict) and str(f.get("content", "")).strip()][:5]
        return {
            "summary": str(data.get("summary", "")).strip(),
            "background": str(data.get("background", "")).strip(),
            "findings": findings,
            "cross_analysis": str(data.get("cross_analysis", "")).strip(),
            "conclusion": str(data.get("conclusion", "")).strip(),
            "outlook": str(data.get("outlook", "")).strip(),
            "keywords": [str(k).strip() for k in (data.get("keywords") or [])
                         if str(k).strip()][:6],
        }

    @staticmethod
    def _undo_json_escapes(obj):
        r"""递归还原 json.loads 之后的“被吃转义”：LaTeX 命令首字母（b/f/n/r/t）
        撞上 JSON 合法转义集，\text 会变成 制表符+ext，公式在页面上露出源码。
        统稿正文、子问题文本全部走一道，下游的字数统计与渲染看到的才是真文本。"""
        if isinstance(obj, str):
            return restore_latex_ctrl(obj)
        if isinstance(obj, list):
            return [ResearchPipeline._undo_json_escapes(x) for x in obj]
        if isinstance(obj, dict):
            return {k: ResearchPipeline._undo_json_escapes(v) for k, v in obj.items()}
        return obj

    @staticmethod
    def _fix_escapes(t: str) -> str:
        """修复模型在 JSON 字符串内直写的非法转义（典型：LaTeX 的 \\sqrt/\\frac），
        把不在 JSON 合法转义集内的反斜杠双写。\\u 后面不是四位十六进制时
        （如 \\underline）也必须双写，否则整个 JSON 直接解析失败。"""
        t = re.sub(r'\\u(?![0-9a-fA-F]{4})', r'\\\\u', t)
        return re.sub(r'\\(?!["\\/bfnrtu])', r'\\\\', t)

    @staticmethod
    def _repair_truncated(t: str):
        """对尾部被截断的 JSON 文本，逐个回退到最后一个完整字符串边界，
        尝试补齐常见闭合符，能解析则返回。全部失败返回 None。"""
        tails = ("}", "}]", "}}", "]}}", "}}]", "\"]}")
        i = t.rfind('",')
        while i > 0:
            head = t[:i + 1]
            for tail in tails:
                try:
                    d = json.loads(head + tail)
                    if isinstance(d, dict):
                        return d
                except (json.JSONDecodeError, ValueError):
                    continue
            i = t.rfind('",', 0, i)
        return None

    @staticmethod
    def _fallback_draft(plan: dict, literature: str,
                        experts: list, verdict: str) -> dict:
        """平台统稿不可用时的本地机械拼装：直接由各环节材料
        提炼出结构化报告字段，保证靛蓝瓷报告必有统稿章节。
        不压缩专家正文（clip 保留换行），降级也不丢内容。"""
        topic = str(plan.get("topic", "")).strip()
        n_q = len(plan.get("angles", []))
        names = "、".join(sorted({e["expert"] for e in experts})) or "各"

        def head(s: str, n: int) -> str:
            """单行提炼（用于摘要类字段）。"""
            s = re.sub(r"\s+", " ", (s or "").strip())
            return s[:n] + ("……" if len(s) > n else "")

        def clip(s: str, n: int) -> str:
            """保留换行与 Markdown 结构的截断（用于正文类字段）。"""
            s = re.sub(r"\n{3,}", "\n\n", (s or "").strip())
            return s[:n] + ("\n\n……（完文见附录）" if len(s) > n else "")

        findings = [{
            "title": ResearchPipeline._short_title(e.get("question", "")),
            "expert": e.get("expert", ""),
            "content": clip(e.get("answer", ""), 1200),
            "degraded": True,
        } for e in experts[:COMPILE_DIGEST_MAX]]
        return {
            "summary": (f"本报告围绕「{topic}」拆解出 {n_q} 个子问题，"
                        f"由 {names} 等领域专家并行论证"
                        + (f"，综合校验意见：{head(verdict, 120)}" if verdict else "。")
                        + "核心结论详见各章节。"),
            "background": clip(literature, 500) or f"围绕「{topic}」的研究背景材料暂缺。",
            "findings": findings,
            "cross_analysis": (clip(verdict, 500)
                               if verdict else "平台校验环节未产出意见，交叉印证暂缺。"),
            "conclusion": head(verdict, 350) or "各环节材料已齐备，结论以专家论证为准。",
            "outlook": "后续可在更复杂信道模型、更大样本量与真实测量数据上扩展验证。",
            "keywords": [w for w in re.split(r"[\s，,、与在下的及]+", topic) if w][:6],
            "degraded": True,
        }
