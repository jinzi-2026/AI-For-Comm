# -*- coding: utf-8 -*-
"""流水线恢复/审核/执行控制的完全离线 unittest 回归测试。"""
import contextvars
import copy
import io
import json
import sys
import threading
import unittest
from contextlib import ExitStack, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import core.pipeline as P
from core.execution import RunCancelled, execution_scope


class OfflineContext:
    def __init__(self):
        self.cancelled = False
        self.events = []
        self.checks = 0

    def check(self):
        self.checks += 1
        if self.cancelled:
            raise RunCancelled("offline cancellation")

    def evidence(self, kind, payload):
        self.events.append((kind, copy.deepcopy(payload)))

    def before_tool(self, name, arguments, agent_name):
        self.check()

    def review_issue(self, kind, payload):
        return {}


class PipelineResumeTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.context = OfflineContext()
        self.stack.enter_context(execution_scope(self.context))
        self.stack.enter_context(redirect_stdout(io.StringIO()))
        # 即使误用真实工具/Agent，也必须立即失败，不能联网或启动外部程序。
        for target in ("socket.socket.connect", "socket.create_connection",
                       "urllib.request.urlopen", "subprocess.Popen"):
            self.stack.enter_context(patch(target, side_effect=AssertionError("offline test")))
        self.stack.enter_context(patch.object(P, "log", Mock()))
        self.now = 100.0
        self.clock = SimpleNamespace(time=lambda: self.now, sleep=Mock())
        self.stack.enter_context(patch.object(P, "time", self.clock))
        self.calls = []
        self.snapshots = []
        self.plan = {
            "topic": "离线课题", "planner": "comm_agent",
            "angles": [{"question": "推导", "expert": "math"},
                       {"question": "数值验证", "expert": "sim"},
                       {"question": "硬件验证", "expert": "hw"}],
        }
        self.experts = [
            {"question": a["question"], "expert": a["expert"],
             "agent": a["expert"] + "_agent", "answer": "专家完整答案"}
            for a in self.plan["angles"]
        ]
        self.experts[1]["answer"] = "```python\nprint('partial')\n```"
        self.claims = [{"claim": "计算结论", "passed": False, "reason": "工具证伪"}]
        self.python_out = {
            "ok": False, "stdout": "partial\n" * 200,
            "stderr": "timeout details\n" * 200, "images": ["base64-image"],
            "timed_out": True,
        }
        self.rtl_out = {"ok": True, "result": {"仿真输出": "RESULT: PASS\n" * 200}}
        self.synth_out = {"ok": False, "result": {"错误": "synthesis details\n" * 200}}
        self.python = self.stack.enter_context(patch("tools.sim_tools.execute_python_code",
                                             return_value=self.python_out))
        self.theory = self.stack.enter_context(patch.object(P, "check_sim_vs_theory", return_value=None))
        self.capacity = self.stack.enter_context(patch.object(P, "check_sim_vs_capacity", return_value=None))
        self.extract_rtl = self.stack.enter_context(patch.object(P, "extract_verilog_code",
                                                         return_value=("design", "tb")))
        self.rtl = self.stack.enter_context(patch.object(P, "run_verilog", return_value=self.rtl_out))
        self.synth = self.stack.enter_context(patch.object(P, "synth_verilog", return_value=self.synth_out))
        self.hw_check = self.stack.enter_context(patch.object(P, "check_hw_sim", return_value={
            "ok": True, "compile_ok": True, "judged": 1, "has_testbench": True,
        }))
        self.attach_synth = self.stack.enter_context(patch.object(P, "attach_synth_check"))
        self.final_hw = self.stack.enter_context(patch.object(P, "verify_hw_answer",
                                                      side_effect=lambda answer, *args: answer))
        self.html = self.stack.enter_context(patch.object(P, "generate_research_report",
                                                  side_effect=self.render_html))
        self.latex = self.stack.enter_context(patch.object(P, "generate_latex_report",
                                                   side_effect=self.render_latex))
        self.stack.enter_context(patch.object(P.os.path, "exists", return_value=True))
        self.pipe = self.new_pipeline()

    def new_pipeline(self):
        lit = Mock()
        pipe = P.ResearchPipeline(None, {
            "lit_review_agent": lit, "verify_agent": object(), "report_agent": object(),
            "math_agent": object(), "sim_agent": object(), "hw_agent": object(),
        })

        def plan(topic):
            self.calls.append("plan")
            self.now += 1
            pipe._record("plan", "comm_agent", "orchestrator", "angle", "规划完整文本")
            return copy.deepcopy(self.plan)

        def literature(topic, questions, use_web):
            self.calls.append("literature")
            self.now += 2
            return "离线文献完整内容"

        def experts(plan, literature):
            self.calls.append("experts")
            self.now += 3
            pipe._record("experts", "math_agent", "orchestrator", "answer", "专家完整文本")
            return copy.deepcopy(self.experts)

        def verify(topic, literature, experts):
            self.calls.append("verify")
            self.now += 4
            pipe._last_claims = copy.deepcopy(self.claims)
            experts[0]["answer"] += "（校验已返工）"
            pipe._record("verify", "verify_agent", "orchestrator", "verdict", "【不通过】科学结论")
            return "【不通过】科学结论", experts

        def compile_report(plan, literature, experts, verdict):
            self.calls.append("compile")
            self.now += 5
            pipe._record("compile", "report_agent", "orchestrator", "draft", "报告完整文本")
            return {"summary": "报告摘要", "conclusion": verdict,
                    "findings": [{"expert": "math", "content": "论证正文"}]}

        pipe._plan = Mock(side_effect=plan)
        lit.survey_with_angles.side_effect = literature
        pipe._experts = Mock(side_effect=experts)
        pipe._verify_with_correction = Mock(side_effect=verify)
        pipe._compile_report = Mock(side_effect=compile_report)
        return pipe

    def render_html(self, **kwargs):
        self.calls.append("html")
        self.now += 7
        return "offline/report.html"

    def render_latex(self, **kwargs):
        self.calls.append("latex")
        self.now += 11
        return "offline/report.tex"

    def run_pipeline(self, pipe=None, **kwargs):
        kwargs.setdefault("on_checkpoint", self.snapshots.append)
        return (pipe or self.pipe).run(self.plan["topic"], use_web=False, **kwargs)

    def test_normal_run_saves_six_isolated_checkpoints_and_claims(self):
        progress = Mock()
        result = self.run_pipeline(make_latex=True, on_progress=progress)
        self.assertEqual(self.calls, ["plan", "literature", "experts", "verify", "compile", "html", "latex"])
        self.assertEqual([s["stage"] for s in self.snapshots], list(range(1, 7)))
        expected_keys = {"stage", "plan", "literature", "experts", "verdict", "verify_degraded",
                         "claims", "draft", "report_path", "tex_path", "pdf_path", "steps", "elapsed"}
        for snapshot in self.snapshots:
            self.assertEqual(set(snapshot), expected_keys)
            json.dumps(snapshot, ensure_ascii=False)
        self.assertEqual(self.snapshots[0]["experts"], [])
        self.assertEqual(self.snapshots[2]["claims"], [])
        self.assertNotIn("校验已返工", self.snapshots[2]["experts"][0]["answer"])
        self.assertIn("校验已返工", result["experts"][0]["answer"])
        self.assertEqual(result["claims"], self.claims)
        self.assertEqual(self.html.call_args.kwargs["claims"], self.claims)
        self.assertEqual(self.latex.call_args.kwargs["claims"], self.claims)
        self.assertEqual(result["elapsed"], 33.0)
        self.assertEqual(self.snapshots[-1]["elapsed"], 33.0)
        self.assertEqual(self.html.call_args.kwargs["total_time"], "15")
        self.assertEqual(result["pdf_path"], "offline/report.pdf")
        self.assertTrue(result["render_complete"])
        self.assertEqual(progress.call_count, 12)

    def test_missing_expert_forces_gap_in_verdict_and_report_even_if_verifier_passes(self):
        self.experts[1].update(execution_status="failed", answer="仿真失败，未执行。")
        self.pipe._verify_with_correction.side_effect = lambda topic, literature, experts: ("【通过】模型认为已完成。", experts)
        result = self.run_pipeline()
        self.assertTrue(result['verdict'].startswith('【未通过】研究计划中的角色 sim_agent'))
        self.assertIn('相关子问题缺少执行结果', result['draft']['summary'])
        self.assertIn('相关子问题缺少执行结果', result['draft']['conclusion'])
        self.python.assert_not_called()
        self.assertTrue(any(kind == 'evidence_gap' and data.get('kind') == 'expert_execution'
                            for kind, data in self.context.events))

    def test_resume_every_stage_skips_completed_work_and_replays_reviews(self):
        self.run_pipeline(make_latex=True)
        checkpoints = [{"stage": 0}] + copy.deepcopy(self.snapshots)
        expected_calls = ["plan", "literature", "experts", "verify", "compile"]
        for stage, checkpoint in enumerate(checkpoints):
            with self.subTest(stage=stage):
                self.calls.clear()
                self.snapshots.clear()
                for mock in (self.python, self.theory, self.capacity, self.rtl, self.synth, self.final_hw):
                    mock.reset_mock()
                original = copy.deepcopy(checkpoint)
                reviews = []
                result = self.run_pipeline(
                    pipe=self.new_pipeline(), checkpoint=checkpoint, make_latex=True,
                    on_review=lambda kind, payload: reviews.append(kind))
                pending = expected_calls[stage:] if stage < 5 else []
                self.assertEqual(self.calls, pending + (["html", "latex"] if stage < 6 else []))
                self.assertEqual(reviews, ["plan", "verification", "report"])
                self.assertEqual(checkpoint, original)
                self.assertEqual(result["claims"], self.claims)
                self.assertEqual(result["elapsed"], 33.0)
                self.assertEqual(result["steps"][:len(checkpoint.get("steps", []))], checkpoint.get("steps", []))
                if stage >= 3:
                    for mock in (self.python, self.theory, self.capacity, self.rtl, self.synth, self.final_hw):
                        mock.assert_not_called()
                self.assertEqual([s["stage"] for s in self.snapshots], list(range(stage + 1, 7)))

    def test_checkpoint_callback_errors_propagate_without_running_next_stage(self):
        for stage in range(1, 7):
            with self.subTest(stage=stage):
                self.calls.clear()
                seen = []

                def save(snapshot):
                    seen.append(snapshot["stage"])
                    if snapshot["stage"] == stage:
                        raise RuntimeError("checkpoint storage failed")

                with self.assertRaisesRegex(RuntimeError, "storage failed"):
                    self.run_pipeline(pipe=self.new_pipeline(), on_checkpoint=save)
                self.assertEqual(seen, list(range(1, stage + 1)))
                self.assertEqual(len(self.calls), stage)

    def test_review_exceptions_propagate_after_checkpoint(self):
        for kind, stage in (("plan", 1), ("verification", 4), ("report", 5)):
            with self.subTest(kind=kind):
                self.snapshots.clear()

                def review(current_kind, payload):
                    if current_kind == kind:
                        self.assertEqual(self.snapshots[-1]["stage"], stage)
                        raise RuntimeError("review failed")

                with self.assertRaisesRegex(RuntimeError, "review failed"):
                    self.run_pipeline(pipe=self.new_pipeline(), on_review=review)
                self.assertEqual(self.snapshots[-1]["stage"], stage)

    def test_progress_cancellation_is_not_swallowed(self):
        for stage in range(1, 7):
            with self.subTest(stage=stage):
                self.calls.clear()

                def progress(sid, name, status, detail):
                    if sid == stage and status == "start":
                        raise RunCancelled("callback cancelled")

                with self.assertRaises(RunCancelled):
                    self.run_pipeline(pipe=self.new_pipeline(), on_progress=progress)
                self.assertEqual(len(self.calls), stage - 1)

    def test_control_checks_are_outside_progress_exception_handler(self):
        def progress(*args):
            self.context.cancelled = True
            raise ValueError("UI error must not hide cancellation")

        with self.assertRaises(RunCancelled):
            self.run_pipeline(on_progress=progress)
        self.pipe._plan.assert_not_called()

    def test_already_cancelled_does_not_notify_or_compute(self):
        self.context.cancelled = True
        progress = Mock()
        with self.assertRaises(RunCancelled):
            self.run_pipeline(on_progress=progress)
        progress.assert_not_called()
        self.pipe._plan.assert_not_called()

    def test_cancellation_from_checkpoint_and_review_propagates(self):
        for hook in ("on_checkpoint", "on_review"):
            with self.subTest(hook=hook):
                with self.assertRaises(RunCancelled):
                    self.run_pipeline(pipe=self.new_pipeline(), **{
                        hook: Mock(side_effect=RunCancelled("cancel")),
                    })

    def test_plan_revision_is_saved_before_literature_and_can_resume(self):
        revised = copy.deepcopy(self.plan)
        revised["topic"] = "人工修改后的课题"
        revised["angles"][0]["question"] = "人工修订问题"

        def review(kind, payload):
            if kind == "plan":
                self.assertEqual(self.snapshots[-1]["stage"], 1)
                return {"plan": revised}

        def save(snapshot):
            self.snapshots.append(snapshot)
            if len(self.snapshots) == 2:
                raise RunCancelled("stop after persisting plan revision")

        with self.assertRaises(RunCancelled):
            self.run_pipeline(on_review=review, on_checkpoint=save)
        self.assertEqual([s["stage"] for s in self.snapshots], [1, 1])
        self.assertEqual(self.snapshots[0]["plan"], self.plan)
        self.assertEqual(self.snapshots[1]["plan"], revised)
        restored = self.new_pipeline()
        self.calls.clear()
        result = self.run_pipeline(pipe=restored, checkpoint=self.snapshots[-1])
        restored._plan.assert_not_called()
        self.assertEqual(result["plan"], revised)
        restored.lit.survey_with_angles.assert_called_once_with(
            revised["topic"], [a["question"] for a in revised["angles"]], use_web=False)
        self.assertEqual(restored._experts.call_args.args[0], revised)

    def test_notes_persist_without_overriding_scientific_outcome(self):
        def review(kind, payload):
            if kind == "verification":
                self.assertEqual(set(payload), {"verdict", "experts", "claims", "verify_degraded"})
                # 原地修改审核载荷也不得改变科学事实；只有约定返回值被应用。
                payload["claims"].clear()
                payload["verify_degraded"] = True
                return {"note": "人工希望【通过】，待补证据"}
            if kind == "report":
                return {"note": "人工报告注记"}

        result = self.run_pipeline(on_review=review)
        self.assertTrue(result["verdict"].startswith("【未通过】仿真代码的自动验收未成功"))
        self.assertIn("【不通过】科学结论", result["verdict"])
        self.assertIn("人工希望【通过】，待补证据", result["verdict"])
        self.assertIn("人工希望【通过】，待补证据", result["draft"]["conclusion"])
        self.assertIn("人工报告注记", result["draft"]["conclusion"])
        self.assertFalse(result["verify_degraded"])
        self.assertEqual(result["claims"], self.claims)
        self.assertTrue(self.pipe._compile_report.call_args.args[3].startswith("【未通过】仿真代码的自动验收未成功"))
        self.assertEqual(self.html.call_args.kwargs["verdict"], self.pipe._compile_report.call_args.args[3])
        self.assertEqual(self.snapshots[-1]["verdict"], result["verdict"])
        resumed = self.run_pipeline(pipe=self.new_pipeline(), checkpoint=self.snapshots[-1], on_review=review)
        self.assertEqual(resumed["verdict"], result["verdict"])
        self.assertEqual(resumed["draft"], result["draft"])

    def test_negative_human_note_cannot_turn_scientific_pass_into_failure(self):
        self.python_out.update(ok=True, timed_out=False)
        self.pipe._verify_with_correction.side_effect = lambda topic, literature, experts: ("【通过】科学结论", experts)

        def review(kind, payload):
            if kind == "verification":
                return {"note": "人工建议【不通过】，需额外业务验收"}

        result = self.run_pipeline(on_review=review, make_latex=True)
        self.assertTrue(result["verdict"].startswith("【通过】科学结论"))
        self.assertIn("人工建议【不通过】", result["verdict"])
        self.assertEqual(self.html.call_args.kwargs["verdict"], "【通过】科学结论")
        self.assertEqual(self.latex.call_args.kwargs["verdict"], "【通过】科学结论")
        self.assertIn("人工建议【不通过】", result["draft"]["conclusion"])

    def test_resume_restores_degraded_claims_and_steps(self):
        self.run_pipeline()
        checkpoint = copy.deepcopy(self.snapshots[3])
        checkpoint["verify_degraded"] = True
        checkpoint["verdict"] = "(校验服务不可用)"
        restored = self.new_pipeline()
        result = self.run_pipeline(pipe=restored, checkpoint=checkpoint)
        restored._verify_with_correction.assert_not_called()
        self.assertTrue(result["verify_degraded"])
        self.assertEqual(result["claims"], checkpoint["claims"])
        self.assertEqual(result["steps"][:len(checkpoint["steps"])], checkpoint["steps"])

    def test_fresh_run_resets_previous_claims_degraded_and_steps(self):
        self.pipe._last_claims = [{"claim": "stale"}]
        self.pipe._verify_degraded = True
        self.pipe.steps = [{"step": "stale"}]
        result = self.run_pipeline()
        self.assertEqual(self.snapshots[0]["claims"], [])
        self.assertFalse(result["verify_degraded"])
        self.assertNotIn({"step": "stale"}, result["steps"])

    def test_legacy_progress_errors_remain_best_effort(self):
        result = self.run_pipeline(on_progress=Mock(side_effect=ValueError("UI failure")),
                                   on_checkpoint=None, make_report=False)
        self.assertEqual(result["claims"], self.claims)
        self.assertEqual(result["report_path"], "")

    def test_retry_and_fallback_behavior_is_preserved(self):
        self.pipe.lit.survey_with_angles.side_effect = RuntimeError("literature offline")
        self.pipe._verify_with_correction.side_effect = RuntimeError("verify offline")
        self.pipe._compile_report.side_effect = RuntimeError("compile offline")
        result = self.run_pipeline()
        self.assertEqual(self.pipe._verify_with_correction.call_count, 2)
        # 分段统稿内部负责重试；外层失败后只调用一次并降级，避免整篇重复执行。
        self.assertEqual(self.pipe._compile_report.call_count, 1)
        self.assertEqual(self.clock.sleep.call_count, 1)
        self.assertTrue(result["verify_degraded"])
        self.assertTrue(result["draft"]["degraded"])
        self.assertIn("文献调研失败", result["literature"])
        self.assertTrue(result["report_path"])
        self.assertEqual(self.snapshots[-1]["stage"], 6)

    def test_failed_render_returns_without_marking_stage_complete(self):
        self.html.side_effect = RuntimeError("HTML unavailable")
        result = self.run_pipeline(make_latex=True)
        self.assertEqual(result["report_path"], "")
        self.assertEqual(result["tex_path"], "offline/report.tex")
        self.assertFalse(result["render_complete"])
        self.assertEqual(self.snapshots[-1]["stage"], 5)
        self.assertEqual(self.snapshots[-1]["tex_path"], "")

    def test_degraded_outputs_and_progress_do_not_expose_upstream_secrets(self):
        secret = "api_key=offline-secret"
        self.pipe.lit.survey_with_angles.side_effect = RuntimeError(secret)
        self.html.side_effect = RuntimeError(secret)
        self.latex.side_effect = RuntimeError(secret)
        progress = Mock()
        result = self.run_pipeline(make_latex=True, on_progress=progress)
        for payload in (result, self.snapshots, self.context.events):
            self.assertNotIn(secret, json.dumps(payload, ensure_ascii=False))
        self.assertNotIn(secret, str(progress.call_args_list))
        self.assertIn("文献调研失败", result["literature"])
        self.assertEqual(self.snapshots[-1]["stage"], 5)

    def test_stage_three_checkpoint_includes_rework_and_final_acceptance(self):
        self.theory.return_value = {
            "ok": False, "n_points": 1, "n_fail": 1, "worst_decades": 2, "judged": 1,
        }
        self.hw_check.return_value = {"ok": False, "compile_ok": True, "judged": 1}

        def rework(topic, plan, expert, check):
            expert["answer"] = "返工后的完整答案"
            expert["reworked"] = True
            return expert

        def final_acceptance(answer, run_rtl, synth_rtl, extract):
            run_rtl("final-design", "final-tb", timeout=60)
            synth_rtl("final-design")
            return answer + "；终稿验收证据"

        self.final_hw.side_effect = final_acceptance
        with patch.object(self.pipe, "_rework_sim", side_effect=rework) as sim_rework, \
                patch.object(self.pipe, "_rework_hw", side_effect=rework) as hw_rework:
            self.run_pipeline()
        sim_rework.assert_called_once()
        hw_rework.assert_called_once()
        experts = self.snapshots[2]["experts"]
        self.assertTrue(experts[1]["reworked"])
        self.assertTrue(experts[2]["reworked"])
        self.assertIn("终稿验收证据", experts[2]["answer"])
        final_events = [payload for kind, payload in self.context.events
                        if kind == "simulation" and payload["args"][0] == "final-design"]
        self.assertEqual({p["tool"] for p in final_events}, {"run_verilog", "synth_verilog"})

    def test_failed_stage_three_does_not_save_partial_experts(self):
        self.python.side_effect = RuntimeError("simulation failed")
        with self.assertRaisesRegex(RuntimeError, "simulation failed"):
            self.run_pipeline()
        self.assertEqual([s["stage"] for s in self.snapshots], [1, 2])
        self.assertEqual(self.snapshots[-1]["experts"], [])
        event = self.context.events[-1]
        self.assertEqual(event[0], "simulation")
        self.assertEqual(event[1]["error"], "simulation failed")

    def test_evidence_preserves_full_outputs_timeout_and_synth_failure(self):
        self.run_pipeline()
        events = [payload for kind, payload in self.context.events if kind == "simulation"]
        by_tool = {payload["tool"]: payload for payload in events}
        self.assertEqual(by_tool["run_python"]["output"], self.python_out)
        self.assertEqual(by_tool["run_verilog"]["output"], self.rtl_out)
        self.assertEqual(by_tool["synth_verilog"]["output"], self.synth_out)
        self.assertTrue(by_tool["run_python"]["output"]["timed_out"])
        self.assertEqual(by_tool["run_python"]["args"], ("print('partial')\n",))
        long_answer = "完整回答" * 2000
        self.pipe._record("experts", "math_agent", "orchestrator", "answer", long_answer)
        self.assertEqual(self.context.events[-1], ("agent_output", {
            "step": "experts", "agent": "math_agent", "receiver": "orchestrator",
            "type": "answer", "content": long_answer,
        }))
        self.assertEqual(self.pipe.steps[-1]["chars"], len(long_answer))

    def test_synthesis_exception_keeps_full_evidence_and_continues(self):
        error = "synthesis crash details " * 200
        self.synth.side_effect = RuntimeError(error)
        result = self.run_pipeline()
        self.assertTrue(result["report_path"])
        event = next(payload for kind, payload in self.context.events
                     if kind == "simulation" and payload["tool"] == "synth_verilog")
        self.assertEqual(event["error"], error)
        self.assertEqual(event["error_type"], "RuntimeError")

    def test_both_thread_pools_propagate_independent_execution_contexts(self):
        marker = contextvars.ContextVar("offline-thread-marker", default="missing")
        token = marker.set("parent")
        self.addCleanup(marker.reset, token)
        pipe = P.ResearchPipeline(None, {
            "math_agent": SimpleNamespace(name="math_agent"),
            "hw_agent": SimpleNamespace(name="hw_agent"),
            "report_agent": SimpleNamespace(name="report_agent"),
        })
        plan = copy.deepcopy(self.plan)
        plan["angles"] = [plan["angles"][0], plan["angles"][2]]
        barrier = threading.Barrier(2)
        observations = []

        def ask(agent, prompt, **kwargs):
            observations.append(marker.get())
            marker.set(agent.name)
            P.check_control()
            # 保证两个 work 同时运行，复用单个 Context 会在此测试暴露。
            barrier.wait(timeout=5)
            if agent.name == "report_agent":
                return json.dumps({"findings": [{"content": "分节正文" * 100}]})
            return "线程内完整答案"

        with patch.object(P, "ask_with_tools", side_effect=ask), \
                patch.object(P, "_report_full_answer_suffix", return_value=""):
            experts = pipe._experts(plan, "离线文献")
            digests = pipe._compile_digests(plan, experts)
        self.assertEqual(len(experts), 2)
        self.assertEqual(len(digests), 2)
        self.assertEqual(observations, ["parent"] * 4)
        self.assertEqual(marker.get(), "parent")
        outputs = [payload for kind, payload in self.context.events if kind == "agent_output"]
        self.assertEqual(len(outputs), 6)
        self.assertEqual(sum(p["step"] == "compile" for p in outputs), 2)

    def test_thread_worker_cancellation_is_not_downgraded(self):
        pipe = P.ResearchPipeline(None, {"math_agent": object(), "report_agent": object()})
        with patch.object(P, "ask_with_tools", side_effect=RunCancelled("worker cancelled")), \
                patch.object(P, "_report_full_answer_suffix", return_value=""):
            with self.assertRaises(RunCancelled):
                pipe._experts(self.plan, "offline")
            with self.assertRaises(RunCancelled):
                pipe._compile_digests(self.plan, self.experts[:1])

    def test_invalid_checkpoint_stage_rejected_before_work(self):
        for stage in (-1, 7, "3", True):
            with self.subTest(stage=stage):
                with self.assertRaises(ValueError):
                    self.run_pipeline(checkpoint={"stage": stage})
        self.pipe._plan.assert_not_called()


if __name__ == "__main__":
    unittest.main()
