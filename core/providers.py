# -*- coding: utf-8 -*-
"""
可插拔的模型后端（直连 LLM API，不经 OpenTrek 平台智能体）

每个智能体在 config.json 的 agents.<name> 里用 "provider" 选后端：

  "opentrek"   原平台智能体（默认，缺省即此值）—— 走 core/agent_node.py 的 createSession + /run
  "openai"     OpenAI 兼容 /chat/completions（DeepSeek / 通义 / 智谱 / Kimi / OpenRouter / 硅基流动 …）
  "anthropic"  Anthropic Messages API

直连后端没有"平台侧智能体"，角色手册取本地 prompts/<system_prompt>.md。
知识库副本、Skill 与工具由 AgentNode 和本地工具驱动器执行，不发送平台凭据。

配置示例见 config.example.json。字段缺省时回退到 config.json 的 "llm" 段（全局默认）。
"""
import json
import os
import urllib.error
import urllib.request

from core import config

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROMPTS_DIR = os.path.join(PROJECT_ROOT, "prompts")

# agent 名 → 角色手册文件（不在表里的取 <name去掉_agent>_system.md）
_SYSTEM_PROMPT_ALIAS = {
    "report_agent": "report_system.md",
}


def is_platform(cfg: dict) -> bool:
    """该智能体是否仍走 OpenTrek 平台（需要 agentCode/agentVersion）。"""
    return (cfg or {}).get("provider", "opentrek") == "opentrek"


def load_system_prompt(agent_name: str, cfg: dict) -> str:
    """读本地角色手册；cfg["systemPrompt"] 可指定文件名（相对 prompts/）或直接写正文。"""
    custom = (cfg or {}).get("systemPrompt")
    if custom:
        path = os.path.join(PROMPTS_DIR, custom)
        if custom.endswith(".md") and os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                return f.read()
        return custom
    fname = _SYSTEM_PROMPT_ALIAS.get(agent_name) or f"{agent_name.replace('_agent', '')}_system.md"
    path = os.path.join(PROMPTS_DIR, fname)
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    return ""


def _resolve(cfg: dict, key: str, env: str = None, default=""):
    """取值优先级：智能体自己的配置 > config.json 的 llm 段 > 环境变量 > 默认。"""
    v = (cfg or {}).get(key)
    if v:
        return v
    v = config.LLM.get(key) if hasattr(config, "LLM") else None
    if v:
        return v
    if env and os.environ.get(env):
        return os.environ[env]
    return default


class _HttpError(RuntimeError):
    pass


class ModelResponseIncomplete(RuntimeError):
    pass


def _post_json(url: str, headers: dict, body: dict, timeout: int) -> dict:
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={
        "Content-Type": "application/json", **headers}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as e:
        # 报错文案保持 "HTTP <code> ..." 形态，AgentNode.is_retryable_error 靠它判 4xx/5xx
        raise _HttpError(f"HTTP {e.code} {e.reason} — "
                         f"{e.read().decode('utf-8', errors='replace')[:300]}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"网络错误: {e.reason}") from e


class OpenAICompatProvider:
    """OpenAI 兼容 /chat/completions。baseUrl 填到版本段，如 https://api.deepseek.com/v1"""

    def __init__(self, agent_name: str, cfg: dict):
        self.base_url = _resolve(cfg, "baseUrl", "LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        self.api_key = _resolve(cfg, "apiKey", "LLM_API_KEY")
        self.model = _resolve(cfg, "model", "LLM_MODEL")
        self.temperature = cfg.get("temperature")
        self.max_tokens = cfg.get("maxTokens")
        self.extra = cfg.get("extraBody") or {}
        self.system = load_system_prompt(agent_name, cfg)
        if not self.model:
            raise ValueError(f"{agent_name}: provider=openai 需要 model")
        if not self.api_key:
            raise ValueError(f"{agent_name}: provider=openai 需要 apiKey（或环境变量 LLM_API_KEY）")

    def complete(self, task: str, timeout: int) -> str:
        msgs = ([{"role": "system", "content": self.system}] if self.system else [])
        msgs.append({"role": "user", "content": task})
        body = {"model": self.model, "messages": msgs, **self.extra}
        if self.temperature is not None:
            body["temperature"] = self.temperature
        if self.max_tokens:
            body["max_tokens"] = self.max_tokens
        resp = _post_json(f"{self.base_url}/chat/completions",
                          {"Authorization": f"Bearer {self.api_key}"}, body, timeout)
        from core.execution import record_usage
        record_usage("openai", resp.get("model") or self.model, resp.get("usage"))
        try:
            choice = resp["choices"][0]
            text = choice["message"]["content"] or ""
        except (KeyError, IndexError, TypeError):
            raise RuntimeError(f"响应格式异常: {str(resp)[:300]}")
        if choice.get("finish_reason") == "length":
            from core.execution import record_evidence
            record_evidence("model_incomplete", {"provider": "openai", "model": resp.get("model") or self.model,
                                                 "reason": "length", "content": text})
            raise ModelResponseIncomplete("模型输出达到长度上限，已保存部分内容；请调整输出预算后由用户决定重试。")
        return text


class AnthropicProvider:
    """Anthropic Messages API。baseUrl 缺省 https://api.anthropic.com"""

    def __init__(self, agent_name: str, cfg: dict):
        self.base_url = _resolve(cfg, "baseUrl", "ANTHROPIC_BASE_URL", "https://api.anthropic.com").rstrip("/")
        self.api_key = _resolve(cfg, "apiKey", "ANTHROPIC_API_KEY")
        self.model = _resolve(cfg, "model", "LLM_MODEL")
        self.temperature = cfg.get("temperature")
        self.max_tokens = cfg.get("maxTokens") or 8192
        self.system = load_system_prompt(agent_name, cfg)
        if not self.model:
            raise ValueError(f"{agent_name}: provider=anthropic 需要 model")
        if not self.api_key:
            raise ValueError(f"{agent_name}: provider=anthropic 需要 apiKey（或环境变量 ANTHROPIC_API_KEY）")

    def complete(self, task: str, timeout: int) -> str:
        body = {"model": self.model, "max_tokens": self.max_tokens,
                "messages": [{"role": "user", "content": task}]}
        if self.system:
            body["system"] = self.system
        if self.temperature is not None:
            body["temperature"] = self.temperature
        resp = _post_json(f"{self.base_url}/v1/messages",
                          {"x-api-key": self.api_key, "anthropic-version": "2023-06-01"},
                          body, timeout)
        from core.execution import record_usage
        record_usage("anthropic", resp.get("model") or self.model, resp.get("usage"))
        try:
            text = "".join(b.get("text", "") for b in resp["content"] if b.get("type") == "text")
        except (KeyError, TypeError):
            raise RuntimeError(f"响应格式异常: {str(resp)[:300]}")
        if resp.get("stop_reason") == "max_tokens":
            from core.execution import record_evidence
            record_evidence("model_incomplete", {"provider": "anthropic", "model": resp.get("model") or self.model,
                                                 "reason": "max_tokens", "content": text})
            raise ModelResponseIncomplete("模型输出达到长度上限，已保存部分内容；请调整输出预算后由用户决定重试。")
        return text


_PROVIDERS = {"openai": OpenAICompatProvider, "anthropic": AnthropicProvider}


def configuration_error(cfg: dict):
    if not cfg:
        return "未配置执行器。"
    kind = cfg.get("provider", "opentrek")
    if kind == "opentrek":
        return None if cfg.get("agentCode") and cfg.get("agentVersion") else "缺少平台智能体编号或版本。"
    if kind not in _PROVIDERS:
        return "模型后端类型不受支持。"
    if not _resolve(cfg, "model", "LLM_MODEL"):
        return "未配置模型。"
    key_env = "ANTHROPIC_API_KEY" if kind == "anthropic" else "LLM_API_KEY"
    if not _resolve(cfg, "apiKey", key_env):
        return "未配置模型凭据。"
    return None


def build_provider(agent_name: str, cfg: dict):
    """按 cfg["provider"] 构造直连后端；opentrek 返回 None（沿用平台路径）。"""
    kind = (cfg or {}).get("provider", "opentrek")
    if kind == "opentrek":
        return None
    cls = _PROVIDERS.get(kind)
    if cls is None:
        raise ValueError(f"{agent_name}: 未知 provider '{kind}'（可选 opentrek/openai/anthropic）")
    return cls(agent_name, cfg)
