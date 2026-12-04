"""项目、会话、后台运行与人工决定接口。"""
import copy
import json
from pathlib import Path
import threading
from urllib.parse import urlsplit

from flask import Blueprint, Response, current_app, jsonify, request, send_file

from core import config, local_assets, providers
from core.research_service import AGENT_LABELS, MODES, ResearchService, TERMINAL
from core.skills import SKILLS, get_skill
from core.workspace import WorkspaceError, WorkspaceStore
from tools.registry import tools_for, label
from web.routes.helpers import PROJECT_ROOT, create_agents


workspace_bp = Blueprint("workspace", __name__, url_prefix="/api/workspace")
_service_lock = threading.Lock()


def get_service():
    with _service_lock:
        service = current_app.extensions.get("research_service")
        if service is None:
            path = current_app.config.get("WORKSPACE_DB", str(Path(PROJECT_ROOT) / "outputs" / "workspaces.sqlite3"))
            store = WorkspaceStore(path)
            store.recover_interrupted()
            service = ResearchService(store, create_agents)
            current_app.extensions["research_service"] = service
        return service


def json_body():
    if not request.is_json:
        raise WorkspaceError("请求必须使用结构化数据。", 415)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise WorkspaceError("请求正文必须是对象。")
    return data


def text(data, key, maximum, default=None):
    value = data.get(key, default)
    if not isinstance(value, str) or (default is None and not value.strip()):
        raise WorkspaceError(f"{key} 必须是非空文本。")
    if len(value) > maximum:
        raise WorkspaceError(f"{key} 长度不能超过 {maximum} 字。")
    return value.strip()


def agent_name(value, required=False):
    if value is None and not required:
        return None
    if not isinstance(value, str) or value not in AGENT_LABELS:
        raise WorkspaceError("请选择已登记的智能体。")
    return value


def session_fields(data, partial=False):
    result = {}
    if not partial or "title" in data:
        result["title"] = text(data, "title", 120, "新会话") or "新会话"
    if not partial or "mode" in data:
        mode = data.get("mode", "assistant")
        if mode not in ("agent", "assistant", "auto"):
            raise WorkspaceError("会话模式无效。")
        result["mode"] = mode
    if not partial or "agent" in data:
        result["agent"] = agent_name(data.get("agent"), result.get("mode") == "agent")
    return result


def public_run(run):
    data = copy.deepcopy(run)
    data.pop("checkpoint", None)
    data["checkpoint_stage"] = run.get("checkpoint", {}).get("stage", 0)
    result = data.get("result")
    if result:
        for key in ("report_path", "tex_path", "pdf_path"):
            result.pop(key, None)
        for artifact in result.get("artifacts", []):
            artifact.pop("path", None)
            artifact["download_url"] = f"/api/workspace/runs/{run['id']}/artifacts/{artifact['id']}"
    return data


@workspace_bp.before_request
def check_origin():
    if request.method not in {"POST", "PATCH"}:
        return None
    origin = request.headers.get("Origin")
    if origin and urlsplit(origin).netloc != request.host:
        raise WorkspaceError("不接受跨站写入请求。", 403)
    return None


@workspace_bp.errorhandler(WorkspaceError)
def workspace_error(error):
    return jsonify({"error": str(error)}), error.status


def public_skill(skill_id):
    skill = get_skill(skill_id)
    name = skill["agent"]
    cfg = config.AGENTS.get(name)
    error = providers.configuration_error(cfg)
    skill["availability"] = {"status": "unconfigured" if error else "configured",
                             "reason": error or "配置齐全，尚未探测服务连接或计算依赖。", "verified": False}
    skill["tools"] = [{"id": n, "name": label(n)} for n in tools_for(name)]
    skill["controls"] = {"code_execution": "approval_required", "cancel": "cooperative",
                         "remote_tools": "provider_managed" if providers.is_platform(cfg) else "none",
                         "use_web_scope": "local_retrieval_only"}
    return skill


@workspace_bp.get("/skills")
def skills():
    return jsonify({"skills": [public_skill(s["id"]) for s in SKILLS]})


@workspace_bp.get("/skills/<skill_id>")
def skill_detail(skill_id):
    return jsonify(public_skill(skill_id))


@workspace_bp.get("/capabilities")
def capabilities():
    agents = []
    for name, title in AGENT_LABELS.items():
        cfg = config.AGENTS.get(name)
        available = providers.configuration_error(cfg) is None
        direct = bool(cfg) and not providers.is_platform(cfg)
        agents.append({"id": name, "name": title, "configured": available,
                       "tools": [{"id": n, "name": label(n)} for n in tools_for(name)],
                       "asset_tools": local_assets.tool_names_for(name) if direct else [],
                       "asset_catalog": local_assets.catalog_for(name) if direct else ""})
    return jsonify({"modes": MODES, "agents": agents,
                    "skills": [public_skill(s["id"]) for s in SKILLS],
                    "runtime": {"deployment": "single_process", "max_active_runs": 8,
                                "cancellation": "cooperative", "resume": "completed_stage",
                                "skill_resume": "completed_skill_or_restart",
                                "cost": "unknown_without_pricing", "authentication": "local_trusted_user"},
                    "limits": {"question": 2000, "history_turns": 20, "history_chars": 16000,
                               "skill_material": 20000, "skill_sources": 5, "skill_source_chars": 60000}})


@workspace_bp.route("/projects", methods=["GET", "POST"])
def projects():
    store = get_service().store
    if request.method == "GET":
        return jsonify({"projects": store.list_projects()})
    data = json_body()
    return jsonify(store.create_project(text(data, "title", 120),
                                        text(data, "description", 10000, ""))), 201


@workspace_bp.get("/projects/<project_id>")
def project_detail(project_id):
    return jsonify(get_service().store.get_project(project_id))


@workspace_bp.route("/projects/<project_id>/sessions", methods=["GET", "POST"])
def sessions(project_id):
    store = get_service().store
    store.get_project(project_id)
    if request.method == "GET":
        return jsonify({"sessions": store.list_sessions(project_id)})
    return jsonify(store.create_session(project_id, **session_fields(json_body()))), 201


@workspace_bp.route("/sessions/<session_id>", methods=["GET", "PATCH"])
def session_detail(session_id):
    service = get_service()
    if request.method == "PATCH":
        with service.condition:
            return jsonify(service.store.update_session(session_id, session_fields(json_body(), partial=True)))
    return jsonify(service.store.get_session(session_id))


def cursor():
    try:
        after = int(request.args.get("after", request.headers.get("Last-Event-ID", 0)))
        limit = int(request.args.get("limit", 200))
    except (TypeError, ValueError):
        raise WorkspaceError("分页游标必须为整数。") from None
    if not 0 <= after <= 9223372036854775807 or not 1 <= limit <= 1000:
        raise WorkspaceError("分页范围无效。")
    return after, limit


@workspace_bp.get("/sessions/<session_id>/messages")
def messages(session_id):
    store = get_service().store
    store.get_session(session_id)
    after, limit = cursor()
    return jsonify({"messages": store.entries(session_id, "message", after, limit)})


@workspace_bp.post("/sessions/<session_id>/runs")
def start_run(session_id):
    service = get_service()
    return jsonify(public_run(service.submit(session_id, json_body()))), 202


@workspace_bp.get("/runs")
def runs():
    store = get_service().store
    project_id, session_id = request.args.get("project_id"), request.args.get("session_id")
    if project_id:
        store.get_project(project_id)
    if session_id:
        store.get_session(session_id)
    result = []
    for run in store.list_runs(project_id=project_id, session_id=session_id):
        summary = {key: run[key] for key in ("id", "project_id", "session_id", "mode", "status",
                                             "created_at", "updated_at", "model_calls", "error")}
        summary.update(skill_id=run.get("skill_id"), agent=run["agent"], question=run["input"]["question"])
        result.append(summary)
    return jsonify({"runs": result})


@workspace_bp.get("/runs/<run_id>")
def run_detail(run_id):
    return jsonify(public_run(get_service().store.get_run(run_id)))


@workspace_bp.post("/runs/<run_id>/<action>")
def run_control(run_id, action):
    if action not in {"pause", "resume", "cancel"}:
        raise WorkspaceError("操作不存在。", 404)
    return jsonify(public_run(get_service().control(run_id, action)))


def event_response(service, run_id, after=0, legacy=False):
    service.store.get_run(run_id)

    def generate():
        index = after
        while True:
            with service.condition:
                entries = service.store.entries(run_id, "event", index, 1000)
                finished = service.store.get_run(run_id)["status"] in TERMINAL
                if not entries and not finished:
                    service.condition.wait(timeout=15)
                    entries = service.store.entries(run_id, "event", index, 1000)
                    finished = service.store.get_run(run_id)["status"] in TERMINAL
            for entry in entries:
                index = entry["seq"]
                payload = {k: v for k, v in entry.items() if k not in {"seq", "created_at"}}
                if legacy and payload["event"] == "complete":
                    run = service.store.get_run(run_id)
                    result = run.get("result") or {}
                    payload.update(legacy_artifacts(result))
                yield f"id: {index}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
            if finished and len(entries) < 1000:
                return
            if not entries:
                yield ": keep-alive\n\n"

    return Response(generate(), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


def legacy_artifacts(result):
    return {"report_name": (result.get("report_path") or "").replace("\\", "/").rsplit("/", 1)[-1],
            "tex_name": (result.get("tex_path") or "").replace("\\", "/").rsplit("outputs/", 1)[-1],
            "pdf_name": (result.get("pdf_path") or "").replace("\\", "/").rsplit("outputs/", 1)[-1]}


@workspace_bp.get("/runs/<run_id>/events")
def run_events(run_id):
    after, _ = cursor()
    service = get_service()
    service.store.get_run(run_id)
    if request.args.get("stream") == "false":
        _, limit = cursor()
        return jsonify({"events": service.store.entries(run_id, "event", after, limit)})
    return event_response(service, run_id, after)


@workspace_bp.get("/runs/<run_id>/evidence")
def run_evidence(run_id):
    store = get_service().store
    store.get_run(run_id)
    after, limit = cursor()
    return jsonify({"evidence": store.entries(run_id, "evidence", after, limit)})


@workspace_bp.get("/runs/<run_id>/decisions")
def run_decisions(run_id):
    store = get_service().store
    store.get_run(run_id)
    after, limit = cursor()
    return jsonify({"decisions": store.entries(run_id, "decision", after, limit)})


@workspace_bp.post("/runs/<run_id>/approvals/<approval_id>")
def decide(run_id, approval_id):
    data = json_body()
    response = {"note": text(data, "note", 5000, "")}
    if "plan" in data:
        plan = data["plan"]
        if not isinstance(plan, dict):
            raise WorkspaceError("规划必须为对象。")
        angles = plan.get("angles")
        if not isinstance(angles, list) or not 1 <= len(angles) <= 5:
            raise WorkspaceError("规划必须包含一到五个子问题。")
        clean = []
        for angle in angles:
            if not isinstance(angle, dict) or angle.get("expert") not in ("math", "comm", "hw", "sim"):
                raise WorkspaceError("子问题必须指定领域专家。")
            clean.append({"question": text(angle, "question", 2000), "expert": angle["expert"]})
        response["plan"] = {"topic": text(plan, "topic", 2000), "angles": clean, "planner": "human"}
    service = get_service()
    return jsonify(public_run(service.decide(run_id, approval_id, data.get("action"), response)))


@workspace_bp.get("/runs/<run_id>/artifacts/<artifact_id>")
def artifact(run_id, artifact_id):
    run = get_service().store.get_run(run_id)
    item = next((a for a in (run.get("result") or {}).get("artifacts", []) if a["id"] == artifact_id), None)
    if not item:
        raise WorkspaceError("产物不存在。", 404)
    root = Path(PROJECT_ROOT).resolve()
    path = (root / item["path"]).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise WorkspaceError("产物文件不存在。", 404)
    return send_file(path, as_attachment=True, download_name=item["name"])
