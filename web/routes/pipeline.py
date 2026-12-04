"""科研页面沿用原接口，任务交由持久化运行服务管理。"""
import re
from flask import Blueprint, jsonify, render_template, request

from core.skills import normalize_run_input
from core.workspace import WorkspaceError
from web.routes.workspace import (check_origin, cursor, event_response, get_service,
                                  json_body, legacy_artifacts, text)


pipeline_bp = Blueprint("pipeline", __name__)


def _verdict_level(verdict):
    from core.verdict import verdict_level
    return verdict_level(verdict)


@pipeline_bp.errorhandler(WorkspaceError)
def pipeline_error(error):
    return jsonify({"error": str(error)}), error.status


@pipeline_bp.route("/research")
def research_page():
    return render_template("pipeline.html")


@pipeline_bp.route("/api/pipeline/start", methods=["POST"])
def start_pipeline():
    check_origin()
    data = json_body()
    topic = text(data, "topic", 2000)
    service = get_service()
    payload = normalize_run_input({**data, "question": topic, "operation": "research",
                                   "latex": data.get("latex", True)}, {"mode": "auto", "agent": None})
    project_id = data.get("project_id")
    if project_id is not None:
        if not isinstance(project_id, str) or not re.fullmatch(r"[0-9a-f]{32}", project_id):
            raise WorkspaceError("项目标识无效。")
        project = service.store.get_project(project_id)
    else:
        if payload.get("use_project_memory") or payload.get("use_project_knowledge"):
            raise WorkspaceError("使用已有项目记忆或资料时，请先选择项目。")
        project = service.store.create_project(topic[:120])
    session = service.store.create_session(project["id"], topic[:120], "auto")
    run = service.submit(session["id"], payload)
    return jsonify({"task_id": run["id"], "project_id": project["id"], "session_id": session["id"]})


@pipeline_bp.route("/api/pipeline/progress/<task_id>")
def pipeline_progress(task_id):
    after, _ = cursor()
    return event_response(get_service(), task_id, after, legacy=True)


@pipeline_bp.route("/api/pipeline/result/<task_id>")
def pipeline_result(task_id):
    task = get_service().store.get_run(task_id)
    if task["status"] in {"error", "cancelled", "interrupted"}:
        return jsonify({"status": "error", "message": task.get("error") or "任务已停止。"})
    if task["status"] != "done":
        return jsonify({"status": "running", "run_status": task["status"],
                        "approvals": task["approvals"]})
    result = task["result"] or {}
    verdict = result.get("verdict", "") or ""
    return jsonify({
        "status": "done", "topic": result.get("topic"),
        "verdict_level": _verdict_level(verdict), "verdict": verdict[:200],
        "elapsed": result.get("elapsed"), "experts_count": len(result.get("experts", [])),
        **legacy_artifacts(result),
    })
