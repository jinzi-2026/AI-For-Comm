# -*- coding: utf-8 -*-
"""设置路由：全局模型默认值、专家覆盖与平台配置。"""
from copy import deepcopy
from ipaddress import IPv6Address
import os
import re
from threading import RLock
from urllib.parse import urlsplit

from flask import Blueprint, request, jsonify, render_template
from werkzeug.exceptions import BadRequest
from core.config_manager import ConfigManager

admin_bp = Blueprint("admin", __name__)
APP_KEY_MASK = "********"
PROVIDERS = {"opentrek", "openai", "anthropic"}
_CONFIG_LOCK = RLock()
_FIELDS = {
    "platform": {"baseUrl", "appKey", "requestTimeout", "sseReadTimeout"},
    "llm": {"baseUrl", "model", "apiKey"},
    "agent": {"provider", "baseUrl", "model", "apiKey", "agentCode", "agentVersion", "kbIds"},
}


@admin_bp.post('/api/vivado/check')
def check_vivado():
    guard = _write_guard()
    if guard:
        return guard
    from tools.vivado_tools import vivado_version
    data = request.get_json(silent=True) or {}
    try:
        return jsonify(vivado_version(data.get('path', '')))
    except (ValueError, TypeError) as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400


@admin_bp.route('/api/vivado/config', methods=['GET', 'POST'])
def vivado_config():
    from tools.vivado_tools import saved_vivado_path, save_vivado_path
    if request.method == 'GET':
        return jsonify({'path': saved_vivado_path()})
    guard = _write_guard()
    if guard:
        return guard
    data = request.get_json(silent=True) or {}
    try:
        return jsonify({'ok': True, 'path': save_vivado_path(data.get('path', ''))})
    except (ValueError, TypeError, OSError) as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400


def _mask_agent(agent_cfg: dict) -> dict:
    out = dict(agent_cfg)
    if out.get("apiKey"):
        out["apiKey"] = APP_KEY_MASK
    return out


def _mask_config(cfg: dict) -> dict:
    """不修改原配置，不向浏览器回显任何受管理的密钥。"""
    out = deepcopy(cfg)
    for section, key in (("platform", "appKey"), ("llm", "apiKey")):
        values = out.setdefault(section, {})
        if values.get(key):
            values[key] = APP_KEY_MASK
    out["agents"] = {name: _mask_agent(a) for name, a in out.get("agents", {}).items()}
    return out


def _http_url(value):
    """允许本地模型地址，但不允许 URL 中夹带凭据、查询参数或片段。"""
    if not value or len(value) > 2048 or re.search(r"[\s\\<>\x00-\x1f\x7f]", value):
        raise ValueError("baseUrl 必须是有效的 HTTP(S) 地址")
    try:
        parsed = urlsplit(value)
        if (parsed.scheme not in {"http", "https"} or not parsed.hostname
                or parsed.username is not None or parsed.password is not None
                or "?" in value or "#" in value
                or parsed.netloc.endswith(":")
                or (parsed.port is not None and not 1 <= parsed.port <= 65535)):
            raise ValueError
        # Python 旧版本 urlsplit 不校验括号内的 IPv6，需显式验证。
        if "[" in parsed.netloc or "]" in parsed.netloc:
            if not re.fullmatch(r"\[[^\]]+\](?::[0-9]+)?", parsed.netloc):
                raise ValueError
            IPv6Address(parsed.hostname)
        else:
            hostname = parsed.hostname.encode("idna").decode("ascii").rstrip(".")
            if len(hostname) > 253 or any(not re.fullmatch(
                    r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", label)
                    for label in hostname.split(".")):
                raise ValueError
    except (ValueError, UnicodeError):
        raise ValueError("baseUrl 必须是无凭据、查询参数和片段的 HTTP(S) 地址") from None
    return parsed


def _origin(value):
    parsed = _http_url(value)
    if parsed.path not in {"", "/"}:
        raise ValueError("无效来源")
    return parsed.scheme, parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80)


def _write_guard():
    # 自定义头阻止简单跨源请求；不依赖 Referer 必然存在，支持同源浏览器与 CLI。
    if request.headers.get("X-Admin-Request") != "1":
        return jsonify({"errors": ["缺少设置写入保护头"]}), 403
    if request.headers.get("Sec-Fetch-Site") in {"cross-site", "same-site"}:
        return jsonify({"errors": ["不允许跨源修改配置"]}), 403
    try:
        expected = _origin(request.host_url)
        origin = request.headers.get("Origin")
        referer = request.headers.get("Referer")
        if origin is not None and _origin(origin) != expected:
            raise ValueError
        if referer is not None:
            # Referer 可以含页面查询参数，但来源比较只使用协议、主机和端口。
            page = urlsplit(referer)
            if page.username is not None or page.password is not None:
                raise ValueError
            if _origin(f"{page.scheme}://{page.netloc}") != expected:
                raise ValueError
    except ValueError:
        return jsonify({"errors": ["不允许跨源修改配置"]}), 403
    return None


def _validate_section(section, values, stored):
    if not isinstance(values, dict):
        raise ValueError("配置分区及每个专家配置必须是对象")
    for key, value in values.items():
        if key not in _FIELDS[section]:
            # 兼容 GET 后完整回传；未在设置页开放的扩展字段只能原样保留。
            if key in stored and value == stored[key] and not (section == "llm" and key == "provider"):
                continue
            raise ValueError("包含不支持的设置字段；后端请选择专家 provider，而非 llm.provider")
        if key in {"requestTimeout", "sseReadTimeout"}:
            if type(value) is not int or not 1 <= value <= 86400:
                raise ValueError(f"{key} 必须是 1–86400 的整数（秒）")
        elif key == "kbIds":
            if (not isinstance(value, list) or len(value) > 100
                    or any(not isinstance(v, str) or not v.strip() or len(v) > 256
                           or re.search(r"[\x00-\x1f\x7f]", v) for v in value)):
                raise ValueError("kbIds 必须是非空字符串数组（最多 100 项）")
        else:
            if not isinstance(value, str) or len(value) > 8192 or re.search(r"[\x00-\x1f\x7f]", value):
                raise ValueError(f"{key} 必须是无控制字符的字符串（最长 8192 字符）")
            if key == "provider" and value not in PROVIDERS:
                raise ValueError("provider 仅支持 opentrek、openai 或 anthropic")
            if key == "baseUrl" and value:
                _http_url(value)
            if value != value.strip():
                raise ValueError(f"{key} 不能包含首尾空白")


def _merge_section(stored, patch, secret):
    out = deepcopy(stored)
    for key, value in patch.items():
        if key == secret and (value == APP_KEY_MASK or (key == "appKey" and not value)):
            continue
        out[key] = deepcopy(value)
    return out


def _candidate(stored, patch):
    """先验证整个请求，再在独立副本上合并；缺失字段保持原值。"""
    if not isinstance(patch, dict):
        raise ValueError("请求体必须是对象")
    if set(patch) - {"platform", "llm", "agents"}:
        raise ValueError("仅支持 platform、llm、agents 设置")
    for section in ("platform", "llm"):
        if section in patch:
            _validate_section(section, patch[section], stored.get(section, {}))
    if "agents" in patch:
        if not isinstance(patch["agents"], dict):
            raise ValueError("agents 必须是对象")
        for name, values in patch["agents"].items():
            if (not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", name)
                    or name in {"__proto__", "constructor", "prototype"}):
                raise ValueError("非法专家名称")
            _validate_section("agent", values, stored.get("agents", {}).get(name, {}))

    result = deepcopy(stored)
    for section, secret in (("platform", "appKey"), ("llm", "apiKey")):
        if section in patch:
            result[section] = _merge_section(result.get(section, {}), patch[section], secret)
    agents = result.setdefault("agents", {})
    for name, values in patch.get("agents", {}).items():
        agents[name] = _merge_section(agents.get(name, {}), values, "apiKey")

    # 与运行时的继承规则一致：专家 > llm > 环境变量；provider 从不读取 llm。
    platform, llm = result.get("platform", {}), result.get("llm", {})
    for agent in agents.values():
        provider = agent.get("provider", "opentrek")
        if provider not in PROVIDERS:
            raise ValueError("存在不支持的专家 provider")
        if provider == "opentrek":
            if not platform.get("baseUrl") or not platform.get("appKey"):
                raise ValueError("平台专家需要 platform.baseUrl 和 appKey")
            if not agent.get("agentCode") or not agent.get("agentVersion"):
                raise ValueError("平台专家需要 agentCode 和 agentVersion")
        else:
            if not (agent.get("model") or llm.get("model") or os.environ.get("LLM_MODEL")):
                raise ValueError("直连专家需要 model（专家覆盖、全局默认或环境变量）")
            env = "ANTHROPIC_API_KEY" if provider == "anthropic" else "LLM_API_KEY"
            if not (agent.get("apiKey") or llm.get("apiKey") or os.environ.get(env)):
                raise ValueError("直连专家需要 apiKey（专家覆盖、全局默认或环境变量）")
    return result


def _invalidate_agent_cache():
    """使后续请求使用保存后的配置。"""
    try:
        from web.routes import helpers
        helpers.reset_cache()
    except Exception:
        pass


def _save(*, agents_only=False):
    denied = _write_guard()
    if denied is not None:
        return denied
    if not request.is_json:
        return jsonify({"errors": ["Content-Type 必须是 application/json"]}), 415
    try:
        data = request.get_json()
    except BadRequest:
        return jsonify({"errors": ["请求体不是有效 JSON"]}), 400
    with _CONFIG_LOCK:
        mgr = ConfigManager()
        try:
            candidate = _candidate(mgr.to_dict(), {"agents": data} if agents_only else data)
        except ValueError as exc:
            # 验证错误只包含字段名称，不拼接输入值或密钥。
            return jsonify({"errors": [str(exc)]}), 400
        # ConfigManager 没有事务接口：验证完毕后一次替换配置引用，避免逐字段部分更新。
        previous = mgr._config
        mgr._config = candidate
        try:
            mgr.save()
        except Exception:
            mgr._config = previous
            return jsonify({"errors": ["配置写入失败，请检查文件权限后重试"]}), 500
        _invalidate_agent_cache()
    return jsonify({"success": True})


@admin_bp.after_request
def _no_store(response):
    if request.path.startswith("/api/admin/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@admin_bp.route("/settings")
def settings_page():
    return render_template("admin.html")


@admin_bp.route("/monitor")
def monitor_page():
    return render_template("monitor.html")


@admin_bp.route("/api/admin/config", methods=["GET"])
def get_config():
    with _CONFIG_LOCK:
        return jsonify(_mask_config(ConfigManager().to_dict()))


@admin_bp.route("/api/admin/config", methods=["PUT"])
def save_config():
    return _save()


@admin_bp.route("/api/admin/agents", methods=["GET"])
def get_agents_config():
    with _CONFIG_LOCK:
        return jsonify({name: _mask_agent(a) for name, a in ConfigManager().agents.items()})


@admin_bp.route("/api/admin/agents", methods=["PUT"])
def save_agents_config():
    return _save(agents_only=True)
