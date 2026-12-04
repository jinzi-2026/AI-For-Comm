# -*- coding: utf-8 -*-
"""
AI for Comm 集中配置管理 —— OpenTrek 平台版（JSON 外部化）

学校平台是 OpenTrek（非百炼公有云），API 走 HTTP 直接调用。
配置数据存储在项目根目录 config.json，通过 ConfigManager 读取。

API 文档（详见项目根目录 PDF）：
  1. createSession    → 创建 Agent 会话，返回 uniqueCode
  2. /run（stream）    → 发起对话，SSE 流式返回
  3. createNewChannel → SSE 长连接（复杂场景用，本项目暂不需要）
  4. 知识库检索        → 直接检索知识库内容

── 热重载说明（2026-10 修复）──────────────────────────────
本模块**不再在 import 时把配置快照成模块常量**，而是用 PEP 562 的模块级
__getattr__ 动态取当前值。原因：Web 设置页保存 config.json 后，若这些值是
import 期固定的常量，进程内所有已初始化的 AgentNode 仍会用旧地址/旧密钥/
旧 agentCode —— 表现为"提示已保存并生效，实际必须重启才生效"。

现在 `from core.config import AGENTS` 这类写法照样可用，但每次 import 得到的
都是 ConfigManager 里的**当前**值。
"""
from typing import Dict

from core.config_manager import ConfigManager

# 初始化配置管理器（单例）
_mgr = ConfigManager()

# 动态属性的映射表：模块名 → ConfigManager 的取值函数
# 新增配置项时在这里补一行即可，无需改动调用方。
_DYNAMIC = {
    "OPENTREK_BASE_URL": lambda: _mgr.base_url,
    "APP_KEY":          lambda: _mgr.app_key,
    "REQUEST_TIMEOUT":  lambda: _mgr.request_timeout,
    "SSE_READ_TIMEOUT": lambda: _mgr.sse_read_timeout,
    "AGENTS":           lambda: _mgr.agents,
    "LLM":              lambda: _mgr.llm,
}


def __getattr__(name: str):
    """PEP 562 模块级属性钩子：未在模块命名空间找到的属性这里动态解析。

    这样 `config.APP_KEY` 与 `from core.config import APP_KEY` 都会拿到
    config.json 的当前值，而不是 import 那一刻的快照。
    """
    getter = _DYNAMIC.get(name)
    if getter is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    return getter()


def __dir__():
    """让 dir()/自动补全能看到这些动态属性。"""
    return sorted(list(globals().keys()) + list(_DYNAMIC.keys()))


def reload_config() -> dict:
    """重新从 config.json 读取配置（设置页保存后调用）。

    ConfigManager.reload() 会把内部配置对象整体换成新读出来的那份，
    因此之后所有 __getattr__ 取值都是最新内容，无需重启进程。
    """
    return _mgr.reload()
