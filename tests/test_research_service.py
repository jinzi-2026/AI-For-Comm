"""后台运行和接口的离线端到端测试。"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from flask import Flask
from core.execution import (check_control, prepare_model, record_evidence,
                            record_usage, before_tool, execution_scope)
from core.research_service import ResearchService, RunContext, TERMINAL
from core.workspace import WorkspaceStore, WorkspaceError
from web.routes.workspace import workspace_bp
from web.routes.pipeline import pipeline_bp
from web.routes.report import report_bp


class FakeAgent:
    _provider = None
    agent_version = "test-version"

    def __init__(self, name, seen, handler=None):
        self.name, self.seen, self.handler = name, seen, handler

    def think(self, prompt, max_retries=1):
        prompt = prepare_model(self, prompt)
        self.seen.append((self.name, prompt))
        if self.handler:
            self.handler(self, prompt)
        record_usage("test", "offline", {"input_tokens": 10, "output_tokens": 5})
        record_evidence("model_response", {"agent": self.name, "content": "离线回答"})
        check_control()
        return "离线回答"

    def survey(self, prompt, use_web=True, *, search_query=None, max_retries=1):
        return self.think(prompt, max_retries=max_retries)


class ResearchServiceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = WorkspaceStore(Path(self.tmp.name) / "workspace.sqlite3")
        self.seen = []
        self.handler = None
        self.service = ResearchService(self.store, self.factory)
        self.project = self.store.create_project("通信研究", "保留单位和证据")
        self.session = self.store.create_session(self.project["id"], "连续对话", "agent", "comm_agent")
        self.workbench = self.store.create_session(self.project["id"], "技能工作台", "assistant")
        self.app = Flask(__name__)
        self.app.register_blueprint(workspace_bp)
        self.app.register_blueprint(pipeline_bp)
        self.app.register_blueprint(report_bp)
        self.app.extensions["research_service"] = self.service
        self.client = self.app.test_client()
        self.preflight = patch("core.tool_driver._run_preflight", return_value=("", []))
        self.preflight.start()

    def tearDown(self):
        for run in self.store.list_runs():
            if run["status"] not in TERMINAL:
                self.service.control(run["id"], "cancel")
        for thread in list(self.service.threads.values()):
            thread.join(5)
        self.preflight.stop()
        self.tmp.cleanup()

    def factory(self, names):
        return {name: FakeAgent(name, self.seen, self.handler)
                for name in (names or ["comm_agent"])}

    def wait(self, run_id, predicate=None):
        predicate = predicate or (lambda r: r["status"] in TERMINAL and run_id not in self.service.threads)
        with self.service.condition:
            success = self.service.condition.wait_for(
                lambda: predicate(self.store.get_run(run_id)), timeout=5)
        self.assertTrue(success, self.store.get_run(run_id))
        return self.store.get_run(run_id)

    def submit(self, **payload):
        return self.service.submit(self.session["id"], {"question": "请解释上一项结论", **payload})

    def test_chat_memory_persistence_usage_and_evidence(self):
        first = self.submit(question="记住参数甲")
        self.assertEqual(self.wait(first["id"])["status"], "done")
        second = self.submit(question="继续分析")
        run = self.wait(second["id"])
        self.assertIn("记住参数甲", self.seen[-1][1])
        self.assertIn("离线回答", self.seen[-1][1])
        self.assertIn("保留单位和证据", self.seen[-1][1])
        self.assertEqual(run["model_calls"], 1)
        self.assertIsNotNone(datetime.fromisoformat(run["started_at"]).tzinfo)
        root = Path(__file__).resolve().parents[1] / "core"
        for name, digest in run["metadata"]["code_sha256"].items():
            self.assertEqual(digest, hashlib.sha256((root / name).read_bytes()).hexdigest())
        self.assertIsNone(run["usage"][0]["cost"])
        self.assertEqual(len(self.store.entries(self.session["id"], "message")), 4)
        reopened = WorkspaceStore(Path(self.tmp.name) / "workspace.sqlite3")
        self.assertEqual(reopened.get_run(run["id"])["status"], "done")
        kinds = {e["kind"] for e in reopened.entries(run["id"], "evidence")}
        self.assertTrue({"model_request", "model_response", "agent_output"} <= kinds)

    def test_assistant_chat_skill_chat_keeps_history_and_explicit_boundaries(self):
        from core.research_service import ask_with_tools
        with patch.object(self.service, "agent_factory", wraps=self.factory) as factory, \
                patch("core.research_service.ask_with_tools", wraps=ask_with_tools) as tools, \
                patch("core.research_service.ResearchPipeline") as pipeline, \
                patch.object(FakeAgent, "survey", side_effect=AssertionError("禁止隐式调研")):
            first = self.service.submit(self.workbench["id"], {"question": "记住普通聊天参数甲"})
            first = self.wait(first["id"])
            skill = self.submit_skill("math_derivation", {
                "objective": "仅推导用户指定公式", "material": "本次显式提供的材料"}, operation="skill")
            skill = self.wait(skill["id"])
            skill_prompt = self.seen[-1][1]
            last = self.service.submit(self.workbench["id"], {"question": "解释刚才的推导", "operation": "chat"})
            last = self.wait(last["id"])
        self.assertEqual([first["status"], skill["status"], last["status"]], ["done"] * 3)
        self.assertEqual([c.args[0] for c in factory.call_args_list],
                         [["comm_agent"], ["comm_agent"], ["comm_agent"]])
        tools.assert_called_once()
        pipeline.assert_not_called()
        self.assertIn("本次显式提供的材料", skill_prompt)
        self.assertIn("记住普通聊天参数甲", skill_prompt)
        self.assertIn("保留单位和证据", skill_prompt)
        self.assertIn("记住普通聊天参数甲", self.seen[-1][1])
        self.assertIn("仅推导用户指定公式", self.seen[-1][1])
        self.assertIn("离线回答", self.seen[-1][1])
        self.assertIn("保留单位和证据", self.seen[-1][1])
        self.assertNotIn("本次显式提供的材料", self.seen[-1][1])
        for run in (first, last):
            self.assertEqual(run["input"]["operation"], "chat")
            self.assertEqual(run["agent"], run["result"]["agent"])
            self.assertIsNone(run["skill_id"])
            self.assertNotIn("skill", run["metadata"])
            self.assertNotIn("skill_id", run["result"])
            self.assertEqual(run["model_calls"], 1)
        messages = self.store.entries(self.workbench["id"], "message")
        self.assertEqual([m["role"] for m in messages], ["user", "assistant"] * 3)
        self.assertEqual([m["skill_id"] for m in messages],
                         [None, None, "math_derivation", "math_derivation", None, None])
        self.assertEqual(len(self.store.list_runs(session_id=self.workbench["id"])), 3)

    def test_assistant_chat_never_routes_tools_survey_or_pipeline(self):
        from core.research_service import ASSISTANT_CHAT_INSTRUCTIONS
        url = "/api/workspace/sessions/" + self.workbench["id"] + "/runs"
        # 即便会话残留了其他专家、问题点名工具或要求自动路由，也只能普通聊天。
        self.store.update_session(self.workbench["id"], {"agent": "lit_review_agent"})
        with patch("core.research_service.ask_with_tools") as tools, \
                patch("core.tool_driver.ask_with_tools") as nested_tools, \
                patch("core.tool_driver._run_preflight") as preflight, \
                patch("core.tool_driver.tool_execute") as execute, \
                patch.object(FakeAgent, "survey") as survey, \
                patch("core.research_service.ResearchPipeline") as pipeline, \
                patch.object(self.service, "_execute_skill") as skill:
            for use_web in (False, True):
                payload = {"question": "自动挑选专家，检索文献，计算20MHz信道容量并串联仿真报告", "use_web": use_web}
                if use_web:
                    payload["operation"] = "chat"
                response = self.client.post(url, json=payload)
                self.assertEqual(response.status_code, 202)
                run = self.wait(response.json["id"])
                self.assertEqual(run["status"], "done")
                self.assertEqual(run["agent"], "comm_agent")
                self.assertEqual(run["metadata"]["models"]["comm_agent"]["agent"], "comm_agent")
                self.assertTrue(self.seen[-1][1].startswith(ASSISTANT_CHAT_INSTRUCTIONS))
                self.assertEqual(run["checkpoint"], {})
                self.assertEqual(run["approvals"], [])
                self.assertEqual(run["model_calls"], 1)
                kinds = {e["kind"] for e in self.store.entries(run["id"], "evidence")}
                self.assertFalse(kinds & {"tool", "skill_invocation", "skill_result"})
            for blocked in (tools, nested_tools, preflight, execute, survey, pipeline, skill):
                blocked.assert_not_called()
        self.assertEqual(len(self.seen), 2)
        self.assertEqual(self.store.get_session(self.workbench["id"])["agent"], "lit_review_agent")

    def test_assistant_chat_tool_guard_rejects_before_execution_or_approval(self):
        from tools import registry
        for name in ("comm_lib", "protocol_lookup", "search_papers", "run_python"):
            with self.subTest(tool=name):
                self.handler = lambda agent, prompt: registry.execute(name, {}, agent.name)
                with patch.dict(registry._REGISTRY[name], {"handler": unittest.mock.Mock()}):
                    run = self.service.submit(self.workbench["id"], {"question": "只聊天"})
                    result = self.wait(run["id"])
                    registry._REGISTRY[name]["handler"].assert_not_called()
                # 无权限的工具会先被注册层拒绝；有权限的工具由运行上下文拒绝。
                if name in registry.tools_for("comm_agent"):
                    self.assertEqual(result["status"], "error")
                    self.assertIn("加号", result["error"])
                self.assertEqual(result["approvals"], [])

    def test_assistant_chat_executor_unavailable_or_mismatched_never_falls_back(self):
        for agents in ({}, {"math_agent": FakeAgent("math_agent", self.seen)},
                       {"comm_agent": FakeAgent("math_agent", self.seen)}):
            with self.subTest(agents=list(agents)):
                with patch.object(self.service, "agent_factory", return_value=agents) as factory:
                    run = self.service.submit(self.workbench["id"], {"question": "普通问题"})
                    result = self.wait(run["id"])
                factory.assert_called_once_with(["comm_agent"])
                self.assertEqual(result["status"], "error")
                self.assertIn("未切换", result["error"])
                self.assertEqual(result["agent"], "comm_agent")
                self.assertIsNone(result["result"])
        self.assertEqual(self.seen, [])

    def test_assistant_worker_rejects_changed_executor_instead_of_rewriting_record(self):
        with patch.object(self.service, "_launch"):
            run = self.service.submit(self.workbench["id"], {"question": "普通问题"})
        self.store.mutate_run(run["id"], lambda r: r.update(agent="math_agent"))
        with patch.object(self.service, "agent_factory") as factory:
            self.service._launch(run["id"])
            result = self.wait(run["id"])
            factory.assert_not_called()
        self.assertEqual(result["status"], "error")
        self.assertEqual(result["agent"], "math_agent")
        self.assertIn("未切换", result["error"])
        self.assertEqual(self.seen, [])

    def test_interrupted_assistant_chat_resumes_explicit_executor_and_history(self):
        first = self.service.submit(self.workbench["id"], {"question": "保留普通会话历史"})
        self.wait(first["id"])
        with patch.object(self.service, "_launch"):
            run = self.service.submit(self.workbench["id"], {"question": "继续之前的聊天"})
        self.store.recover_interrupted()
        self.store.update_session(self.workbench["id"], {"agent": "math_agent"})
        self.service.control(run["id"], "resume")
        result = self.wait(run["id"])
        self.assertEqual(result["status"], "done")
        self.assertEqual(result["agent"], "comm_agent")
        self.assertIn("保留普通会话历史", self.seen[-1][1])
        messages = self.store.entries(self.workbench["id"], "message")
        self.assertEqual(len(messages), 4)
        self.assertTrue(all(m["skill_id"] is None for m in messages))

    def test_seven_roles_are_explicitly_reachable(self):
        from core.research_service import AGENT_LABELS
        for name in AGENT_LABELS:
            session = self.store.create_session(self.project["id"], name, "agent", name)
            run = self.service.submit(session["id"], {"question": "请给出专业建议"})
            result = self.wait(run["id"])
            self.assertEqual(result["result"]["agent"], name)

    def test_pause_resume_and_cancel(self):
        entered, release = threading.Event(), threading.Event()
        def block(agent, prompt):
            entered.set()
            release.wait(4)
        self.handler = block
        run = self.submit()
        self.assertTrue(entered.wait(3))
        paused = self.service.control(run["id"], "pause")
        self.assertEqual(paused["status"], "pause_requested")
        release.set()
        self.wait(run["id"], lambda r: r["status"] == "paused")
        self.service.control(run["id"], "resume")
        self.assertEqual(self.wait(run["id"])["status"], "done")
        entered.clear(); release.clear()
        run = self.submit()
        self.assertTrue(entered.wait(3))
        self.service.control(run["id"], "cancel")
        release.set()
        self.assertEqual(self.wait(run["id"])["status"], "cancelled")
        self.assertFalse(any(m["role"] == "assistant" and m["run_id"] == run["id"]
                             for m in self.store.entries(self.session["id"], "message")))

    def test_expensive_tool_approval_rejection_prevents_execution(self):
        executed = []
        def compute(agent, prompt):
            before_tool("run_python", {"code": "print(1)"}, agent.name)
            executed.append(True)
        self.handler = compute
        run = self.submit()
        pending = self.wait(run["id"], lambda r: r["status"] == "waiting_approval")
        approval = pending["approvals"][0]
        self.assertEqual(approval["kind"], "compute")
        self.assertEqual(executed, [])
        self.service.decide(run["id"], approval["id"], "reject", {"note": "不要运行"})
        self.assertEqual(self.wait(run["id"])["status"], "cancelled")
        self.assertEqual(executed, [])
        self.assertEqual(len(self.store.entries(run["id"], "decision")), 1)
        with self.assertRaises(WorkspaceError):
            self.service.decide(run["id"], approval["id"], "approve", {})

    def test_budget_gates_before_request_and_records_approval(self):
        raw = self.store.create_run(self.session["id"], {"question": "预算", "max_model_calls": 1})
        context = RunContext(self.service, raw["id"])
        agent = FakeAgent("comm_agent", self.seen)
        first = threading.Event()
        def call_twice():
            with execution_scope(context):
                agent.think("首次")
                first.set()
                agent.think("第二次")
        thread = threading.Thread(target=call_twice)
        thread.start()
        self.assertTrue(first.wait(3))
        run = self.wait(raw["id"], lambda r: r["status"] == "waiting_approval")
        self.assertEqual(len(self.seen), 1)
        self.service.decide(raw["id"], run["approvals"][0]["id"], "approve", {"note": "同意预算"})
        thread.join(4)
        self.assertFalse(thread.is_alive())
        self.assertEqual(len(self.seen), 2)
        self.assertIn("同意预算", self.seen[-1][1])
        requests = [e["data"] for e in self.store.entries(raw["id"], "evidence")
                    if e["kind"] == "model_request"]
        self.assertEqual(requests[-1]["prompt_sha256"],
                         hashlib.sha256(self.seen[-1][1].encode()).hexdigest())
        self.store.finish_run(raw["id"], "done", result={"answer": "完成"})

    def test_research_wires_checkpoints_and_does_not_fake_score(self):
        seen = []
        class Pipeline:
            def __init__(self, orch, agents):
                pass
            def run(self, topic, **kwargs):
                seen.append(kwargs["checkpoint"])
                kwargs["on_checkpoint"]({"stage": 1, "plan": {"topic": topic}})
                return {"topic": topic, "verdict": "【通过】", "experts": [], "claims": [],
                        "render_complete": True}
        auto = self.store.create_session(self.project["id"], "自动", "auto")
        with patch("core.research_service.ResearchPipeline", Pipeline):
            run = self.service.submit(auto["id"], {"question": "研究课题"})
            result = self.wait(run["id"])
        self.assertEqual(result["checkpoint"]["stage"], 1)
        self.assertEqual(result["result"]["evaluation"]["status"], "not_evaluated")
        self.assertIsNone(result["result"]["evaluation"]["score"])

    def test_failed_render_retains_checkpoint_and_can_resume(self):
        seen = []
        class Pipeline:
            def __init__(self, orch, agents):
                pass
            def run(self, topic, **kwargs):
                stage = kwargs["checkpoint"].get("stage", 0)
                seen.append(stage)
                done = stage == 5
                kwargs["on_checkpoint"]({"stage": 6 if done else 5})
                return {"topic": topic, "verdict": "【通过】", "experts": [],
                        "render_complete": done, "report_path": ""}
        auto = self.store.create_session(self.project["id"], "报告恢复", "auto")
        with patch("core.research_service.ResearchPipeline", Pipeline):
            run = self.service.submit(auto["id"], {"question": "保留已完成工作"})
            failed = self.wait(run["id"])
            self.assertEqual(failed["status"], "error")
            self.assertEqual(failed["checkpoint"]["stage"], 5)
            self.assertFalse(failed["result"]["render_complete"])
            self.assertEqual(len(self.store.entries(auto["id"], "message")), 1)
            self.service.control(run["id"], "resume")
            restored = self.wait(run["id"])
        self.assertEqual(restored["status"], "done")
        self.assertTrue(restored["result"]["render_complete"])
        self.assertEqual(seen, [0, 5])
        self.assertEqual(len(self.store.entries(auto["id"], "message")), 2)

    def test_interrupted_chat_resume_no_duplicate_user_message(self):
        run = self.store.create_run(self.session["id"], {"question": "继续任务"})
        self.store.recover_interrupted()
        self.service.control(run["id"], "resume")
        self.assertEqual(self.wait(run["id"])["status"], "done")
        self.assertEqual(len(self.store.entries(self.session["id"], "message")), 2)

    def test_api_validation_isolation_and_mode_change(self):
        base = "/api/workspace"
        self.assertEqual(self.client.post(base + "/projects", json=[]).status_code, 400)
        self.assertEqual(self.client.post(base + "/projects", json={"title": 1}).status_code, 400)
        self.assertEqual(self.client.post(base + "/projects", json={"title": "x"},
                                         headers={"Origin": "https://untrusted.invalid"}).status_code, 403)
        url = base + "/sessions/" + self.workbench["id"]
        self.assertEqual(self.client.post(url + "/runs", json={"question": "x", "max_model_calls": True}).status_code, 400)
        self.assertEqual(self.client.post(url + "/runs", json={"question": []}).status_code, 400)
        self.assertEqual(self.client.post(url + "/runs", json={"question": "x", "use_web": "false"}).status_code, 400)
        self.assertEqual(self.client.patch(url, json={"mode": "agent"}).status_code, 400)
        changed = self.client.patch(url, json={"mode": "agent", "agent": "verify_agent"})
        self.assertEqual(changed.status_code, 200)
        response = self.client.post(url + "/runs", json={"question": "请检查材料"})
        self.assertEqual(response.status_code, 202)
        run = self.wait(response.json["id"])
        self.assertEqual(run["result"]["agent"], "verify_agent")
        self.assertEqual(self.client.get(base + "/sessions/missing/messages").status_code, 404)
        other = self.store.create_session(self.project["id"], "隔离", "assistant")
        self.assertEqual(self.client.get(base + "/sessions/" + other["id"] + "/messages").json["messages"], [])

    def test_sse_ids_and_reconnect(self):
        run = self.submit()
        self.wait(run["id"])
        url = "/api/workspace/runs/" + run["id"] + "/events"
        stream = self.client.get(url).data.decode()
        ids = [int(line[4:]) for line in stream.splitlines() if line.startswith("id: ")]
        self.assertEqual(ids, sorted(set(ids)))
        self.assertGreater(len(ids), 3)
        resumed = self.client.get(url, headers={"Last-Event-ID": str(ids[1])}).data.decode()
        again = [int(line[4:]) for line in resumed.splitlines() if line.startswith("id: ")]
        self.assertEqual(again, ids[2:])
        self.assertIn('"event": "end"', stream)
        self.assertEqual(self.client.get(url + "?after=bad").status_code, 400)

    def test_pagination_rejects_sqlite_integer_overflow(self):
        run = self.submit()
        self.wait(run["id"])
        base = "/api/workspace/"
        urls = [base + "sessions/" + self.session["id"] + "/messages"]
        urls += [base + "runs/" + run["id"] + "/" + kind
                 for kind in ("events", "evidence", "decisions")]
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url + "?after=9223372036854775808").status_code, 400)
                self.assertEqual(self.client.get(url + "?after=9223372036854775807").status_code, 200)
                self.assertEqual(self.client.get(url, headers={"Last-Event-ID": "9223372036854775808"}).status_code, 400)

    def test_simultaneous_reports_keep_distinct_download_contents(self):
        from core import report, report_latex
        output = Path(self.tmp.name) / "outputs"
        barrier = threading.Barrier(2)
        def render(topic):
            barrier.wait(timeout=5)
            kwargs = {"topic": topic, "plan": {"topic": topic, "angles": []},
                      "literature": "", "experts": [], "verdict": "【通过】",
                      "output_dir": str(output)}
            return {"report_path": report.generate_research_report(**kwargs),
                    "tex_path": report_latex.generate_latex_report(**kwargs, compile_pdf=False)}
        with patch.object(report, "datetime") as html_clock, patch.object(report_latex, "datetime") as tex_clock:
            html_clock.now.return_value = tex_clock.now.return_value = datetime(2026, 10, 24, 12)
            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(render, ("独立课题甲", "独立课题乙")))
        self.assertNotEqual(results[0]["report_path"], results[1]["report_path"])
        self.assertNotEqual(Path(results[0]["tex_path"]).parent, Path(results[1]["tex_path"]).parent)
        for i, result in enumerate(results):
            session = self.store.create_session(self.project["id"], "报告会话")
            run = self.store.create_run(session["id"], {"question": "报告"})
            with patch("core.research_service.__file__", str(Path(self.tmp.name) / "core" / "research_service.py")):
                result["artifacts"] = self.service._artifacts(result)
            self.store.finish_run(run["id"], "done", result=result)
            for artifact in result["artifacts"]:
                url = "/api/workspace/runs/" + run["id"] + "/artifacts/" + artifact["id"]
                with patch("web.routes.workspace.PROJECT_ROOT", self.tmp.name):
                    response = self.client.get(url)
                    try:
                        self.assertEqual(response.status_code, 200)
                        content = response.data
                    finally:
                        response.close()
                self.assertEqual(hashlib.sha256(content).hexdigest(), artifact["sha256"])
                self.assertIn(("独立课题甲", "独立课题乙")[i], content.decode())
                self.assertNotIn(("独立课题乙", "独立课题甲")[i], content.decode())

    def test_error_does_not_expose_gateway_secret(self):
        def fail(agent, prompt):
            raise RuntimeError("secret=do-not-publish")
        self.handler = fail
        run = self.submit()
        result = self.wait(run["id"])
        self.assertEqual(result["status"], "error")
        self.assertNotIn("do-not-publish", json.dumps(result, ensure_ascii=False))

    def test_invalid_artifact_cannot_read_arbitrary_file(self):
        run = self.submit()
        self.wait(run["id"])
        self.assertEqual(self.client.get("/api/workspace/runs/" + run["id"] + "/artifacts/config.json").status_code, 404)

    def test_legacy_report_routes_cannot_download_workspace_database(self):
        report = Path(self.tmp.name) / "research_safe.html"
        report.write_text("<p>离线报告</p>", encoding="utf-8")
        with patch("web.routes.report.OUTPUTS_DIR", self.tmp.name):
            for action in ("view", "download"):
                self.assertEqual(self.client.get("/reports/" + action + "/workspace.sqlite3").status_code, 404)
                response = self.client.get("/reports/" + action + "/research_safe.html")
                try:
                    self.assertEqual(response.status_code, 200)
                    self.assertIn("离线报告", response.data.decode())
                finally:
                    response.close()

    def test_disabled_web_search_cannot_execute(self):
        from tools import registry
        run = self.store.create_run(self.session["id"], {"question": "只查本地", "use_web": False})
        context = RunContext(self.service, run["id"])
        with patch.dict(registry._REGISTRY["search_papers"], {"handler": unittest.mock.Mock()}):
            with execution_scope(context):
                result = registry.execute("search_papers", {"query": "LDPC"}, "comm_agent")
            self.assertFalse(result["ok"])
            registry._REGISTRY["search_papers"]["handler"].assert_not_called()
        self.store.finish_run(run["id"], "done", result={"answer": "完成"})

    def test_skill_compute_approval_and_guidance(self):
        def compute(agent, prompt):
            before_tool("run_python", {"code": "1"}, agent.name)
            request = prepare_model(agent, "计算后继续")
            self.assertIn("保留单位", request)
        self.handler = compute
        run = self.submit_skill("simulation")
        state = self.wait(run["id"], lambda r: r["status"] == "waiting_approval")
        url = "/api/workspace/runs/" + run["id"] + "/approvals/" + state["approvals"][0]["id"]
        revised = {"topic": "人工课题", "angles": [{"question": "新子问题", "expert": "math"}]}
        self.assertEqual(self.client.post(url, json={"action": [], "plan": revised}).status_code, 400)
        self.assertEqual(self.client.post(url, json={"action": "approve", "plan": revised}).status_code, 400)
        self.assertEqual(self.client.post(url, json={"action": "approve", "note": "保留单位"}).status_code, 200)
        result = self.wait(run["id"])
        self.assertEqual(result["status"], "done")
        self.assertEqual(result["result"]["skill_id"], "simulation")
        self.assertEqual(len(self.store.entries(run["id"], "decision")), 1)

    def test_cancel_pending_approval_does_not_hang(self):
        self.handler = lambda agent, prompt: before_tool("run_python", {"code": "1"}, agent.name)
        run = self.submit()
        self.wait(run["id"], lambda r: r["status"] == "waiting_approval")
        self.service.control(run["id"], "cancel")
        self.assertEqual(self.wait(run["id"])["status"], "cancelled")

    def test_legacy_pipeline_adapter_and_scientific_verdict(self):
        from web.routes.pipeline import _verdict_level
        self.assertEqual(_verdict_level("【通过】\\n\\n【人工注记（不改变科学校验结论）】\\n不通过".replace("\\n", "\n")), "pass")
        class Pipeline:
            def __init__(self, orch, agents):
                pass
            def run(self, topic, **kwargs):
                kwargs["on_progress"](1, "规划", "start")
                kwargs["on_progress"](1, "规划", "done")
                return {"topic": topic, "verdict": "【通过】", "experts": [], "elapsed": 1,
                        "report_path": "research_test.html", "render_complete": True}
        with patch("core.research_service.ResearchPipeline", Pipeline):
            response = self.client.post("/api/pipeline/start", json={"topic": "测试课题", "latex": False})
            self.assertEqual(response.status_code, 200)
            run_id = response.json["task_id"]
            self.wait(run_id)
        result = self.client.get("/api/pipeline/result/" + run_id).json
        self.assertEqual(result["report_name"], "research_test.html")
        self.assertEqual(result["verdict_level"], "pass")
        stream = self.client.get("/api/pipeline/progress/" + run_id).data.decode()
        self.assertIn('"report_name": "research_test.html"', stream)
        self.assertIn('"event": "end"', stream)

    def submit_skill(self, skill_id="protocol_analysis", inputs=None, **options):
        return self.service.submit(self.workbench["id"], {
            "skill_id": skill_id, "inputs": inputs or {"objective": "分析本次问题"},
            "use_web": False, **options})

    def test_channel_options_are_persisted_and_reach_agent(self):
        options = {"channel_model": "rayleigh", "method": "lmmse", "study_type": "design"}
        run = self.submit_skill("channel_estimation", {"objective": "设计信道估计实验", "research_options": options})
        result = self.wait(run["id"])
        self.assertEqual(result["status"], "done")
        self.assertEqual(result["input"]["inputs"]["research_options"], options)
        self.assertIn('"channel_model": "rayleigh"', self.seen[-1][1])
        self.assertIn('"method": "lmmse"', self.seen[-1][1])
        self.assertIn('不代表工具已支持或实验已执行', self.seen[-1][1])

    def test_all_skills_only_construct_selected_executor(self):
        from core.skills import SKILLS
        with patch("core.research_service.ResearchPipeline") as pipeline:
            for skill in SKILLS:
                with self.subTest(skill=skill["id"]):
                    with patch.object(self.service, "agent_factory", wraps=self.factory) as factory:
                        run = self.submit_skill(skill["id"], {"objective": "不要自动启动下一技能", "material": "人工指定材料"})
                        result = self.wait(run["id"])
                    factory.assert_called_once_with(["comm_agent"])
                    self.assertEqual(result["status"], "done")
                    self.assertEqual(result["agent"], "comm_agent")
                    self.assertEqual(result["result"]["tool_scope"], "comm_agent" if skill["agent"] == "lit_review_agent" else skill["agent"])
                    self.assertEqual(result["result"]["skill_id"], skill["id"])
                    self.assertEqual(result["result"]["evaluation"]["status"], "not_evaluated")
                    from core.skills import get_skill
                    self.assertEqual(result["metadata"]["skill"]["version"], get_skill(skill["id"])["version"])
                    self.assertEqual(result["model_calls"], 1)
                    self.assertEqual(result["checkpoint"]["stage"], 1)
            pipeline.assert_not_called()
        self.assertEqual(len(self.store.list_runs(session_id=self.workbench["id"])), len(SKILLS))
        self.assertEqual(len(self.seen), len(SKILLS))
        messages = self.store.entries(self.workbench["id"], "message")
        self.assertTrue(all(m["skill_id"] for m in messages))

    def test_skill_api_rejects_implicit_routing_and_bad_inputs_without_writes(self):
        url = "/api/workspace/sessions/" + self.workbench["id"] + "/runs"
        valid = {"skill_id": "protocol_analysis", "inputs": {"objective": "明确目标"}}
        invalid = [
            {}, {"operation": "skill", "question": "未选择技能"},
            {"operation": "research", "question": "整条研究"},
            {**valid, "operation": "research"},
            {**valid, "operation": "chat", "question": "不能混入技能"},
            {"question": "不能暗中换专家", "agent": "sim_agent"},
            {"question": "不能带技能输入", "inputs": {}},
            {"question": "无效选择", "skill_id": None},
            {"question": "无效操作", "operation": []},
            {"question": "无效操作", "operation": None},
            {**valid, "agent": "sim_agent"}, {**valid, "question": "第二目标"},
            {**valid, "latex": True}, {**valid, "skill_id": []},
            {**valid, "skill_id": "missing"}, {**valid, "inputs": []},
            {**valid, "inputs": {"objective": "  "}},
            {**valid, "inputs": {"objective": "长" * 2001}},
            {**valid, "inputs": {"objective": "目标", "material": "长" * 20001}},
            {**valid, "inputs": {"objective": "目标", "agent": "sim_agent"}},
            {**valid, "inputs": {"objective": "目标", "source_run_ids": "file.txt"}},
            {**valid, "inputs": {"objective": "目标", "source_run_ids": [[]]}},
            {**valid, "inputs": {"objective": "目标", "source_run_ids": ["a" * 32] * 2}},
            {**valid, "use_web": "false"}, {**valid, "max_model_calls": True},
            {**valid, "max_model_calls": 501}, {**valid, "skill_id": "verification"},
            {**valid, "skill_id": "report_writing"},
        ]
        for payload in invalid:
            with self.subTest(payload=repr(payload)[:150]):
                response = self.client.post(url, json=payload)
                self.assertIn(response.status_code, (400, 404))
                with self.assertRaises(WorkspaceError):
                    self.service.submit(self.workbench["id"], payload)
        self.assertEqual(self.store.list_runs(session_id=self.workbench["id"]), [])
        self.assertEqual(self.store.entries(self.workbench["id"], "message"), [])
        self.assertEqual(self.seen, [])
        response = self.client.post(url, json=valid)
        self.assertEqual(response.status_code, 202)
        self.assertEqual(self.wait(response.json["id"])["status"], "done")

    def test_agent_and_auto_reject_skill_payloads(self):
        auto = self.store.create_session(self.project["id"], "自动", "auto")
        for session in (auto, self.session):
            url = "/api/workspace/sessions/" + session["id"] + "/runs"
            response = self.client.post(url, json={"skill_id": "simulation", "inputs": {"objective": "明确目标"}})
            self.assertEqual(response.status_code, 400)
        with self.assertRaises(WorkspaceError):
            self.submit(operation="research")
        with self.assertRaises(WorkspaceError):
            self.submit(agent="math_agent")

    def test_skill_context_contains_only_selected_sources_and_snapshots(self):
        first = self.submit_skill(inputs={"objective": "不要隐式携带上一任务", "material": "隐藏历史材料"})
        first = self.wait(first["id"])
        self.store.mutate_run(first["id"], lambda r: r["result"].update(answer="明确选中的来源正文"))
        second = self.submit_skill(inputs={"objective": "新的独立任务"})
        self.wait(second["id"])
        self.assertNotIn("明确选中的来源正文", self.seen[-1][1])
        self.assertIn("不要隐式携带上一任务", self.seen[-1][1])
        self.assertIn("保留单位和证据", self.seen[-1][1])
        with patch.object(self.service, "_launch"):
            third = self.submit_skill("verification", {"objective": "校验选定结果", "source_run_ids": [first["id"]]})
        snapshot = third["metadata"]["sources"][0]
        self.assertEqual(snapshot["content"]["answer"], "明确选中的来源正文")
        encoded = json.dumps(snapshot["content"], sort_keys=True, ensure_ascii=False)
        self.assertEqual(snapshot["sha256"], hashlib.sha256(encoded.encode()).hexdigest())
        self.store.mutate_run(first["id"], lambda r: r["result"].update(answer="后续变化不应污染已提交输入"))
        self.service._launch(third["id"])
        result = self.wait(third["id"])
        self.assertEqual(result["status"], "done")
        self.assertIn("明确选中的来源正文", self.seen[-1][1])
        self.assertNotIn("后续变化不应污染已提交输入", self.seen[-1][1])
        self.assertNotIn("隐藏历史材料", self.seen[-1][1])
        self.assertEqual(result["result"]["sources"][0]["sha256"], snapshot["sha256"])
        evidence = self.store.entries(third["id"], "evidence")
        self.assertTrue({"skill_invocation", "skill_result", "model_request", "agent_output"}
                        <= {e["kind"] for e in evidence})
        listing = self.client.get("/api/workspace/runs?session_id=" + self.workbench["id"]).json["runs"]
        self.assertEqual(listing[0]["skill_id"], "verification")

    def test_skill_sources_reject_foreign_pending_missing_and_oversized_results(self):
        other_project = self.store.create_project("另一个项目")
        other_session = self.store.create_session(other_project["id"], "隔离")
        foreign = self.store.create_run(other_session["id"], {"question": "不能跨项目读取"})
        self.store.finish_run(foreign["id"], "done", result={"answer": "外部项目材料"})
        pending = self.store.create_run(self.session["id"], {"question": "尚未完成"})
        url = "/api/workspace/sessions/" + self.workbench["id"] + "/runs"
        for source_id, status in ((foreign["id"], 403), (pending["id"], 409), ("0" * 32, 404)):
            response = self.client.post(url, json={"skill_id": "verification", "inputs": {
                "objective": "检查来源", "source_run_ids": [source_id]}})
            self.assertEqual(response.status_code, status)
        self.store.finish_run(pending["id"], "done", result={"answer": "长" * 60001})
        with self.assertRaises(WorkspaceError):
            self.submit_skill("verification", {"objective": "不得截断", "source_run_ids": [pending["id"]]})
        self.assertEqual(self.store.list_runs(session_id=self.workbench["id"]), [])
        self.assertEqual(self.store.entries(self.workbench["id"], "message"), [])

    def test_skill_can_explicitly_use_other_session_in_same_project(self):
        prior = self.submit(question="人主动选择的专家问答")
        self.wait(prior["id"])
        run = self.submit_skill("report_writing", {"objective": "整理这次问答", "source_run_ids": [prior["id"]]})
        result = self.wait(run["id"])
        self.assertEqual(result["status"], "done")
        self.assertIn("离线回答", self.seen[-1][1])
        self.assertEqual(result["result"]["sources"][0]["run_id"], prior["id"])

    def test_skill_unavailable_executor_does_not_fallback(self):
        for agents in ({}, {"math_agent": FakeAgent("math_agent", self.seen)}):
            with patch.object(self.service, "agent_factory", return_value=agents):
                run = self.submit_skill("math_derivation")
                result = self.wait(run["id"])
            self.assertEqual(result["status"], "error")
            self.assertIn("未切换", result["error"])
        self.assertEqual(self.seen, [])

    def test_skill_cannot_be_changed_during_running_task(self):
        entered, release = threading.Event(), threading.Event()
        self.handler = lambda agent, prompt: (entered.set(), release.wait(4))
        run = self.submit_skill()
        self.assertTrue(entered.wait(3))
        url = "/api/workspace/sessions/" + self.workbench["id"]
        try:
            self.assertEqual(self.client.patch(url, json={"mode": "auto"}).status_code, 409)
            response = self.client.post(url + "/runs", json={"skill_id": "simulation", "inputs": {"objective": "冲突任务"}})
            self.assertEqual(response.status_code, 409)
            self.service.control(run["id"], "cancel")
        finally:
            release.set()
        self.assertEqual(self.wait(run["id"])["status"], "cancelled")

    def test_skill_pause_cancel_and_restart_preserve_identity(self):
        entered, release = threading.Event(), threading.Event()
        self.handler = lambda agent, prompt: (entered.set(), release.wait(4))
        run = self.submit_skill("math_derivation")
        self.assertTrue(entered.wait(3))
        self.service.control(run["id"], "pause")
        release.set()
        self.wait(run["id"], lambda r: r["status"] == "paused")
        self.service.control(run["id"], "resume")
        self.assertEqual(self.wait(run["id"])["status"], "done")
        self.handler = lambda agent, prompt: before_tool("run_python", {"code": "1"}, agent.name)
        run = self.submit_skill("simulation")
        self.wait(run["id"], lambda r: r["status"] == "waiting_approval")
        self.service.control(run["id"], "cancel")
        self.assertEqual(self.wait(run["id"])["status"], "cancelled")
        self.handler = None
        with patch.object(self.service, "_launch"):
            interrupted = self.submit_skill("protocol_analysis")
        self.store.recover_interrupted()
        self.service.control(interrupted["id"], "resume")
        result = self.wait(interrupted["id"])
        self.assertEqual(result["status"], "done")
        self.assertEqual(result["skill_id"], "protocol_analysis")
        messages = [m for m in self.store.entries(self.workbench["id"], "message") if m["run_id"] == interrupted["id"]]
        self.assertEqual(len(messages), 2)

    def test_completed_skill_checkpoint_resume_does_not_call_model(self):
        from core.research_service import RunContext
        original = RunContext.checkpoint
        def interrupted(context, snapshot):
            original(context, snapshot)
            raise RuntimeError("模拟检查点保存后服务中断")
        with patch.object(RunContext, "checkpoint", interrupted):
            run = self.submit_skill("simulation")
            failed = self.wait(run["id"])
        self.assertEqual(failed["status"], "error")
        self.assertEqual(failed["checkpoint"]["stage"], 1)
        calls = len(self.seen)
        with patch.object(self.service, "agent_factory", side_effect=AssertionError("不应重新创建执行器")):
            self.service.control(run["id"], "resume")
            restored = self.wait(run["id"])
        self.assertEqual(restored["status"], "done")
        self.assertEqual(len(self.seen), calls)
        self.assertEqual(len(self.store.entries(self.workbench["id"], "message")), 2)

    def test_legacy_assistant_runs_cannot_resume_automatic_routing(self):
        for operation in (None, "chat", "skill", "research"):
            with self.subTest(operation=operation):
                payload = {"question": "旧的自动任务"}
                if operation:
                    payload["operation"] = operation
                run = self.store.create_run(self.workbench["id"], payload)
                # 旧助手可能既无固定执行器，也无显式 Skill 身份，不能猜测或迁移。
                self.store.mutate_run(run["id"], lambda r: r.update(agent=None))
                self.store.recover_interrupted()
                before = self.store.get_run(run["id"])
                with patch.object(self.service, "agent_factory") as factory:
                    with self.assertRaises(WorkspaceError):
                        self.service.control(run["id"], "resume")
                    factory.assert_not_called()
                self.assertEqual(self.store.get_run(run["id"]), before)
        self.assertEqual(self.seen, [])

    def test_assistant_resume_requires_consistent_explicit_identity(self):
        from core.skills import get_skill
        cases = (
            {"input": {"question": "旧任务"}, "agent": "comm_agent"},
            {"input": {"question": "旧任务", "skill_id": "math_derivation"},
             "metadata": {"skill": get_skill("math_derivation")},
             "agent": "math_agent", "skill_id": "math_derivation"},
            {"metadata": {"skill": get_skill("protocol_analysis")}},
            {"skill_id": "protocol_analysis"},
            {"agent": "math_agent"},
            {"checkpoint": {"stage": 2, "plan": {"topic": "旧研究"}}},
            {"input": {"question": "缺少技能快照", "operation": "skill", "skill_id": "simulation"}},
        )
        for changes in cases:
            with self.subTest(changes=changes):
                with patch.object(self.service, "_launch"):
                    run = self.service.submit(self.workbench["id"], {"question": "普通对话"})
                self.store.mutate_run(run["id"], lambda r: r.update(changes))
                self.store.recover_interrupted()
                before = self.store.get_run(run["id"])
                with self.assertRaises(WorkspaceError):
                    self.service.control(run["id"], "resume")
                self.assertEqual(self.store.get_run(run["id"]), before)
        self.assertEqual(self.seen, [])

    def test_skill_missing_answer_preserves_evidence_without_success(self):
        for answer in ("", "（工具调用次数已用完，模型仍请求工具，未获得最终回答）"):
            with patch("core.research_service.ask_with_tools", return_value=answer):
                run = self.submit_skill()
                result = self.wait(run["id"])
            self.assertEqual(result["status"], "error")
            self.assertIsNone(result["result"])
            self.assertEqual(result["checkpoint"], {})
            kinds = {e["kind"] for e in self.store.entries(run["id"], "evidence")}
            self.assertIn("skill_invocation", kinds)
            self.assertNotIn("skill_result", kinds)

    def test_skill_catalog_exposes_contract_without_claiming_live_availability(self):
        from core import config, providers
        with patch.object(config, "AGENTS", {"comm_agent": {"provider": "openai", "model": "offline", "apiKey": "catalog-secret"}}):
            response = self.client.get("/api/workspace/skills")
        self.assertEqual(response.status_code, 200)
        self.assertGreaterEqual(len(response.json["skills"]), 20)
        catalog = {s["id"]: s for s in response.json["skills"]}
        self.assertEqual(catalog["protocol_analysis"]["availability"]["status"], "configured")
        self.assertEqual(catalog["simulation"]["availability"]["status"], "configured")
        self.assertEqual(catalog["simulation"]["executor"], "科研主 Agent")
        self.assertFalse(catalog["protocol_analysis"]["availability"]["verified"])
        self.assertIn("anyOf", catalog["verification"]["input_schema"])
        self.assertNotIn("catalog-secret", response.data.decode())
        self.assertTrue(all(s["invocation"] == "human" and not s["automatic_followup"] for s in catalog.values()))
        self.assertEqual(self.client.get("/api/workspace/skills/literature_review").status_code, 200)
        self.assertEqual(self.client.get("/api/workspace/skills/missing").status_code, 404)
        with patch.object(config, "LLM", {}), patch.dict("os.environ", {}, clear=True):
            self.assertIsNotNone(providers.configuration_error({"provider": "openai", "model": "offline"}))
            self.assertIsNotNone(providers.configuration_error({"provider": "unknown", "apiKey": "secret"}))
        self.assertEqual(self.seen, [])

    def test_literature_skill_search_uses_objective_not_source_material(self):
        agent = FakeAgent("comm_agent", self.seen)
        papers = [{"source": "offline", "title": "真实测试文献", "authors": [], "year": 2026,
                   "doi": None, "url": "", "abstract": "用于离线验证的检索结果"}]
        with patch.object(self.service, "agent_factory", return_value={"comm_agent": agent}), \
                patch("tools.lit_tools.search_literature", return_value=papers) as search:
            run = self.submit_skill("literature_review", {"objective": "公开检索主题", "material": "内部未公开材料"}, use_web=True)
            result = self.wait(run["id"])
            search.assert_called_once_with("公开检索主题", max_results=5)
        self.assertEqual(result["status"], "done")
        self.assertIn("内部未公开材料", self.seen[-1][1])
        evidence = self.store.entries(run["id"], "evidence")
        self.assertTrue(any("真实测试文献" in json.dumps(e, ensure_ascii=False) for e in evidence))
        with patch.object(self.service, "agent_factory", return_value={"comm_agent": agent}), \
                patch("tools.lit_tools.search_literature", side_effect=AssertionError("禁止检索")) as search:
            run = self.submit_skill("literature_review")
            self.assertEqual(self.wait(run["id"])["status"], "done")
            search.assert_not_called()

    def test_skill_retries_are_explicitly_disabled(self):
        with patch("core.research_service.ask_with_tools", return_value="结果") as execute:
            run = self.submit_skill()
            self.wait(run["id"])
        self.assertEqual(execute.call_args.kwargs["max_retries"], 0)
        with patch("core.research_service.ask_with_tools", return_value="综述") as survey:
            run = self.submit_skill("literature_review")
            self.wait(run["id"])
        self.assertEqual(survey.call_args.kwargs["max_retries"], 0)

    def test_approval_and_decision_events_roll_back_together(self):
        run = self.store.create_run(self.workbench["id"], {"question": "审批事务"})
        self.store.mutate_run(run["id"], lambda r: r.update(status="waiting_approval", approvals=[{
            "id": "approval", "key": "compute", "kind": "compute", "status": "pending"}]))
        original = self.store._append
        for failed_kind in ("decision", "event"):
            def fail(connection, owner_id, kind, payload):
                if kind == failed_kind:
                    raise RuntimeError("模拟磁盘写入失败")
                return original(connection, owner_id, kind, payload)
            with patch.object(self.store, "_append", side_effect=fail):
                with self.assertRaises(RuntimeError):
                    self.service.decide(run["id"], "approval", "approve", {"note": "不能部分提交"})
            current = self.store.get_run(run["id"])
            self.assertEqual(current["status"], "waiting_approval")
            self.assertEqual(current["approvals"][0]["status"], "pending")
            self.assertEqual(self.store.entries(run["id"], "decision"), [])
            self.assertEqual(self.store.entries(run["id"], "event"), [])
        self.service.decide(run["id"], "approval", "approve", {})
        self.assertEqual(len(self.store.entries(run["id"], "decision")), 1)
        self.assertEqual(len(self.store.entries(run["id"], "event")), 1)
        self.store.finish_run(run["id"], "cancelled")

    def test_source_images_stay_in_evidence_not_model_text(self):
        source = self.store.create_run(self.session["id"], {"question": "含图片的研究"})
        self.store.finish_run(source["id"], "done", result={"experts": [{
            "expert": "sim", "answer": "短正文", "images": ["base64" * 20000], "sim_stdout": "实际输出"}]})
        run = self.submit_skill("report_writing", {"objective": "引用仿真", "source_run_ids": [source["id"]]})
        result = self.wait(run["id"])
        self.assertEqual(result["status"], "done")
        self.assertIn("短正文", self.seen[-1][1])
        self.assertIn("实际输出", self.seen[-1][1])
        self.assertNotIn("base64", self.seen[-1][1])
        self.assertEqual(result["result"]["sources"][0]["content_scope"], "text_without_images")
        self.assertTrue(self.store.get_run(source["id"])["result"]["experts"][0]["images"])

    def test_truncated_model_results_are_not_completed_skills(self):
        from core import providers
        from core.agent_node import AgentNode
        cases = (
            ("openai", {"choices": [{"message": {"content": "部分推导"}, "finish_reason": "length"}],
                        "usage": {"completion_tokens": 12}}, "length"),
            ("anthropic", {"content": [{"type": "text", "text": "部分推导"}], "stop_reason": "max_tokens",
                           "usage": {"output_tokens": 12}}, "max_tokens"),
        )
        for kind, response, reason in cases:
            with self.subTest(kind=kind):
                agent = AgentNode.__new__(AgentNode)
                agent.name, agent.agent_version = "comm_agent", "offline"
                agent._provider = providers.build_provider("comm_agent", {
                    "provider": kind, "model": "offline", "apiKey": "test-only"})
                with patch.object(self.service, "agent_factory", return_value={"comm_agent": agent}), \
                        patch("core.providers._post_json", return_value=response) as request:
                    run = self.submit_skill("math_derivation")
                    result = self.wait(run["id"])
                    request.assert_called_once()
                self.assertEqual(result["status"], "error")
                self.assertIn("长度上限", result["error"])
                self.assertEqual(result["checkpoint"], {})
                self.assertIsNone(result["result"])
                evidence = [e for e in self.store.entries(run["id"], "evidence") if e["kind"] == "model_incomplete"]
                self.assertEqual(evidence[0]["data"]["content"], "部分推导")
                self.assertEqual(evidence[0]["data"]["reason"], reason)
                self.assertFalse(any(m["role"] == "assistant" and m["run_id"] == run["id"]
                                     for m in self.store.entries(self.workbench["id"], "message")))

    def test_capabilities_no_network_or_credentials(self):
        response = self.client.get("/api/workspace/capabilities")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json["modes"]), 3)
        assistant = next(mode for mode in response.json["modes"] if mode["id"] == "assistant")
        self.assertEqual(assistant["operation"], "chat")
        self.assertEqual(assistant["operations"], ["chat", "skill"])
        self.assertIn("加号", assistant["description"])
        self.assertEqual(len(response.json["agents"]), 11)
        self.assertNotIn("apiKey", response.data.decode())
        self.assertEqual(self.seen, [])


if __name__ == "__main__":
    unittest.main()
