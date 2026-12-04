# -*- coding: utf-8 -*-
"""对话路由 — 快问快答（带本地工具回环）"""
from flask import Blueprint, request, jsonify, render_template
from web.routes.helpers import get_agents, route_question, agents_error
from core.tool_driver import ask_with_tools
from tools import label as tool_label

chat_bp = Blueprint("chat", __name__)


@chat_bp.route("/")
def index():
    return render_template("index.html", workspace_mode=None)


@chat_bp.route("/experts")
def experts():
    return render_template("index.html", workspace_mode="agent")


@chat_bp.route("/studio")
def studio():
    return render_template("index.html", workspace_mode="assistant")


@chat_bp.route("/api/chat", methods=["POST"])
def api_chat():
    """快问快答接口：自动路由到专家 Agent，Agent 可自主调用本地工具"""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "请求正文必须为对象"}), 400
    question = data.get("question", "")
    if not isinstance(question, str) or not question.strip() or len(question) > 2000:
        return jsonify({"error": "问题必须为一到两千字的文本"}), 400
    question = question.strip()
    from core.research_service import AGENT_LABELS
    selected = data.get("agent")
    if selected is not None and (not isinstance(selected, str) or selected not in AGENT_LABELS):
        return jsonify({"error": "请选择已登记的智能体"}), 400

    agents = get_agents()
    if not agents:
        # 区分"没配"和"配了但平台不通"：两者都回 503，但提示必须不同 ——
        # 平台 502 时把用户赶去设置页改配置，他只会白改一遍。
        return jsonify({"error": agents_error() or "未配置任何 Agent，请先在设置页完成配置"}), 503

    # 路由
    target = selected or route_question(question)
    if selected and target not in agents:
        return jsonify({"error": "选定智能体未配置或暂不可用"}), 503
    if target not in agents:
        target = next(iter(agents))

    tools_used = []

    def _on_event(rnd, calls, blocks):
        # rnd=0 是驱动器预跑（本地先真跑 comm_lib / protocol_lookup），rnd>=1 是 Agent 自主申请
        tools_used.extend(c["name"] for c in calls)

    try:
        agent = agents[target]
        if target == "lit_review_agent" and hasattr(agent, "survey"):
            answer = agent.survey(question)
        else:
            answer = ask_with_tools(agent, question, on_event=_on_event,
                                    preflight_ctx=question)
        # 平台侧工具调用（知识库检索 / Skill）—— 由 AgentNode 从 trace 事件解析。
        # 与上面的本地工具是两回事：那些跑在平台自己的循环里，本地看不见，
        # 直到 trace=true 才拿得到。前端把两者分开展示。
        p_tools = list(dict.fromkeys(
            c.get("name") for c in getattr(agent, "platform_tools", []) if c.get("name")))
        return jsonify({
            "answer": answer,
            "agent": target,
            "agent_desc": agent.description if hasattr(agent, "description") else target,
            "tools_used": tools_used,
            "tools_text": "、".join(tool_label(n) for n in dict.fromkeys(tools_used)),
            "platform_tools": p_tools,
            "platform_tools_text": "、".join(p_tools),
        })
    except Exception as e:
        return jsonify({"error": f"Agent 调用失败: {str(e)[:200]}"}), 500
