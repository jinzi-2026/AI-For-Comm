# -*- coding: utf-8 -*-
"""
Agent 节点 —— OpenTrek 平台版

核心流程：
  1. __init__ → createSession → 获得 sessionId（uniqueCode）
  2. think()  → /run (stream=true) → 解析 SSE → 拼接 message.delta → 返回文本

一个 AgentNode = 1 个 OpenTrek Agent + 1 个独立 Session + 本地消息收件箱
Agent 间的消息传递（send/fetch）走本地 MessageBus → 纯内存，不走网络
"""
import codecs
import json
import re
import time
import urllib.request
import urllib.error
from datetime import datetime

from core import config, providers
from core.logger import log

# ── 平台侧工具调用 ──────────────────────────────────────────────
#
# 平台把「知识库检索 / Skill」以工具形式注入 Agent（挂载发生在平台侧，
# 不经过本项目的 /run 请求体）。Agent 调用它们时，正常 SSE 只会把这段
# 叙述混进 thought.delta —— 也就是模型之外没人看得到。
#
# /run 带 trace=true 时，平台额外下发 object="trace" 的事件，其
# content.content.output 就是 Agent 实际发起的那一次调用：
#   {"action": "<toolCode>", "actionName": "3GPP知识库检索",
#    "thought": "...", "actionParam": {"kbCode": "...", "query": "..."}}
# 这是唯一能把平台侧工具调用变成结构化事实的地方，因此优先用它；
# trace 拿不到时再退回思考文本里的痕迹（见 _platform_tools_from_thought）。
_PLATFORM_ACTION_NAME_RE = re.compile(r'"actionName"\s*:\s*"([^"\\\n]{1,80})"')
_PLATFORM_ACTION_CODE_RE = re.compile(r'"action"\s*:\s*"([^"\\\n]{1,80})"')
_PLATFORM_QUERY_RE = re.compile(r'"query"\s*:\s*"([^"\\\n]{1,160})"')

# 平台的「终止交互」内置工具，不是业务工具，不该出现在工具清单里
_PLATFORM_TERMINAL_ACTIONS = {"fr", "最终结果输出", "FinalAnswer", "final_answer"}

# 思考文本里出现这些片段，说明 Agent 确实在用平台工具（trace 缺失时的兜底）
_THOUGHT_TOOL_HINTS = ("Observation", "actionName", "调用工具", "知识库检索")

# 平台注入给 Agent 的工具目录（trace 的 input 里），形如：
#   You have access to the following tools:
#   ```json
#   [ {"code":"2302c829-...","name":"3GPP知识库检索","description":"..."}, ... ]
#   ```
# 这是「平台到底给这个 Agent 挂了什么」唯一可核对的一手来源。
_PLATFORM_TOOL_HEADER = "You have access to the following tools"
_PLATFORM_CATALOG_ENTRY_RE = re.compile(
    r'"code"\s*:\s*"([^"\\\n]{1,80})"\s*,\s*"name"\s*:\s*"([^"\\\n]{1,80})"')


# ── 平台错误分类：决定「这次失败值不值得重发」────────────────────
#
# 2026-10-10 实测（logs/session.jsonl）：verify_agent 只发起 2 次提问却产生 6 次
# agent.think.failed，report_agent 发起 9 次产生 21 次——失败数是发起数的 2~3 倍，
# 差额全部来自重试。而失败的 errorMsg 只有三族：
#   ×16 「无规划任务结果」（LLM_INVOKE_ERROR / 大模型调用失败）
#   ×11 「OneUI JSON Schema 解析失败:格式不正确」
#   ×3  java.lang.RuntimeException: OneUI JSON Schema 解析失败
#
# 【2026-10-10 更正】上面这三族曾被判为「平台对请求本身的语义否决，重发不可能自愈」，
# 并据此列入不可重试。**实测推翻了该判断**——它们是概率性抖动，不是确定性否决：
#
#   探针：fix_agent 连打 5 次 → FAIL/FAIL/OK/OK/FAIL
#         report_agent 连打 3 次 → FAIL/OK/OK
#         math_agent  连打 2 次 → FAIL/OK
#   重试实验（verify_agent，8 轮，失败即立刻重发一次，间隔 3s）：
#         首次即成功 2/8 = 25%
#         失败后重试救回 1/6 = 17%
#   17% ≈ 25%：重试的救回率与首次成功率同量级，说明**重试是一次独立的重新抽样**，
#   而不是再撞一次同一堵墙。若真是确定性否决，救回率应显著低于首次成功率（趋近 0）。
#
# 结论：规划器无输出/JSON Schema 解析失败是平台侧 LLM 生成的**单次抽样失败**，
# 同一请求重发很可能换回一次正常生成，必须重试。真正的确定性否决只有「Agent 离线」
# 这类资源本身不可用——它在秒级内不会自愈，重发纯属浪费。
_NON_RETRYABLE_MARKERS = (
    "has been offline",          # Agent 本身下线，秒级重发不会让它上线
)


def is_retryable_error(err) -> bool:
    """这次失败重发一次有没有意义。

    只有资源本身不可用（Agent 离线）才返回 False——秒级重发不会让它上线。
    「无规划任务结果」「OneUI JSON Schema 解析失败」是平台侧 LLM 的**概率性**
    抽样失败（实测重试救回率 17% ≈ 首次成功率 25%），必须返回 True。
    调用方拿到 False 时应立即放弃并走自己的降级路径，不要再打一个平台请求。
    """
    if err is None:
        return False
    from core.execution import ModelBudgetExceeded
    if isinstance(err, ModelBudgetExceeded):
        return False
    msg = str(err)
    if any(m in msg for m in _NON_RETRYABLE_MARKERS):
        return False
    m = re.search(r"HTTP (\d{3})", msg)
    if m:
        code = int(m.group(1))
        # 4xx 是请求侧问题（密钥、请求体、路径），重发同样被拒；429 与 5xx 才值得退避重试
        return code == 429 or code >= 500
    return True   # 网络错误、超时、空回复、规划器无输出、JSON Schema 解析失败 → 可重试


def _unescape_platform_text(s: str) -> str:
    """去掉一层 JSON 转义。

    平台把 trace 的 input/output 当作**嵌套 JSON 字符串**下发，于是里面的引号是
    \\" 、换行是 \\n（实测 2026-10-09）。不先解码，形如 "code":"x" 的正则永远
    匹配不到 —— 这正是工具目录一开始解析为 0 项的原因。
    对本来没有转义的文本是无害的（找不到那些序列就原样返回）。
    """
    if not isinstance(s, str) or "\\" not in s:
        return s
    # 双反斜杠先换成占位符，避免它与后面的替换互相消费
    s = s.replace("\\\\", "\x00")
    s = (s.replace('\\"', '"').replace("\\n", "\n")
          .replace("\\t", "\t").replace("\\r", "\r"))
    return s.replace("\x00", "\\")


def parse_platform_catalog(input_text: str) -> list:
    """从 trace 的 input 里解析出平台为该 Agent 挂载的工具目录。

    返回 [{"code","name"}]（已滤掉平台的终止交互占位工具）。解析不到返回 []。
    """
    if not isinstance(input_text, str) or not input_text:
        return []
    text = _unescape_platform_text(input_text)
    # 工具说明段不存在时直接放弃，免得把提示词正文里的同名字段误当目录。
    # 不做 ```json [...] ``` 的整体截取：目录里嵌着 "required":[...] 这类
    # 方括号，非贪婪匹配会提前收口、只留下第一条。
    if _PLATFORM_TOOL_HEADER not in text:
        return []
    out, seen = [], set()
    for code, name in _PLATFORM_CATALOG_ENTRY_RE.findall(text):
        code, name = code.strip(), name.strip()
        if not name or name in _PLATFORM_TERMINAL_ACTIONS:
            continue
        if name in seen:
            continue
        seen.add(name)
        out.append({"code": code, "name": name})
    return out


def parse_platform_call(output: str) -> dict:
    """从 trace 事件的 output 里解析出一次平台侧工具调用。

    返回 {"name": 工具名, "action": toolCode, "query": 检索词}；不是业务工具返回 {}。

    output 同样按嵌套 JSON 字符串下发（见 _unescape_platform_text）。实测它只被
    转义一层、而 input 是两层，为免平台版本差异，这里统一先还原一层。
    """
    if not isinstance(output, str) or not output:
        return {}
    text = _unescape_platform_text(output)
    m = _PLATFORM_ACTION_NAME_RE.search(text)
    if not m:
        return {}
    name = m.group(1).strip()
    if not name or name in _PLATFORM_TERMINAL_ACTIONS:
        return {}
    code = _PLATFORM_ACTION_CODE_RE.search(text)
    query = _PLATFORM_QUERY_RE.search(text)
    return {
        "name": name,
        "action": code.group(1).strip() if code else "",
        "query": query.group(1).strip() if query else "",
    }


def _platform_tools_from_thought(thought: str) -> list:
    """trace 缺位时的兜底：从思考文本里认出平台工具被调用过。

    只能认出「有没有用」，认不出精确参数 —— 所以返回的条目 query 为空。
    仅在完全没有 trace 事件时才使用，避免与 trace 结果重复计数。
    """
    if not thought:
        return []
    if not any(h in thought for h in _THOUGHT_TOOL_HINTS):
        return []
    seen, out = set(), []
    for m in _PLATFORM_ACTION_NAME_RE.finditer(thought):
        name = m.group(1).strip()
        if not name or name in _PLATFORM_TERMINAL_ACTIONS or name in seen:
            continue
        seen.add(name)
        out.append({"name": name, "action": "", "query": ""})
    return out


class AgentNode:
    """一个 Agent 节点 = OpenTrek 控制台已创建好的 Agent"""

    def __init__(self, name: str, agent_code: str, agent_version: str, bus=None, kb_ids=None):
        """
        name:          Agent 名称（如 "math_agent"）
        agent_code:    OpenTrek 控制台的 Agent 编号（UUID）
        agent_version: OpenTrek 控制台的版本编码（数字字符串）
        bus:           MessageBus 实例（填了则 send() 通过总线路由）
        kb_ids:        KB ID 列表（如 ["jka3mxb19y08"]），会作为 knowledge.baseIds
                       附在 /run 请求体上。注意：知识库实际是**在平台侧绑到 Agent 上**
                       的，实测传与不传，Agent 都照样检索并报出片段数 —— 因此该参数
                       是兼容性保留，不承担挂载职责。要看 Agent 真正调了什么，
                       读 self.platform_tools。
        """
        # 直连 provider（openai/anthropic）不需要平台的 agentCode/agentVersion
        self._provider = providers.build_provider(name, config.AGENTS.get(name, {}))
        if self._provider is None and (not agent_code or not agent_version):
            raise ValueError(
                f"Agent '{name}' 缺少 agent_code 或 agent_version。"
                "请在 OpenTrek 控制台 → Agent 详情中获取，并填入 core/config.py"
            )

        self.name = name
        self.agent_code = agent_code
        self.agent_version = agent_version
        self.bus = bus
        self.kb_ids = kb_ids or []  # 知识库 ID 列表
        self.inbox = []
        # 最近一次 think() 里平台侧工具/知识库的实际调用（由 trace 事件解析）。
        # 平台把知识库与 Skill 挂在 Agent 上、在平台自己的循环里调用，本地发起
        # 的 /run 看不到 —— 这个列表就是那份"看不见的调用"在本地唯一的投影。
        self.platform_tools = []
        # 平台为该 Agent 挂载的工具目录（"可供调用什么"，非"本次调了什么"）。
        # 来自 trace 的 input，首次拿到后保持不变。
        self.platform_tool_catalog = []

        # ── 创建专属会话（直连 provider 无会话概念，无状态）──
        try:
            if self._provider is not None:
                self.session_id = None
                log.info("agent.init", agent=name,
                         provider=type(self._provider).__name__,
                         model=self._provider.model)
            else:
                self.session_id = self._create_session()
                log.info("agent.init",
                         agent=name,
                         agent_code=agent_code,
                         agent_version=agent_version,
                         session_id=self.session_id)
        except Exception as e:
            log.error("agent.init.failed", agent=name, error=str(e))
            raise

        if self.bus:
            self.bus.register(name)

    # ═══════════════════════════════════════════════════
    #  HTTP 工具
    # ═══════════════════════════════════════════════════

    def _request(self, path: str, body: dict, timeout: int = None) -> dict:
        """向 OpenTrek 发送 POST 请求，返回解析后的 JSON。

        平台地址 / 密钥 / 超时一律在**调用时**从 core.config 现读，不在 import 时
        固化成模块常量 —— 否则 Web 设置页改完配置后，这里用的仍是进程启动时的旧值
        （历史 bug：设置页提示"已保存并生效"，实际必须重启才生效）。
        """
        timeout = config.REQUEST_TIMEOUT if timeout is None else timeout
        url = f"{config.OPENTREK_BASE_URL}/{path}"
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")

        req = urllib.request.Request(
            url,
            data=data,
            headers={
                "Authorization": f"Bearer {config.APP_KEY}",
                "Content-Type": "application/json",
            },
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                # errors="replace"：平台在 502 等异常路径下会返回 GBK 编码的错误页，
                # 严格 utf-8 解码会抛 UnicodeDecodeError，把真实的平台错误盖成
                # 一句看不懂的 "'utf-8' codec can't decode byte 0xc9"（实测 2026-10-10）。
                raw = resp.read().decode("utf-8", errors="replace")
                return json.loads(raw)
        except urllib.error.HTTPError as e:
            body_text = e.read().decode("utf-8", errors="replace")
            raise RuntimeError(
                f"HTTP {e.code} {e.reason} — {body_text[:300]}"
            ) from e
        except urllib.error.URLError as e:
            raise RuntimeError(f"网络错误: {e.reason}") from e

    def _request_sse(self, path: str, body: dict,
                     timeout: int = None,
                     *, collect_thought: bool = False,
                     trace_sink: list = None,
                     thought_sink: list = None,
                     catalog_sink: list = None) -> str:
        """
        向 OpenTrek 发送 POST（stream 模式），读取 SSE 流并返回完整响应。

        SSE 格式（新版 OpenTrek）:
          data:{"object":"thought.delta","content":{"data":"思考","type":"text"},...}
          data:{"object":"text.delta",  "content":{"data":"回答","type":"text"},...}
          data:{"object":"message.delta","content":[{"text":{"value":"回答"}}],...}  ← 旧版兼容
          data:{"object":"trace", ...}                                              ← 仅 trace=true

        返回: 拼接后的完整回答文本（text.delta + message.delta，不含 thought.delta）

        trace_sink / thought_sink 透传给 _parse_sse，用于收集平台侧工具调用与
        思考链原文（见 _parse_sse 的说明）。

        平台地址/密钥/超时同样在调用时现读，支持设置页改完即生效。
        """
        timeout = config.SSE_READ_TIMEOUT if timeout is None else timeout
        url = f"{config.OPENTREK_BASE_URL}/{path}"
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")

        req = urllib.request.Request(
            url,
            data=data,
            headers={
                "Authorization": f"Bearer {config.APP_KEY}",
                "Content-Type": "application/json",
            },
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return self._parse_sse(resp, collect_thought=collect_thought,
                                       trace_sink=trace_sink,
                                       thought_sink=thought_sink,
                                       catalog_sink=catalog_sink)
        except urllib.error.HTTPError as e:
            body_text = e.read().decode("utf-8", errors="replace")
            raise RuntimeError(
                f"HTTP {e.code} {e.reason} — {body_text[:300]}"
            ) from e
        except urllib.error.URLError as e:
            raise RuntimeError(f"SSE 网络错误: {e.reason}") from e

    @staticmethod
    def _parse_sse(resp, *, collect_thought: bool = False,
                   trace_sink: list = None, thought_sink: list = None,
                   catalog_sink: list = None) -> str:
        """解析 SSE 流，提取最终回答（message.delta / text.delta）。

        SSE 对象类型:
          thought.delta  → 思考过程（默认忽略；collect_thought=True 时缓存作兆底）
          message.delta  → 渲染中的回答文本（累计）
          text.delta     → 新版回答文本（累计）
          trace          → 平台侧任务轨迹（仅 trace=true 时下发），见 trace_sink
          complete       → 流结束信号（立即退出）

        collect_thought: 为 True 时同时收集 thought.delta 内容。
            若最终 message 太短（<200字符），自动回退到思考链内容。
            适用场景：sim_agent 等已知“终答只剩收尾语”问题的 Agent。

        trace_sink / thought_sink: 传列表时分别接收「解析出的平台工具调用」与
            「思考链原文」。用 sink 而不是改返回值，是为了不破坏
            「本方法返回字符串」这个既有契约（已有测试依赖它）。

        加上最大行数保护，防止平台异常时无限等待。
        """
        answer_parts = []
        # collect_thought 决定「思考链是否参与答案兆底」；thought_sink 只是
        # 让调用方另拿一份原文用于识别工具。两者独立，互不代偿。
        thought_parts = [] if collect_thought else None
        buffer = ""
        # SSE 按 TCP 分片到达，一个汉字的三个字节可能被切在两个分片上。逐片独立
        # decode(errors="replace") 会把残缺字节变成替换符 ，报告里的乱码就是这么来的；
        # 改用增量解码器，没解完的字节序列留到下一片再解。
        decoder = codecs.getincrementaldecoder("utf-8")("replace")
        line_count = 0
        MAX_LINES = 50000  # 安全上限：超过5万行SSE视为异常
        event_types = {}   # 统计各事件类型出现次数（调试用）
        end_reason = "unknown"  # 流结束原因

        while True:
            chunk = resp.read(8192)
            if not chunk:
                buffer += decoder.decode(b"", final=True)
                end_reason = "connection_closed"
                break
            buffer += decoder.decode(chunk)

            lines = buffer.split("\n")
            buffer = lines.pop()  # 最后一行可能不完整

            for line in lines:
                line_count += 1
                if line_count > MAX_LINES:
                    end_reason = "max_lines_exceeded"
                    log.warning("agent.sse.max_lines", lines=line_count)
                    return "".join(answer_parts)  # 异常保护，直接返回已收到的内容

                line = line.strip()
                if not line.startswith("data:"):
                    continue

                json_str = line[5:].strip()
                if not json_str:
                    continue

                # ── [DONE] 信号 ──
                if json_str == "[DONE]":
                    end_reason = "done_signal"
                    log.debug("agent.sse.events", types=event_types, end=end_reason)
                    return "".join(answer_parts)

                try:
                    obj = json.loads(json_str)
                except json.JSONDecodeError:
                    continue

                obj_type = obj.get("object", "")
                content  = obj.get("content", {})

                # 统计事件类型
                event_types[obj_type] = event_types.get(obj_type, 0) + 1

                # ── complete → 流结束，立即退出 ──
                if obj_type == "complete":
                    end_reason = "complete_signal"
                    log.debug("agent.sse.events", types=event_types, end=end_reason)
                    break  # 跳出循环，在后面统一处理兆底逻辑

                # ── thought.delta → 思考过程（可选收集）──
                if obj_type == "thought.delta":
                    piece = ""
                    if isinstance(content, dict):
                        piece = content.get("data", "")
                    elif isinstance(content, list) and len(content) > 0:
                        first = content[0]
                        if isinstance(first, dict):
                            text_obj = first.get("text", {})
                            if isinstance(text_obj, dict):
                                piece = text_obj.get("value", "")
                    if piece:
                        if thought_parts is not None:
                            thought_parts.append(piece)
                        if thought_sink is not None:
                            thought_sink.append(piece)

                # ── message.delta → content[0].text.value（主要渲染输出）──
                elif obj_type == "message.delta":
                    if isinstance(content, list) and len(content) > 0:
                        first = content[0]
                        if isinstance(first, dict):
                            text_obj = first.get("text", {})
                            if isinstance(text_obj, dict):
                                answer_parts.append(text_obj.get("value", ""))

                # ── 新版 text.delta → content.data ──
                elif obj_type == "text.delta":
                    if isinstance(content, dict):
                        answer_parts.append(content.get("data", ""))

                # ── trace → 平台侧工具调用（仅 trace=true 时下发）──
                elif obj_type == "trace":
                    try:
                        inner = content.get("content", {}) if isinstance(content, dict) else {}
                        if trace_sink is not None:
                            call = parse_platform_call(inner.get("output", ""))
                            if call:
                                trace_sink.append(call)
                        if catalog_sink is not None and not catalog_sink:
                            # 目录来自 trace 的 input（平台发给模型的工具说明），
                            # 每个会话都一样，取到一次即可，不必重复解析。
                            found = parse_platform_catalog(inner.get("input", ""))
                            if found:
                                catalog_sink.extend(found)
                    except Exception:
                        pass

                # ── 未知事件类型 → 记录调试日志 ──
                elif obj_type not in ("thought.delta",):
                    log.debug("agent.sse.unknown_event", type=obj_type,
                              content_snippet=str(content)[:200])
                    # ── 平台显式错误事件 → 抛出并保留原始 errorMsg（如
                    #    "current agent has been offline"），避免被“空回复”掩盖 ──
                    if obj_type == "error" or (
                            isinstance(content, dict)
                            and (content.get("errorMsg") or content.get("errorName"))):
                        msg = str(content.get("errorMsg")
                                  or content.get("errorName")
                                  or content)[:200]
                        raise RuntimeError(f"平台返回错误（{obj_type}）: {msg}")

        # ── 思考链兆底：当终答太短且思考链有实质内容时，回退到思考链 ──
        answer_text = "".join(answer_parts)
        if (collect_thought and thought_parts
                and len(answer_text.strip()) < 200
                and len("".join(thought_parts)) > 500):
            fallback = "".join(thought_parts)
            log.warning("agent.sse.thought_fallback",
                        answer_len=len(answer_text),
                        thought_len=len(fallback),
                        types=event_types)
            return fallback

        if end_reason != "complete_signal" and end_reason != "done_signal":
            log.warning("agent.sse.ended_unexpectedly", types=event_types,
                         end=end_reason, lines=line_count,
                         answer_len=len(answer_text))
        return answer_text

    # ═══════════════════════════════════════════════════
    #  会话管理
    # ═══════════════════════════════════════════════════

    def _create_session(self) -> str:
        """创建 Agent 会话，返回 uniqueCode（即 sessionId）"""
        resp = self._request("createSession", {
            "agentCode": self.agent_code,
            "agentVersion": self.agent_version,
        })

        if not resp.get("success"):
            raise RuntimeError(f"createSession 失败: {resp}")

        unique_code = resp["data"]["uniqueCode"]
        log.info("agent.session.created",
                 agent=self.name,
                 unique_code=unique_code)
        return unique_code

    # ═══════════════════════════════════════════════════
    #  核心方法
    # ═══════════════════════════════════════════════════

    # sim_agent 等已知“终答只剩收尾语”问题的 Agent，启用思考链兆底
    COLLECT_THOUGHT_AGENTS = {"sim_agent"}

    def think(self, task: str, max_retries: int = 1) -> str:
        if self._provider is not None:
            from core.tool_driver import ask_with_tools
            return ask_with_tools(self, task, max_retries=max_retries)
        return self._think_once(task, max_retries=max_retries)

    def _think_once(self, task: str, max_retries: int = 1) -> str:
        """把任务发给模型，返回单轮回复。

        每次调用（含每次重试）都开独立会话：一是避免旧 session 状态污染，
        二是平台对同一会话加了并发锁（errorCode 90010 PROCESS_CONCURRENCY_LOCK
        “当前会话正在处理上个请求,请稍后”）——分段统稿会用多个线程并发调同一个
        report_agent，共用会话时两边会互相打死。

        max_retries 默认 1（最多打两次平台请求）。这一默认值改过两次，理由都记在
        is_retryable_error 上方：
          · 初版默认 2（三次请求），实测把失败从"一次"放大成"三次"——verify_agent
            发起 2 次提问产生 6 次 think.failed，report_agent 发起 9 次产生 21 次。
          · 于是改成 0（只打一次），并把这些错误判为不可重试。但该判断源于一个
            错误的假设：那些 errorMsg 其实是**平台侧 LLM 的单次抽样失败**，不是
            对请求的语义否决。探针实测首次成功率 25%、失败后重试救回率 17%，两者
            同量级，说明重发是一次独立的重新抽样。
          · 因此定为 1：两次请求，比初版的三次更省，却能把 verify_agent 的整体
            失败率从 63% 降到 40%。重试仅对 is_retryable_error 为真的错误发生，
            且带指数退避（2s），不会背靠背猛打。
        批量评测等需要更高成功率的调用方可显式传更大的 max_retries。
        """
        log.info("agent.think.start", agent=self.name, task=task[:100])
        last_error = None

        for attempt in range(1, max_retries + 2):
            from core.execution import prepare_model, check_control, record_evidence
            request_task = prepare_model(self, task)
            try:
                if self._provider is not None:
                    self.platform_tools = []
                    text = self._provider.complete(request_task, config.REQUEST_TIMEOUT)
                    record_evidence("model_response", {"agent": getattr(self, "logical_name", self.name), "provider_agent": self.name, "content": text})
                    check_control()
                    if not text or not text.strip():
                        last_error = RuntimeError(
                            f"Agent '{self.name}' 返回空回复（第 {attempt} 次）")
                        continue
                    log.info("agent.think.done", agent=self.name,
                             reply_len=len(text), reply=text[:100])
                    return text

                # 会话 ID 用局部变量，多线程并发调同一 Agent 时不会互相踩到
                session_id = self._create_session()
                self.session_id = session_id      # 仅作观测，请求本体不依赖它
                log.info("agent.think.new_session", agent=self.name,
                         attempt=attempt, session_id=session_id)

                body = {
                    "sessionId": session_id,
                    "stream": True,
                    "delta": True,
                    # trace=true 让平台额外下发 object="trace" 事件，其中带着
                    # Agent 实际发起的工具调用。平台侧挂载的知识库/Skill 调用
                    # 原本只出现在 thought.delta 里，本地看不见；这是唯一能把
                    # 它变成结构化事实的通道（见模块顶部 parse_platform_call）。
                    "trace": True,
                    "message": {
                        "text": request_task,
                        "metadata": {},
                        "attachments": [],
                    },
                }
                # kbIds 传给 /run 只是历史遗留：知识库实际由平台侧绑定在 Agent
                # 上（实测传与不传，Agent 都报"检索到 N 条片段"），这里保留是
                # 为了兼容仍依赖该字段的部署，不承担挂载职责。
                if self.kb_ids:
                    body["knowledge"] = {"baseIds": self.kb_ids}
                    log.debug("agent.think.with_kb", agent=self.name, kb_ids=self.kb_ids)

                platform_calls = []
                thought_sink = []
                catalog_sink = []
                text = self._request_sse(
                    "run", body,
                    collect_thought=(self.name in self.COLLECT_THOUGHT_AGENTS),
                    trace_sink=platform_calls, thought_sink=thought_sink,
                    catalog_sink=catalog_sink)
                record_evidence("model_response", {"agent": getattr(self, "logical_name", self.name), "provider_agent": self.name, "content": text,
                                                   "platform_tools": platform_calls})
                check_control()

                # trace 缺失时退回思考文本痕迹。thought_sink 与 collect_thought
                # 相互独立：后者决定思考链是否参与答案兆底，前者只供识别工具，
                # 因此这里无论 Agent 是否在兆底名单里都有原文可用。
                if not platform_calls:
                    platform_calls = _platform_tools_from_thought("".join(thought_sink))

                seen, deduped = set(), []
                for c in platform_calls:
                    key = (c.get("name"), c.get("query"))
                    if key in seen:
                        continue
                    seen.add(key)
                    deduped.append(c)
                self.platform_tools = deduped
                if catalog_sink:
                    # 平台为该 Agent 挂载的工具目录（trace 的 input 里带的一手清单）。
                    # 与 platform_tools 的区别：那是"本次真的调了什么"，
                    # 这是"平台上挂了什么可供调用"。
                    self.platform_tool_catalog = catalog_sink
                if deduped:
                    log.info("agent.platform_tools", agent=self.name,
                             calls=[c.get("name") for c in deduped])

                # 完全没有终答时，用思考链兜一把。
                #
                # 注意这里**不能**放宽成"终答较短就兜底"：实测 hw_agent 返回 77 字
                # 的准确答案、思考链却有 3745 字，按长度兜底会把干净答案换成一大段
                # 原始推理，是净损失。只有"一个字都没有"才是真缺答案。
                # （sim_agent 那种"终答只剩收尾语"的宽容阈值仍由
                #  COLLECT_THOUGHT_AGENTS 单独控制，不受此处影响。）
                if not text or not text.strip():
                    rescue = "".join(thought_sink).strip()
                    if len(rescue) > 500:
                        log.warning("agent.think.thought_rescue",
                                    agent=self.name, attempt=attempt,
                                    thought_len=len(rescue))
                        return rescue
                    log.warning("agent.think.empty_reply",
                                agent=self.name, attempt=attempt)
                    last_error = RuntimeError(
                        f"Agent '{self.name}' 返回空回复（第 {attempt} 次）"
                    )
                    continue  # 重试

                log.info("agent.think.done", agent=self.name,
                         reply_len=len(text), reply=text[:100])
                return text

            except Exception as e:
                log.error("agent.think.failed", agent=self.name,
                          attempt=attempt, error=str(e))
                last_error = e
                # 平台已确定性否决这次请求（语义拒绝/会话失效）→ 立即放弃，
                # 把决定权交给调用方的降级路径，别再打一次同样的请求。
                if not is_retryable_error(e):
                    log.warning("agent.think.non_retryable", agent=self.name,
                                attempt=attempt, error=str(e)[:120])
                    raise
                # 网络抖动/网关限流时指数退避（2/4 秒），避免连续猛打加剧连接被重置（WinError 10054/10051）
                if attempt < max_retries + 1:
                    time.sleep(2 ** attempt)
                continue  # 重试

        # 所有重试都失败
        raise last_error

    # ═══════════════════════════════════════════════════
    #  消息传递（本地，不走网络）
    # ═══════════════════════════════════════════════════

    def send(self, to_agent: "AgentNode", msg_type: str, content: str):
        """向另一个节点发消息

        有 bus → 走总线路由；无 bus → 直写对方 inbox
        """
        msg = {
            "from": self.name,
            "to": to_agent.name,
            "type": msg_type,
            "content": content,
            "timestamp": datetime.now().isoformat(),
        }

        if self.bus:
            self.bus.post(msg)
        else:
            to_agent.inbox.append(msg)

        log.info(
            "agent.message",
            sender=msg["from"],
            receiver=msg["to"],
            type=msg_type,
            via="bus" if self.bus else "direct",
        )
        return msg

    def fetch_messages(self) -> list:
        """从总线取回发给自己的消息"""
        if self.bus:
            return self.bus.fetch(self.name)
        return []
