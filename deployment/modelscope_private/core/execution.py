"""运行上下文：控制、模型用量与原始证据。"""
from contextlib import contextmanager
from contextvars import ContextVar
import hashlib


_current = ContextVar("research_execution", default=None)


class RunCancelled(BaseException):
    pass


@contextmanager
def execution_scope(context):
    token = _current.set(context)
    try:
        yield context
    finally:
        _current.reset(token)


def check_control():
    context = _current.get()
    if context is not None:
        context.check()


def record_evidence(kind, payload):
    context = _current.get()
    if context is not None:
        context.evidence(kind, payload)


def prepare_model(agent, task):
    context = _current.get()
    if context is None:
        return task
    context.check()
    provider = getattr(agent, "_provider", None)
    metadata = {
        "agent": agent.name,
        "provider": type(provider).__name__ if provider else "opentrek",
        "model": getattr(provider, "model", None),
        "agent_version": getattr(agent, "agent_version", None),
        "system_prompt_sha256": hashlib.sha256(
            (getattr(provider, "system", "") or "").encode("utf-8")).hexdigest()
            if provider else None,
    }
    context.before_model(metadata)
    notes = context.guidance()
    request_task = task + ("\n\n【本次运行中用户已确认的要求】\n" + notes if notes else "")
    metadata["prompt_sha256"] = hashlib.sha256(request_task.encode("utf-8")).hexdigest()
    context.evidence("model_request", metadata)
    return request_task


def record_usage(provider, model, usage):
    context = _current.get()
    if context is not None:
        context.usage(provider, model, usage)


def before_tool(name, arguments, agent_name=""):
    context = _current.get()
    if context is not None:
        return context.before_tool(name, arguments, agent_name)
    return None


def request_review(kind, payload):
    context = _current.get()
    if context is not None:
        return context.review_issue(kind, payload)
    return {}


def after_tool(name, arguments, result, agent_name=""):
    context = _current.get()
    if context is not None:
        context.evidence("tool", {
            "agent": agent_name, "tool": name,
            "arguments": arguments, "output": result,
        })
        context.check()
        if isinstance(result, dict):
            payload = result.get("result", result)
            if isinstance(payload, dict) and (
                    payload.get("timed_out") or payload.get("converged") is False):
                context.review_issue("non_convergence", {
                    "tool": name, "message": "计算超时或未收敛，请决定是否继续。",
                    "output": payload,
                })
