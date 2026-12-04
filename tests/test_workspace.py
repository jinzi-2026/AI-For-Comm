"""Offline workspace contract tests: python -B tests/test_workspace.py."""

import importlib.util
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
import socket
import sqlite3
import tempfile
import threading
import unittest
from unittest import mock


# Load only this standard-library module, not application configuration or models.
MODULE_PATH = Path(__file__).resolve().parents[1] / "core" / "workspace.py"
spec = importlib.util.spec_from_file_location("offline_workspace", MODULE_PATH)
workspace = importlib.util.module_from_spec(spec)
spec.loader.exec_module(workspace)
WorkspaceStore = workspace.WorkspaceStore
WorkspaceError = workspace.WorkspaceError


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.network = mock.patch.object(socket, "socket", side_effect=AssertionError("network forbidden"))
        self.network.start()
        self.addCleanup(self.network.stop)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "nested workspace" / "data" / "workspace.sqlite3"
        self.store = WorkspaceStore(self.path)

    def assert_status(self, status, function, *args, **kwargs):
        with self.assertRaises(WorkspaceError) as caught:
            function(*args, **kwargs)
        self.assertEqual(status, caught.exception.status)
        return caught.exception

    def session(self, project=None, **kwargs):
        project = project or self.store.create_project("通信研究", "离线项目")
        return self.store.create_session(project["id"], "测试会话", **kwargs)

    def make_run(self, session=None, **kwargs):
        session = session or self.session(**kwargs)
        return self.store.create_run(session["id"], {"question": "研究信道容量"})

    def assert_timestamp(self, value):
        self.assertIsNotNone(datetime.fromisoformat(value).tzinfo)

    def test_error_contract(self):
        error = WorkspaceError("bad input")
        self.assertEqual(400, error.status)
        self.assertEqual("bad input", str(error))
        self.assertEqual(409, WorkspaceError("conflict", status=409).status)

    def test_project_contract_and_sorting(self):
        self.assertTrue(self.path.is_file())
        self.assertEqual([], self.store.list_projects())
        with mock.patch.object(workspace, "_now", return_value="2026-01-01T00:00:00.000000+00:00"):
            first = self.store.create_project("项目一")
        with mock.patch.object(workspace, "_now", return_value="2026-01-02T00:00:00.000000+00:00"):
            second = self.store.create_project("项目二", "说明")
        self.assertEqual({"id", "title", "description", "created_at", "updated_at"}, set(first))
        self.assertEqual("", first["description"])
        self.assertEqual(first["created_at"], first["updated_at"])
        self.assert_timestamp(first["created_at"])
        self.assertEqual(first, self.store.get_project(id=first["id"]))
        self.assertEqual([second, first], self.store.list_projects())
        first["title"] = "not saved"
        self.assertEqual("项目一", self.store.get_project(first["id"])["title"])

    def test_session_contract_and_modes(self):
        project = self.store.create_project("project")
        self.assertEqual([], self.store.list_sessions(project["id"]))
        session = self.session(project)
        self.assertEqual({"id", "project_id", "title", "mode", "agent", "created_at", "updated_at"},
                         set(session))
        self.assertEqual("assistant", session["mode"])
        self.assertIsNone(session["agent"])
        self.assertEqual(project["id"], session["project_id"])
        self.assertEqual(session, self.store.get_session(id=session["id"]))
        self.assert_timestamp(session["created_at"])
        for mode, agent in (("auto", None), ("assistant", "optional"), ("agent", "custom-agent")):
            with self.subTest(mode=mode):
                made = self.session(project, mode=mode, agent=agent)
                self.assertEqual((mode, agent), (made["mode"], made["agent"]))
        for mode, agent in (("invalid", None), ("AGENT", "x"), ("agent", None),
                            ("agent", ""), ("agent", " \t\n")):
            with self.subTest(mode=mode, agent=agent):
                self.assert_status(400, self.session, project, mode=mode, agent=agent)
        self.assertEqual(4, len(self.store.list_sessions(project["id"])))

    def test_missing_and_wrong_type_parents(self):
        project = self.store.create_project("p")
        session = self.session(project)
        run = self.make_run(session)
        operations = [
            (self.store.get_project, ("missing",)),
            (self.store.get_session, ("missing",)),
            (self.store.get_run, ("missing",)),
            (self.store.get_project, (session["id"],)),
            (self.store.get_session, (run["id"],)),
            (self.store.get_run, (project["id"],)),
            (self.store.create_session, ("missing", "s")),
            (self.store.create_session, (session["id"], "s")),
            (self.store.create_run, ("missing", {"question": "q"})),
            (self.store.create_run, (project["id"], {"question": "q"})),
            (self.store.list_sessions, ("missing",)),
            (self.store.list_runs, ("missing",)),
            (self.store.list_runs, (None, "missing")),
            (self.store.update_session, ("missing", {"title": "s"})),
            (self.store.mutate_run, ("missing", lambda run: None)),
            (self.store.finish_run, ("missing", "done")),
            (self.store.append, ("missing", "event", {})),
            (self.store.append, (project["id"], "message", {})),
            (self.store.entries, ("missing", "event")),
            (self.store.entries, (project["id"], "message")),
        ]
        for function, args in operations:
            with self.subTest(function=function.__name__, args=args):
                self.assert_status(404, function, *args)

    def test_update_session_fields_validation_and_order(self):
        project = self.store.create_project("p")
        first = self.session(project)
        second = self.session(project)
        with mock.patch.object(workspace, "_now", return_value="2100-01-01T00:00:00.000000+00:00"):
            changed = self.store.update_session(first["id"], {
                "title": "新标题", "mode": "agent", "agent": "custom-agent",
            })
        self.assertEqual(first["created_at"], changed["created_at"])
        self.assertNotEqual(first["updated_at"], changed["updated_at"])
        self.assertEqual(("新标题", "agent", "custom-agent"),
                         (changed["title"], changed["mode"], changed["agent"]))
        self.assertEqual([changed, second], self.store.list_sessions(project["id"]))
        for changes in ({"mode": "invalid"}, {"agent": ""}, {"agent": None},
                        {"project_id": "missing"}, {"id": "changed"},
                        {"created_at": "changed"}, {"title": "partial", "extra": 1}):
            with self.subTest(changes=changes):
                self.assert_status(400, self.store.update_session, first["id"], changes)
                self.assertEqual(changed, self.store.get_session(first["id"]))
        changed = self.store.update_session(first["id"], {"mode": "auto", "agent": None})
        self.assertEqual("auto", changed["mode"])
        self.assertIsNone(changed["agent"])

    def test_active_statuses_block_session_edits_and_new_runs(self):
        session = self.session()
        run = self.make_run(session)
        for status in (*workspace._RECOVERABLE_STATUSES, "future_active_status"):
            with self.subTest(status=status):
                self.store.mutate_run(run["id"], lambda item: item.update(status=status))
                self.assert_status(409, self.store.update_session, session["id"], {"title": "blocked"})
                self.assert_status(409, self.store.create_run, session["id"], {"question": "blocked"})
                self.assertEqual(session, self.store.get_session(session["id"]))
        self.assertEqual(1, len(self.store.entries(session["id"], "message")))

    def test_terminal_statuses_release_session(self):
        session = self.session()
        for status in workspace.TERMINAL_STATUSES:
            with self.subTest(status=status):
                run = self.make_run(session)
                self.store.finish_run(run["id"], status)
                updated = self.store.update_session(session["id"], {"title": status})
                self.assertEqual(status, updated["title"])
        self.assertEqual("queued", self.make_run(session)["status"])

    def test_run_shape_session_snapshot_and_user_message(self):
        session = self.session(mode="agent", agent="researcher")
        payload = {"question": "研究 UTF-8 容量", "mode": "auto", "agent": "ignored",
                   "metadata": {"nested": [1, True, None]}, "session_id": "ignored"}
        run = self.store.create_run(session["id"], payload)
        expected = {
            "id": run["id"], "project_id": session["project_id"], "session_id": session["id"],
            "mode": "agent", "agent": "researcher", "skill_id": None, "input": payload, "status": "queued",
            "created_at": run["created_at"], "updated_at": run["created_at"],
            "started_at": None, "finished_at": None, "result": None, "error": None,
            "checkpoint": {}, "control": None, "model_calls": 0,
            "usage": [], "approvals": [], "metadata": {},
        }
        self.assertEqual(expected, run)
        self.assertEqual(run, self.store.get_run(id=run["id"]))
        self.assert_timestamp(run["created_at"])
        messages = self.store.entries(session["id"], "message")
        self.assertEqual(1, len(messages))
        self.assertEqual({"role", "content", "run_id", "skill_id", "seq", "created_at"}, set(messages[0]))
        self.assertEqual(("user", payload["question"], run["id"]),
                         (messages[0]["role"], messages[0]["content"], messages[0]["run_id"]))
        payload["metadata"]["nested"].append("not saved")
        self.assertEqual([1, True, None], self.store.get_run(run["id"])["input"]["metadata"]["nested"])
        self.store.finish_run(run["id"], "cancelled")
        self.store.update_session(session["id"], {"mode": "assistant", "agent": None})
        snapshot = self.store.get_run(run["id"])
        self.assertEqual(("agent", "researcher"), (snapshot["mode"], snapshot["agent"]))

    def test_assistant_run_executor_follows_explicit_operation_not_session_residue(self):
        for selected in (None, "lit_review_agent", "math_agent"):
            with self.subTest(session_agent=selected):
                session = self.session(agent=selected)
                chat = self.store.create_run(session["id"], {"operation": "chat", "question": "普通对话"})
                self.assertEqual("comm_agent", chat["agent"])
                self.assertIsNone(chat["skill_id"])
                self.assertEqual({}, chat["metadata"])
                self.store.finish_run(chat["id"], "done", {"answer": "聊天回答", "agent": chat["agent"]})
                skill = self.store.create_run(session["id"], {
                    "operation": "skill", "skill_id": "math_derivation", "question": "仅执行推导",
                }, metadata={"skill": {"id": "math_derivation", "agent": "math_agent", "version": "1.0.0"}})
                self.assertEqual("math_agent", skill["agent"])
                self.assertEqual("math_derivation", skill["skill_id"])
                self.store.finish_run(skill["id"], "done", {"answer": "推导结果"})
                last = self.store.create_run(session["id"], {"operation": "chat", "question": "解释推导"})
                self.assertEqual("comm_agent", last["agent"])
                self.store.finish_run(last["id"], "done", {"answer": "普通解释"})
                reopened = WorkspaceStore(self.path)
                self.assertEqual(last["agent"], reopened.get_run(last["id"])["agent"])
                self.assertEqual([None, None, "math_derivation", "math_derivation", None, None],
                                 [m["skill_id"] for m in reopened.entries(session["id"], "message")])
                self.assertEqual(selected, reopened.get_session(session["id"])["agent"])

    def test_chat_metadata_cannot_choose_executor_or_label_messages_as_skill(self):
        session = self.session(agent="sim_agent")
        run = self.store.create_run(session["id"], {
            "operation": "chat", "question": "聊天", "skill_id": "simulation",
        }, metadata={"skill": {"id": "simulation", "agent": "sim_agent"}})
        self.assertEqual("comm_agent", run["agent"])
        self.assertIsNone(run["skill_id"])
        self.store.finish_run(run["id"], "done", {"answer": "回答", "skill_id": "simulation"})
        self.assertTrue(all(m["skill_id"] is None for m in self.store.entries(session["id"], "message")))

    def test_legacy_assistant_without_operation_is_not_reclassified_in_storage(self):
        session = self.session()
        run = self.make_run(session)
        self.assertIsNone(run["agent"])
        self.assertNotIn("operation", run["input"])
        self.store.recover_interrupted()
        restored = WorkspaceStore(self.path).get_run(run["id"])
        self.assertEqual("interrupted", restored["status"])
        self.assertIsNone(restored["agent"])
        self.assertNotIn("operation", restored["input"])
        self.assertEqual({}, restored["metadata"])

    def test_project_session_and_message_isolation(self):
        first = self.session()
        same_project = self.session(self.store.get_project(first["project_id"]))
        other_project = self.session()
        runs = [self.make_run(session) for session in (first, same_project, other_project)]
        for run in runs:
            self.store.finish_run(run["id"], "done", {"answer": run["session_id"]})
        self.assertEqual(3, len(self.store.list_runs()))
        self.assertEqual({runs[0]["id"], runs[1]["id"]},
                         {r["id"] for r in self.store.list_runs(project_id=first["project_id"])})
        self.assertEqual([self.store.get_run(runs[0]["id"])],
                         self.store.list_runs(session_id=first["id"]))
        self.assertEqual([], self.store.list_runs(project_id=first["project_id"],
                                                  session_id=other_project["id"]))
        self.assertEqual(2, len(self.store.list_sessions(first["project_id"])))
        for session, run in zip((first, same_project, other_project), runs):
            messages = self.store.entries(session["id"], "message")
            self.assertEqual(["user", "assistant"], [m["role"] for m in messages])
            self.assertEqual({run["id"]}, {m["run_id"] for m in messages})
            self.assertEqual(session["id"], messages[1]["content"])
            self.assertEqual([], self.store.entries(run["id"], "message"))

    def test_create_run_and_message_rollback_together(self):
        session = self.session()
        append = self.store._append

        def fail_after_insert(*args):
            append(*args)
            raise RuntimeError("message failure")

        with mock.patch.object(self.store, "_append", side_effect=fail_after_insert):
            with self.assertRaisesRegex(RuntimeError, "message failure"):
                self.make_run(session)
        self.assertEqual([], self.store.list_runs())
        self.assertEqual([], self.store.entries(session["id"], "message"))
        self.assertEqual("queued", self.make_run(session)["status"])

    def create_run_race(self, multiple_stores):
        session = self.session()
        workers = 12
        stores = [WorkspaceStore(self.path) if multiple_stores else self.store for _ in range(workers)]
        barrier = threading.Barrier(workers)

        def attempt(index):
            barrier.wait(timeout=30)
            try:
                return stores[index].create_run(session["id"], {"question": str(index)})
            except WorkspaceError as error:
                return error.status

        with ThreadPoolExecutor(max_workers=workers) as executor:
            outcomes = list(executor.map(attempt, range(workers)))
        successes = [value for value in outcomes if isinstance(value, dict)]
        self.assertEqual(1, len(successes))
        self.assertEqual([409] * (workers - 1), [v for v in outcomes if isinstance(v, int)])
        self.assertEqual(successes, self.store.list_runs(session_id=session["id"]))
        messages = self.store.entries(session["id"], "message")
        self.assertEqual(1, len(messages))
        self.assertEqual(successes[0]["id"], messages[0]["run_id"])
        self.assertEqual(successes[0]["input"]["question"], messages[0]["content"])

    def test_create_run_race_shared_store(self):
        self.create_run_race(multiple_stores=False)

    def test_create_run_race_independent_stores(self):
        self.create_run_race(multiple_stores=True)

    def test_global_eight_run_limit_is_atomic(self):
        sessions = [self.session() for _ in range(12)]
        stores = [self.store, WorkspaceStore(self.path), WorkspaceStore(self.path)]
        barrier = threading.Barrier(len(sessions))

        def attempt(index):
            barrier.wait(timeout=30)
            try:
                return stores[index % len(stores)].create_run(sessions[index]["id"], {"question": str(index)})
            except WorkspaceError as error:
                return error.status

        with ThreadPoolExecutor(max_workers=len(sessions)) as executor:
            outcomes = list(executor.map(attempt, range(len(sessions))))
        successes = [v for v in outcomes if isinstance(v, dict)]
        self.assertEqual(8, len(successes))
        self.assertEqual([429] * 4, [v for v in outcomes if isinstance(v, int)])
        self.assertEqual(8, len(self.store.list_runs()))
        failed = [s for s, outcome in zip(sessions, outcomes) if outcome == 429]
        for session in failed:
            self.assertEqual([], self.store.entries(session["id"], "message"))
        self.assert_status(409, self.store.create_run, successes[0]["session_id"], {"question": "again"})
        self.store.finish_run(successes[0]["id"], "cancelled")
        self.assertEqual("queued", self.make_run(failed[0])["status"])

    def test_mutate_run_persists_nested_changes_and_ignores_return(self):
        run = self.make_run()

        def change(item):
            item["checkpoint"]["step"] = {"index": 2}
            item["approvals"].append({"id": "approval-1", "decision": "approved"})
            item["usage"].append({"input_tokens": 3, "output_tokens": 5})
            item["metadata"]["worker"] = "local"
            item["model_calls"] += 1
            item["status"] = "running"
            item["started_at"] = "2026-01-01T00:00:00+00:00"
            item["control"] = "pause"
            item["updated_at"] = "ignored"
            return {"ignored": True}

        with mock.patch.object(workspace, "_now", return_value="2100-01-01T00:00:00.000000+00:00"):
            changed = self.store.mutate_run(run["id"], change)
        self.assertEqual(changed, self.store.get_run(run["id"]))
        self.assertEqual(run["created_at"], changed["created_at"])
        self.assertEqual("2100-01-01T00:00:00.000000+00:00", changed["updated_at"])
        self.assertEqual({"step": {"index": 2}}, changed["checkpoint"])
        self.assertEqual(1, changed["model_calls"])
        self.assertEqual("approved", changed["approvals"][0]["decision"])
        self.assertEqual("running", changed["status"])
        changed["checkpoint"].clear()
        self.assertEqual({"step": {"index": 2}}, self.store.get_run(run["id"])["checkpoint"])

    def test_mutate_rollback_on_callback_and_serialization_error(self):
        run = self.make_run()

        def fail(item):
            item["checkpoint"]["partial"] = True
            item["status"] = "done"
            raise RuntimeError("callback failed")

        with self.assertRaisesRegex(RuntimeError, "callback failed"):
            self.store.mutate_run(run["id"], fail)
        self.assertEqual(run, self.store.get_run(run["id"]))
        with self.assertRaises(TypeError):
            self.store.mutate_run(run["id"], lambda item: item.update(checkpoint={"set": {1, 2}}))
        self.assertEqual(run, self.store.get_run(run["id"]))
        self.assert_status(409, self.store.create_run, run["session_id"], {"question": "blocked"})

    def test_concurrent_mutations_do_not_lose_updates(self):
        run = self.make_run()
        stores = [WorkspaceStore(self.path) for _ in range(8)]
        barrier = threading.Barrier(len(stores))

        def increment(store):
            barrier.wait(timeout=30)
            for _ in range(10):
                store.mutate_run(run["id"], lambda item: item.update(model_calls=item["model_calls"] + 1))

        with ThreadPoolExecutor(max_workers=len(stores)) as executor:
            list(executor.map(increment, stores))
        self.assertEqual(80, self.store.get_run(run["id"])["model_calls"])

    def test_finish_done_answer_fallbacks_and_idempotence(self):
        session = self.session()
        cases = [({"answer": "answer", "verdict": "ignored"}, "answer"),
                 ({"answer": "", "verdict": "verdict"}, "verdict"),
                 ({"answer": None, "verdict": ""}, "研究任务已完成"),
                 ({}, "研究任务已完成"), (None, "研究任务已完成")]
        for index, (result, content) in enumerate(cases):
            with self.subTest(result=result):
                run = self.make_run(session)
                finished = self.store.finish_run(run["id"], "done", result=result)
                self.assertEqual("done", finished["status"])
                self.assertEqual(result, finished["result"])
                self.assertIsNone(finished["error"])
                self.assertEqual(finished["updated_at"], finished["finished_at"])
                self.assert_timestamp(finished["finished_at"])
                for repeat in workspace.TERMINAL_STATUSES:
                    self.assertEqual(finished, self.store.finish_run(run["id"], repeat,
                                                                     {"answer": "replacement"}, "replacement"))
                messages = self.store.entries(session["id"], "message")
                self.assertEqual(2 * (index + 1), len(messages))
                self.assertEqual(("assistant", content, run["id"]),
                                 (messages[-1]["role"], messages[-1]["content"], messages[-1]["run_id"]))

    def test_finish_other_terminal_statuses_never_append_assistant(self):
        for status in ("error", "cancelled", "interrupted"):
            with self.subTest(status=status):
                run = self.make_run()
                result = {"partial": [1, 2]}
                finished = self.store.finish_run(run["id"], status, result, "failure detail")
                self.assertEqual(status, finished["status"])
                self.assertEqual(result, finished["result"])
                self.assertEqual("failure detail", finished["error"])
                self.assertEqual(finished, self.store.finish_run(run["id"], "done", {"answer": "too late"}))
                self.assertEqual(1, len(self.store.entries(run["session_id"], "message")))
        run = self.make_run()
        self.assert_status(400, self.store.finish_run, run["id"], "running")
        self.assertEqual(run, self.store.get_run(run["id"]))

    def test_finish_and_assistant_message_rollback_together(self):
        run = self.make_run()
        append = self.store._append

        def fail_after_insert(*args):
            append(*args)
            raise RuntimeError("message failure")

        with mock.patch.object(self.store, "_append", side_effect=fail_after_insert):
            with self.assertRaises(RuntimeError):
                self.store.finish_run(run["id"], "done", {"answer": "answer"})
        self.assertEqual(run, self.store.get_run(run["id"]))
        self.assertEqual(1, len(self.store.entries(run["session_id"], "message")))
        self.store.finish_run(run["id"], "done", {"answer": "answer"})
        self.assertEqual(2, len(self.store.entries(run["session_id"], "message")))

    def test_concurrent_finishes_append_only_one_assistant(self):
        run = self.make_run()
        stores = [WorkspaceStore(self.path) for _ in range(8)]
        barrier = threading.Barrier(len(stores))

        def finish(store):
            barrier.wait(timeout=30)
            return store.finish_run(run["id"], "done", {"answer": "once"})

        with ThreadPoolExecutor(max_workers=len(stores)) as executor:
            results = list(executor.map(finish, stores))
        self.assertTrue(all(result == results[0] for result in results))
        self.assertEqual(2, len(self.store.entries(run["session_id"], "message")))

    def test_append_reserved_fields_sequences_and_stream_isolation(self):
        run = self.make_run()
        other = self.make_run()
        payload = {"seq": 999999, "created_at": "forged", "type": "progress", "data": {"percent": 25}}
        event = self.store.append(run["id"], "event", payload)
        evidence = self.store.append(run["id"], "evidence", {"source": "离线证据"})
        other_event = self.store.append(other["id"], "event", {"type": "other"})
        next_event = self.store.append(run["id"], "event", {"type": "finished"})
        self.assertIsInstance(event["seq"], int)
        self.assertNotEqual(999999, event["seq"])
        self.assertNotEqual("forged", event["created_at"])
        self.assert_timestamp(event["created_at"])
        self.assertEqual(999999, payload["seq"])
        self.assertLess(event["seq"], evidence["seq"])
        self.assertLess(evidence["seq"], other_event["seq"])
        self.assertLess(other_event["seq"], next_event["seq"])
        self.assertEqual([event, next_event], self.store.entries(run["id"], "event"))
        self.assertEqual([next_event], self.store.entries(run["id"], "event", after=event["seq"]))
        self.assertEqual([event], self.store.entries(run["id"], "event", limit=1))
        self.assertEqual([evidence], self.store.entries(run["id"], "evidence"))
        self.assertEqual([other_event], self.store.entries(other["id"], "event"))
        self.assertEqual([], self.store.entries(run["id"], "event", after=next_event["seq"]))
        event["data"]["percent"] = -1
        self.assertEqual(25, self.store.entries(run["id"], "event")[0]["data"]["percent"])

    def test_entries_pagination_default_and_maximum(self):
        session = self.session()
        for index in range(1001):
            self.store.append(session["id"], "event", {"index": index})
        first = self.store.entries(session["id"], "event")
        self.assertEqual(200, len(first))
        self.assertEqual(list(range(200)), [entry["index"] for entry in first])
        largest = self.store.entries(session["id"], "event", limit=5000)
        self.assertEqual(1000, len(largest))
        self.assertEqual(largest, self.store.entries(session["id"], "event", limit=1000))
        final = self.store.entries(session["id"], "event", after=largest[-1]["seq"])
        self.assertEqual([1000], [entry["index"] for entry in final])
        collected = []
        cursor = 0
        while True:
            page = self.store.entries(session["id"], "event", after=cursor, limit=137)
            if not page:
                break
            collected.extend(page)
            cursor = page[-1]["seq"]
        self.assertEqual(list(range(1001)), [entry["index"] for entry in collected])
        sequences = [entry["seq"] for entry in collected]
        self.assertEqual(sorted(set(sequences)), sequences)
        for kwargs in ({"after": -1}, {"limit": 0}, {"limit": -1}):
            self.assert_status(400, self.store.entries, session["id"], "event", **kwargs)

    def test_persistence_reopen_and_no_implicit_recovery(self):
        run = self.make_run()
        changed = self.store.mutate_run(run["id"], lambda item: item.update(
            status="running", checkpoint={"next": "review"}, approvals=[{"decision": "approved"}],
        ))
        event = self.store.append(run["id"], "event", {"type": "progress"})
        evidence = self.store.append(run["id"], "evidence", {"title": "离线资料"})
        reopened = WorkspaceStore(self.path)
        self.assertEqual(changed, reopened.get_run(run["id"]))
        self.assertEqual(self.store.get_project(run["project_id"]), reopened.get_project(run["project_id"]))
        self.assertEqual(self.store.get_session(run["session_id"]), reopened.get_session(run["session_id"]))
        self.assertEqual([event], reopened.entries(run["id"], "event"))
        self.assertEqual([evidence], reopened.entries(run["id"], "evidence"))
        finished = reopened.finish_run(run["id"], "done", {"answer": "persistent"})
        self.assertEqual(finished, self.store.get_run(run["id"]))
        again = WorkspaceStore(self.path)
        self.assertEqual(finished, again.finish_run(run["id"], "done"))
        self.assertEqual(2, len(again.entries(run["session_id"], "message")))
        new_event = again.append(run["id"], "event", {"type": "after reopen"})
        self.assertGreater(new_event["seq"], evidence["seq"])

    def test_recovery_explicit_idempotent_and_preserves_data(self):
        recoverable = []
        for status in workspace._RECOVERABLE_STATUSES:
            run = self.make_run()
            changed = self.store.mutate_run(run["id"], lambda item: item.update(
                status=status, checkpoint={"step": status, "data": [1, 2]},
                approvals=[{"id": status, "decision": "approved", "note": "保留"}],
                metadata={"resume": True}, usage=[{"tokens": 7}], model_calls=2,
                started_at="2026-01-01T00:00:00+00:00", control="pause",
            ))
            recoverable.append(changed)
        terminal = []
        for status in workspace.TERMINAL_STATUSES:
            run = self.make_run()
            terminal.append(self.store.finish_run(run["id"], status, {"answer": "already finished"}, "old"))
        unknown = self.make_run()
        unknown = self.store.mutate_run(unknown["id"], lambda item: item.update(status="future_status"))
        reopened = WorkspaceStore(self.path)
        for run in recoverable:
            self.assertEqual(run, reopened.get_run(run["id"]))
        self.assertEqual(6, reopened.recover_interrupted())
        self.assertEqual(0, reopened.recover_interrupted())
        for before in recoverable:
            after = reopened.get_run(before["id"])
            self.assertEqual("interrupted", after["status"])
            self.assertIn("恢复", after["error"])
            self.assert_timestamp(after["finished_at"])
            self.assertEqual(after["updated_at"], after["finished_at"])
            for key in set(before) - {"status", "finished_at", "updated_at", "error"}:
                self.assertEqual(before[key], after[key], key)
            self.assertEqual(1, len(reopened.entries(before["session_id"], "message")))
            self.assertEqual(after, reopened.finish_run(before["id"], "done", {"answer": "late"}))
        for before in terminal + [unknown]:
            self.assertEqual(before, reopened.get_run(before["id"]))
        self.assertEqual("queued", self.make_run(self.store.get_session(recoverable[0]["session_id"]))["status"])

    def test_recovery_rolls_back_all_runs_on_failure(self):
        runs = [self.make_run(), self.make_run()]
        save = self.store._save
        calls = 0

        def failing_save(*args):
            nonlocal calls
            result = save(*args)
            calls += 1
            if calls == 2:
                raise RuntimeError("recovery failed")
            return result

        with mock.patch.object(self.store, "_save", side_effect=failing_save):
            with self.assertRaisesRegex(RuntimeError, "recovery failed"):
                self.store.recover_interrupted()
        self.assertEqual(runs, [self.store.get_run(run["id"]) for run in runs])
        self.assertEqual(2, self.store.recover_interrupted())

    def test_connections_foreign_keys_timeout_and_cleanup(self):
        with self.store._connection(write=True) as connection:
            self.assertEqual(1, connection.execute("PRAGMA foreign_keys").fetchone()[0])
            self.assertGreater(connection.execute("PRAGMA busy_timeout").fetchone()[0], 0)
            self.assertTrue(connection.in_transaction)
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute(
                    "INSERT INTO workspace_entries (owner_id, kind, created_at, data) VALUES (?, ?, ?, ?)",
                    ("missing", "event", "now", "{}"),
                )
        with self.assertRaises(sqlite3.ProgrammingError):
            connection.execute("SELECT 1")
        with self.assertRaisesRegex(RuntimeError, "rollback"):
            with self.store._connection(write=True) as another:
                self.assertIsNot(connection, another)
                raise RuntimeError("rollback")
        with self.assertRaises(sqlite3.ProgrammingError):
            another.execute("SELECT 1")
        self.assertIsNotNone(self.store.create_project("connection remains usable"))

    def test_ids_and_text_are_bound_data_not_paths_or_sql(self):
        text = "../outside/'; DROP TABLE workspace_objects; -- 中文"
        project = self.store.create_project(text, text)
        session = self.store.create_session(project["id"], text)
        run = self.store.create_run(session["id"], {"question": text})
        event = self.store.append(run["id"], text, {"content": text})
        self.assertEqual(text, self.store.get_project(project["id"])["title"])
        self.assertEqual(text, self.store.get_session(session["id"])["title"])
        self.assertEqual(text, self.store.entries(session["id"], "message")[0]["content"])
        self.assertEqual([event], self.store.entries(run["id"], text))
        for id in (text, "../../outside", "' OR 1=1 --", "C:/outside/workspace"):
            self.assert_status(404, self.store.get_run, id)
            self.assert_status(404, self.store.get_session, id)
            self.assert_status(404, self.store.append, id, "event", {})
        self.assertEqual([self.path], [path for path in Path(self.temp.name).rglob("*") if path.is_file()])
        self.assertEqual(1, len(self.store.list_projects()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
