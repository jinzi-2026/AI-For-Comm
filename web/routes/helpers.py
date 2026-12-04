# -*- coding: utf-8 -*-
"""
Web 应用共用工具 — Agent 初始化与路由关键词匹配
"""
import re
import os
import sys
import time

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from core import providers
from core.agent_node import AgentNode
from core.message_bus import MessageBus
from core.orchestrator import Orchestrator
from core.pipeline import ResearchPipeline
from core.config import AGENTS

try:
    from agents.lit_review_agent import LitReviewAgent
except ImportError:
    LitReviewAgent = None

# 模块级缓存（避免每次请求重新初始化）
# 注意：这些缓存建立后**不会自动失效**，设置页保存配置后必须调用
# reset_cache() 清掉，否则改完 agentCode/密钥仍会走旧 Agent 实例。
_agents_cache = None
_bus_cache = None
_orch_cache = None

# 上一轮 Agent 构建失败的原因（平台 502 / 网络不通等）。
# get_agents() 原先把构建异常 except: pass 掉，于是"平台挂了"和"压根没配"
# 都表现为同一个空字典，路由层只能猜一种原因，把用户指向设置页去改一份
# 本身没问题的配置。留住原因，路由层才给得出可 actionable 的提示。
_agents_error = None

# 构建失败的空结果缓存 + 时间戳。成功结果永久缓存，失败结果只留
# _FAIL_TTL_SEC —— 否则平台恢复后没人去点设置页，缓存里那个空字典
# 会一直被复用，界面永远显示"连不上平台"，必须重启进程才好。
_FAIL_TTL_SEC = 30
_agents_failed_at = None


def reset_cache():
    """清空 Agent 和编排器缓存，使下次请求按最新配置重建。"""
    global _agents_cache, _bus_cache, _orch_cache
    global _agents_error, _agents_failed_at
    # 关闭旧 Agent 持有的一切（当前 AgentNode 无长连接，占位以备将来）
    for agent in (_agents_cache or {}).values():
        close = getattr(agent, "close", None)
        if callable(close):
            try:
                close()
            except Exception:
                pass
    _agents_cache = None
    _bus_cache = None
    _orch_cache = None
    _agents_error = None
    _agents_failed_at = None

# 快问快答关键词路由
ROUTE_KEYWORDS = {
    "math_agent": ["AWGN", "SNR", "BER", "香农", "信道容量", "互信息", "熵",
                   "编码", "调制", "公式", "推导", "计算"],
    "comm_agent": ["GTP", "S1AP", "NAS", "3GPP", "协议", "信令", "组网",
                   "RRC", "切换", "5G", "4G", "LTE"],
    "hw_agent": ["Verilog", "FPGA", "Vivado", "硬件", "时序", "综合",
                 "RTL", "模块"],
    "sim_agent": ["仿真", "蒙特卡洛", "模拟", "曲线", "BER仿真",
                  "误码率仿真"],
    "lit_review_agent": ["文献", "综述", "参考论文", "相关工作"],
    "verify_agent": ["校验", "核验", "交叉检查", "检查结论"],
    "report_agent": ["统稿", "写报告", "整理报告", "报告排版"],
}


def get_agents():
    """获取或初始化全部 Agent（模块级缓存）"""
    global _agents_cache, _bus_cache, _agents_error, _agents_failed_at
    if _agents_cache is not None:
        return _agents_cache
    # 上次是失败收场的空缓存：过 _FAIL_TTL_SEC 就重试一次，好让平台恢复后
    # 无需人工干预地自愈。非空缓存（部分 Agent 起来了）不设 TTL，避免抖动。
    if _agents_failed_at is not None and not _agents_cache:
        if time.time() - _agents_failed_at < _FAIL_TTL_SEC:
            return {}
        _agents_error = None
        _agents_failed_at = None

    bus = MessageBus()
    agents = {}
    first_error = None
    skipped = 0
    for name, cfg in AGENTS.items():
        agent_code = cfg.get("agentCode", "")
        agent_version = cfg.get("agentVersion", "")
        if providers.is_platform(cfg) and not (agent_code and agent_version):
            skipped += 1
            continue
        try:
            if name == "lit_review_agent" and LitReviewAgent is not None:
                agents[name] = LitReviewAgent(bus=bus)
            else:
                agents[name] = AgentNode(name, agent_code, agent_version,
                                         bus=bus, kb_ids=cfg.get("kbIds", []))
        except Exception as e:
            # 不再静默吞掉：AgentNode 构造里就建会话，平台不可达时全在这里挂。
            # 至少留一个原因，供路由层区分"平台挂了"和"没配"。
            if first_error is None:
                first_error = e
                if not agents:
                    # 网关不通时 7 个 Agent 会各自撞一次连接超时，实测合计 147 秒，
                    # 用户干等两分半才被告知平台挂了。首个失败且一个都没建起来，
                    # 基本可断定是网关级故障而非单个 Agent 配错 —— 直接停。
                    break

    if agents:
        from core.specialists import SPECIALISTS, Specialist
        for name, (base, _label, _role) in SPECIALISTS.items():
            cfg = AGENTS.get(base)
            if not cfg or base not in agents:
                continue
            try:
                delegate = AgentNode(base, cfg.get("agentCode", ""), cfg.get("agentVersion", ""),
                                     bus=bus, kb_ids=cfg.get("kbIds", []))
                agents[name] = Specialist(name, delegate)
            except Exception as e:
                first_error = first_error or e

    if first_error is not None and not agents:
        _agents_error = (f"无法连接智能体平台：{first_error}")
    elif first_error is not None:
        _agents_error = f"部分智能体初始化失败：{first_error}"
    elif not agents and skipped:
        _agents_error = "未配置任何 Agent，请先在设置页完成配置"
    else:
        _agents_error = None

    _agents_cache = agents
    _bus_cache = bus
    # 只给"彻底建不起来"打失败时间戳；部分成功则长期缓存，不再重试。
    _agents_failed_at = time.time() if (first_error is not None and not agents) else None
    return agents


def agents_error():
    """上一轮 Agent 构建失败的原因；构建成功或尚未构建时为 None。"""
    if _agents_cache is None:
        get_agents()
    return _agents_error


def get_orchestrator():
    global _orch_cache
    if _orch_cache is None:
        _orch_cache = Orchestrator(get_agents())
    return _orch_cache


def get_pipeline():
    return ResearchPipeline(get_orchestrator(), get_agents())


def create_agents(names=None):
    from core import config
    from core.specialists import SPECIALISTS, Specialist
    agents = {}
    bus = MessageBus()
    for name, cfg in config.AGENTS.items():
        if names is not None and name not in names:
            continue
        if providers.is_platform(cfg) and not (cfg.get("agentCode") and cfg.get("agentVersion")):
            continue
        if name == "lit_review_agent" and LitReviewAgent is not None:
            agents[name] = LitReviewAgent(bus=bus)
        else:
            agents[name] = AgentNode(name, cfg.get("agentCode", ""), cfg.get("agentVersion", ""),
                                     bus=bus, kb_ids=cfg.get("kbIds", []))
    for name, (base, _label, _role) in SPECIALISTS.items():
        if names is not None and name not in names:
            continue
        cfg = config.AGENTS.get(base)
        if not cfg or (providers.is_platform(cfg) and not (cfg.get("agentCode") and cfg.get("agentVersion"))):
            continue
        delegate = AgentNode(base, cfg.get("agentCode", ""), cfg.get("agentVersion", ""),
                             bus=bus, kb_ids=cfg.get("kbIds", []))
        agents[name] = Specialist(name, delegate)
    return agents


def route_question(question: str) -> str:
    """根据关键词将问题路由到最合适的 Agent"""
    scores = {}
    for agent_name, keywords in ROUTE_KEYWORDS.items():
        score = sum(1 for kw in keywords if kw.lower() in question.lower())
        if score > 0:
            scores[agent_name] = score

    if not scores:
        return "comm_agent"  # 默认路由
    return max(scores, key=scores.get)
