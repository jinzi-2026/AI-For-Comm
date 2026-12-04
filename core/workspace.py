"""独立于模型配置的本地工作区持久化。"""

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


ASSISTANT_CHAT_AGENT = "comm_agent"
TERMINAL_STATUSES = ("done", "error", "cancelled", "interrupted")
_RECOVERABLE_STATUSES = (
    "queued", "running", "paused", "pause_requested", "waiting_approval", "cancelling",
)
_TERMINAL_PARAMS = ", ".join("?" for _ in TERMINAL_STATUSES)
_RECOVERABLE_PARAMS = ", ".join("?" for _ in _RECOVERABLE_STATUSES)
_RECOVERY_HINT = "应用重启导致任务中断，可根据保留的检查点和审批记录恢复任务。"


class WorkspaceError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _json(value):
    return json.dumps(value, ensure_ascii=False)


class WorkspaceStore:
    """每次操作独占连接；启动恢复由应用显式触发。"""

    def __init__(self, path):
        self.path = Path(path).expanduser().resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection(write=True) as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS workspace_objects (
                    id TEXT PRIMARY KEY,
                    kind TEXT NOT NULL CHECK (kind IN ('project', 'session', 'run')),
                    parent_id TEXT REFERENCES workspace_objects(id),
                    project_id TEXT REFERENCES workspace_objects(id),
                    status TEXT,
                    updated_at TEXT NOT NULL,
                    data TEXT NOT NULL
                )
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS workspace_objects_parent
                ON workspace_objects(kind, parent_id, updated_at)
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS workspace_objects_project
                ON workspace_objects(kind, project_id, updated_at)
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS workspace_objects_status
                ON workspace_objects(kind, status)
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS workspace_objects_updated
                ON workspace_objects(kind, updated_at)
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS workspace_entries (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    owner_id TEXT NOT NULL REFERENCES workspace_objects(id),
                    kind TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    data TEXT NOT NULL
                )
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS workspace_entries_owner_kind
                ON workspace_entries(owner_id, kind, seq)
            """)

    @contextmanager
    def _connection(self, write=False):
        connection = sqlite3.connect(str(self.path), timeout=30, isolation_level=None)
        try:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("PRAGMA busy_timeout = 30000")
            connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            try:
                yield connection
                connection.commit()
            except BaseException:
                connection.rollback()
                raise
        finally:
            connection.close()

    @staticmethod
    def _get(connection, id, kind):
        row = connection.execute(
            "SELECT data FROM workspace_objects WHERE id = ? AND kind = ?", (id, kind),
        ).fetchone()
        if row is None:
            label = {"project": "项目", "session": "会话", "run": "任务"}[kind]
            raise WorkspaceError(f"{label}不存在", 404)
        return json.loads(row["data"])

    @staticmethod
    def _check_owner(connection, owner_id):
        row = connection.execute(
            "SELECT id FROM workspace_objects WHERE id = ? AND kind IN ('run', 'session')",
            (owner_id,),
        ).fetchone()
        if row is None:
            raise WorkspaceError("所属会话或任务不存在", 404)

    @staticmethod
    def _insert(connection, kind, record, parent_id=None):
        connection.execute(
            """INSERT INTO workspace_objects
               (id, kind, parent_id, project_id, status, updated_at, data)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (record["id"], kind, parent_id, record.get("project_id"),
             record.get("status"), record["updated_at"], _json(record)),
        )

    @staticmethod
    def _save(connection, id, record, now=None):
        record["updated_at"] = now or _now()
        connection.execute(
            "UPDATE workspace_objects SET data = ?, status = ?, updated_at = ? WHERE id = ?",
            (_json(record), record.get("status"), record["updated_at"], id),
        )
        return record

    @staticmethod
    def _active_session(connection, session_id):
        return connection.execute(
            f"""SELECT id FROM workspace_objects
                WHERE kind = 'run' AND parent_id = ?
                AND status NOT IN ({_TERMINAL_PARAMS}) LIMIT 1""",
            (session_id, *TERMINAL_STATUSES),
        ).fetchone() is not None

    @staticmethod
    def _validate_mode(mode, agent):
        if mode not in ("agent", "assistant", "auto"):
            raise WorkspaceError("mode 必须为 agent、assistant 或 auto")
        if mode == "agent" and (not isinstance(agent, str) or not agent.strip()):
            raise WorkspaceError("agent 模式需要非空 agent")

    @staticmethod
    def _append(connection, owner_id, kind, payload):
        data = {key: value for key, value in payload.items() if key not in ("seq", "created_at")}
        created_at = _now()
        cursor = connection.execute(
            "INSERT INTO workspace_entries (owner_id, kind, created_at, data) VALUES (?, ?, ?, ?)",
            (owner_id, kind, created_at, _json(data)),
        )
        return {**data, "seq": cursor.lastrowid, "created_at": created_at}

    def create_project(self, title, description=""):
        with self._connection(write=True) as connection:
            now = _now()
            project = {"id": uuid4().hex, "title": title, "description": description,
                       "created_at": now, "updated_at": now}
            self._insert(connection, "project", project)
            return project

    def get_project(self, id):
        with self._connection() as connection:
            return self._get(connection, id, "project")

    def list_projects(self):
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT data FROM workspace_objects WHERE kind = 'project' ORDER BY updated_at DESC, id DESC",
            ).fetchall()
            return [json.loads(row["data"]) for row in rows]

    def create_session(self, project_id, title, mode="assistant", agent=None):
        with self._connection(write=True) as connection:
            self._get(connection, project_id, "project")
            self._validate_mode(mode, agent)
            now = _now()
            session = {"id": uuid4().hex, "project_id": project_id, "title": title,
                       "mode": mode, "agent": agent, "created_at": now, "updated_at": now}
            self._insert(connection, "session", session, project_id)
            return session

    def get_session(self, id):
        with self._connection() as connection:
            return self._get(connection, id, "session")

    def list_sessions(self, project_id):
        with self._connection() as connection:
            self._get(connection, project_id, "project")
            rows = connection.execute(
                """SELECT data FROM workspace_objects WHERE kind = 'session' AND parent_id = ?
                   ORDER BY updated_at DESC, id DESC""", (project_id,),
            ).fetchall()
            return [json.loads(row["data"]) for row in rows]

    def update_session(self, id, changes):
        with self._connection(write=True) as connection:
            session = self._get(connection, id, "session")
            if self._active_session(connection, id):
                raise WorkspaceError("会话有未结束的任务，不能修改", 409)
            if set(changes) - {"title", "mode", "agent"}:
                raise WorkspaceError("仅允许修改 title、mode、agent")
            session.update(changes)
            self._validate_mode(session["mode"], session["agent"])
            return self._save(connection, id, session)

    def create_run(self, session_id, payload, *, metadata=None):
        with self._connection(write=True) as connection:
            session = self._get(connection, session_id, "session")
            if self._active_session(connection, session_id):
                raise WorkspaceError("会话已有未结束的任务", 409)
            active = connection.execute(
                f"""SELECT COUNT(*) FROM workspace_objects WHERE kind = 'run'
                    AND status NOT IN ({_TERMINAL_PARAMS})""", TERMINAL_STATUSES,
            ).fetchone()[0]
            if active >= 8:
                raise WorkspaceError("同时运行的任务最多为 8 个", 429)
            now = _now()
            metadata = metadata or {}
            operation = payload.get("operation")
            skill = (metadata.get("skill") or {}) if operation == "skill" else {}
            agent = skill.get("agent", session["agent"])
            if session["mode"] == "assistant" and (operation == "chat" or metadata.get("assistant_executor") == ASSISTANT_CHAT_AGENT):
                agent = ASSISTANT_CHAT_AGENT
            run = {
                "id": uuid4().hex, "project_id": session["project_id"], "session_id": session_id,
                "mode": session["mode"], "agent": agent,
                "skill_id": payload.get("skill_id") if operation == "skill" else None, "input": payload,
                "status": "queued", "created_at": now, "updated_at": now,
                "started_at": None, "finished_at": None, "result": None, "error": None,
                "checkpoint": {}, "control": None, "model_calls": 0, "usage": [],
                "approvals": [], "metadata": metadata,
            }
            self._insert(connection, "run", run, session_id)
            self._append(connection, session_id, "message", {
                "role": "user", "content": payload["question"], "run_id": run["id"],
                "skill_id": run["skill_id"],
            })
            return run

    def get_run(self, id):
        with self._connection() as connection:
            return self._get(connection, id, "run")

    def list_runs(self, project_id=None, session_id=None):
        with self._connection() as connection:
            conditions = ["kind = 'run'"]
            parameters = []
            if project_id is not None:
                self._get(connection, project_id, "project")
                conditions.append("project_id = ?")
                parameters.append(project_id)
            if session_id is not None:
                self._get(connection, session_id, "session")
                conditions.append("parent_id = ?")
                parameters.append(session_id)
            rows = connection.execute(
                "SELECT data FROM workspace_objects WHERE " + " AND ".join(conditions)
                + " ORDER BY updated_at DESC, id DESC", parameters,
            ).fetchall()
            return [json.loads(row["data"]) for row in rows]

    def mutate_run(self, id, fn):
        """Apply a pure in-place callback in a transaction; it must not call the store."""
        with self._connection(write=True) as connection:
            run = self._get(connection, id, "run")
            fn(run)
            return self._save(connection, id, run)

    def decide(self, id, approval_id, action, response):
        with self._connection(write=True) as connection:
            run = self._get(connection, id, "run")
            item = next((a for a in run["approvals"] if a["id"] == approval_id), None)
            if item is None:
                raise WorkspaceError("请示不存在。", 404)
            if item["status"] != "pending" or run["status"] in TERMINAL_STATUSES or run["control"] == "cancel":
                raise WorkspaceError("请示已处理或任务已结束。", 409)
            if action not in ("approve", "reject"):
                raise WorkspaceError("决定必须为批准或拒绝。")
            if "plan" in response and item["kind"] != "plan":
                raise WorkspaceError("只有规划请示可以修改计划。")
            item.update(status="approved" if action == "approve" else "rejected",
                        response=response, decided_at=datetime.now(timezone.utc).timestamp())
            if action == "reject":
                run.update(control="cancel", status="cancelling")
            elif run["control"] != "pause" and not any(a["status"] == "pending" for a in run["approvals"]):
                run["status"] = "running"
            self._save(connection, id, run)
            self._append(connection, id, "decision", {
                "approval_id": approval_id, "action": action, "response": response,
            })
            self._append(connection, id, "event", {
                "event": "decision", "approval_id": approval_id, "action": action,
            })
            return run

    def append(self, owner_id, kind, payload):
        with self._connection(write=True) as connection:
            self._check_owner(connection, owner_id)
            return self._append(connection, owner_id, kind, payload)

    def entries(self, owner_id, kind, after=0, limit=200):
        if after < 0 or limit < 1:
            raise WorkspaceError("after 必须非负，limit 必须大于 0")
        limit = min(limit, 1000)
        with self._connection() as connection:
            self._check_owner(connection, owner_id)
            rows = connection.execute(
                """SELECT seq, created_at, data FROM workspace_entries
                   WHERE owner_id = ? AND kind = ? AND seq > ? ORDER BY seq ASC LIMIT ?""",
                (owner_id, kind, after, limit),
            ).fetchall()
            return [{**json.loads(row["data"]), "seq": row["seq"], "created_at": row["created_at"]}
                    for row in rows]

    def finish_run(self, id, status, result=None, error=None, error_code=None):
        if status not in TERMINAL_STATUSES:
            raise WorkspaceError("finish_run 仅接受终态")
        with self._connection(write=True) as connection:
            run = self._get(connection, id, "run")
            if run["status"] in TERMINAL_STATUSES:
                return run
            now = _now()
            run.update(status=status, finished_at=now, result=result, error=error)
            if error_code:
                run['error_code'] = error_code
            self._save(connection, id, run, now)
            if status == "done":
                answer = (result or {}).get("answer") or (result or {}).get("verdict") or "研究任务已完成"
                self._append(connection, run["session_id"], "message", {
                    "role": "assistant", "content": answer, "run_id": id,
                    "skill_id": run.get("skill_id"),
                })
            return run

    def recover_interrupted(self):
        """Interrupt recoverable active runs only when explicitly called at startup."""
        with self._connection(write=True) as connection:
            rows = connection.execute(
                f"""SELECT data FROM workspace_objects WHERE kind = 'run'
                    AND status IN ({_RECOVERABLE_PARAMS})""", _RECOVERABLE_STATUSES,
            ).fetchall()
            now = _now()
            for row in rows:
                run = json.loads(row["data"])
                run.update(status="interrupted", finished_at=now, error=_RECOVERY_HINT)
                self._save(connection, run["id"], run, now)
            return len(rows)
