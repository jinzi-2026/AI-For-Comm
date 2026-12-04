# -*- coding: utf-8 -*-
"""平台侧工具调用解析回归（不联网）。

背景：平台把知识库检索 / Skill 挂在 Agent 上、在平台自己的循环里调用，
本地发起的 /run 看不到。2026-10-09 实测发现 /run 带 trace=true 时平台会
额外下发 object="trace" 事件，其 content.content.output 就是 Agent 实际
发起的那次调用，形如：

    {"action":"2302c829-...","actionName":"3GPP知识库检索",
     "thought":"...","actionParam":{"kbCode":"...","query":"..."}}

本测试锁定三件事：
  1. parse_platform_call 能从 trace 的 output 里取出 工具名/工具码/查询词；
  2. 平台的「终止交互」内置工具（fr）不算业务工具，必须被滤掉；
  3. trace 完全缺失时，_platform_tools_from_thought 能从思考文本兜出工具名。

运行：python tests/test_platform_tools.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.agent_node import (                      # noqa: E402
    _platform_tools_from_thought, _unescape_platform_text,
    parse_platform_call, parse_platform_catalog,
)

PASSED = [0, 0]


def check(name, cond, detail=""):
    if cond:
        PASSED[0] += 1
        print(f"  [PASS] {name}" + (f" — {detail}" if detail else ""))
    else:
        PASSED[1] += 1
        print(f"  [FAIL] {name}" + (f" — {detail}" if detail else ""))


# 摘自真实 trace 事件（2026-10-09 comm_agent 实测），保留原始分隔与转义
REAL_OUTPUT = (
    '```json\n{\n\t"action": "2302c829-e109-4d5a-ba5e-70fed509eeef",\n'
    '\t"actionName": "3GPP知识库检索",\n'
    '\t"thought": "用户需要查询3GPP TS 38.211中SSB的时频结构，我将调用该工具。",\n'
    '\t"actionParam": {\n\t\t"kbCode": "anb7bpimm2jn",\n'
    '\t\t"query": "3GPP TS 38.211 SSB 时频结构",\n'
    '\t\t"score": 0.01,\n\t\t"limit": 10\n\t}\n}\n```'
)

TERMINAL_OUTPUT = (
    '```json\n{\n\t"action": "fr",\n\t"actionName": "最终结果输出",\n'
    '\t"actionParam": {"content": "最终答案"}\n}\n```'
)


# ── 1. 从真实 trace 输出里解析 ────────────────────────────────
def case_parse_real():
    print("\n[1] 解析真实 trace 输出")
    c = parse_platform_call(REAL_OUTPUT)
    check("返回非空", bool(c), repr(c)[:80])
    check("工具名正确", c.get("name") == "3GPP知识库检索", repr(c.get("name")))
    check("工具码正确",
          c.get("action") == "2302c829-e109-4d5a-ba5e-70fed509eeef",
          repr(c.get("action")))
    check("查询词正确",
          c.get("query") == "3GPP TS 38.211 SSB 时频结构", repr(c.get("query")))


# ── 2. 内置终止工具必须被滤掉 ─────────────────────────────────
def case_terminal_filtered():
    print("\n[2] 滤掉平台内置终止工具")
    check("fr(最终结果输出) 不被当作业务工具",
          parse_platform_call(TERMINAL_OUTPUT) == {},
          repr(parse_platform_call(TERMINAL_OUTPUT)))
    check("fr 出现在思考兜底里也被滤掉",
          _platform_tools_from_thought(TERMINAL_OUTPUT) == [])


# ── 3. 异常输入不崩 ──────────────────────────────────────────
def case_robust():
    print("\n[3] 异常输入")
    for bad in ("", None, "没有任何 JSON", "{", '{"actionName":""}', 123, []):
        try:
            r = parse_platform_call(bad)
            ok = isinstance(r, dict)
        except Exception as e:
            ok = False
            r = f"{type(e).__name__}: {e}"
        check(f"输入 {bad!r:.24} 不抛异常", ok, str(r)[:60])


# ── 4. trace 缺失时从思考文本兜底 ────────────────────────────
def case_thought_fallback():
    print("\n[4] trace 缺失时从思考文本兜底")
    thought = (
        "我需要使用提供的工具。\n查看可用的工具：\n"
        '- "3GPP知识库检索" (code: 2302c829-e109-4d5a-ba5e-70fed509eeef)\n'
        "Observation: 成功检索到了10条片段。\n"
        '{"action":"2302c829-e109-4d5a-ba5e-70fed509eeef",'
        '"actionName":"3GPP知识库检索"}'
    )
    out = _platform_tools_from_thought(thought)
    names = [c["name"] for c in out]
    check("认出 3GPP知识库检索", "3GPP知识库检索" in names, repr(names))
    check("同工具去重后只出现一次", names.count("3GPP知识库检索") == 1, repr(names))
    check("兜底条目不含查询词（认不出参数）",
          all(c["query"] == "" for c in out))

    # 思考文本里没有任何工具痕迹时不该误报
    check("无关思考文本返回空列表",
          _platform_tools_from_thought("这是一段普通推理，没有工具调用。") == [])
    check("空输入返回空列表", _platform_tools_from_thought("") == [])


# 平台把 trace 的 input 当嵌套 JSON 字符串下发，引号被转义成 \" 、换行成 \n
# （2026-10-09 实测）。不解码的话工具目录永远解析不出来 —— 这正是最初的 bug。
ESCAPED_INPUT = (
    '{"__messages":[{"content":"You have access to the following tools:'
    '\\n```json\\n[\\n\\t{\\n\\t\\t\\"code\\":\\"2302c829-e109-4d5a-ba5e-70fed509eeef\\",'
    '\\n\\t\\t\\"name\\":\\"3GPP知识库检索\\",\\n\\t\\t\\"description\\":\\"当用户询问3GPP规范…\\"'
    '\\n\\t},\\n\\t{\\n\\t\\t\\"code\\":\\"fr\\",\\n\\t\\t\\"name\\":\\"最终结果输出\\"\\n\\t}'
    '\\n]\\n```\\n\\nUse a json blob…","role":"system"}]}'
)


# ── 5. 平台挂载的工具目录 ────────────────────────────────────
def case_catalog():
    print("\n[5] 平台挂载的工具目录（trace 的 input）")
    cat = parse_platform_catalog(ESCAPED_INPUT)
    names = [c["name"] for c in cat]
    check("从转义 JSON 里解出目录", bool(cat), repr(cat)[:90])
    check("工具名正确", names == ["3GPP知识库检索"], repr(names))
    check("工具码正确",
          cat and cat[0]["code"] == "2302c829-e109-4d5a-ba5e-70fed509eeef")
    check("终止工具 fr 被滤掉", "最终结果输出" not in names, repr(names))

    check("没有工具说明段时返回空列表",
          parse_platform_catalog('{"content":"普通提示词，没有工具"}') == [])
    check("空输入返回空列表", parse_platform_catalog("") == [])
    check("非字符串输入返回空列表", parse_platform_catalog(None) == [])

    # 目录里嵌着 "required":[...] 方括号；不该被它提前截断
    multi = ('You have access to the following tools:```json\n['
             '{"code":"a-1","name":"工具甲","parameters":{"required":["x","y"]}},'
             '{"code":"b-2","name":"工具乙","parameters":{"required":["z"]}}'
             ']\n```')
    got = [c["name"] for c in parse_platform_catalog(multi)]
    check("嵌套 required 数组不截断目录", got == ["工具甲", "工具乙"], repr(got))


# ── 6. 转义还原 ──────────────────────────────────────────────
def case_unescape():
    print("\n[6] 转义还原")
    check("还原被转义的引号",
          _unescape_platform_text('\\"code\\"') == '"code"')
    check("还原被转义的换行",
          _unescape_platform_text("a\\nb") == "a\nb")
    check("无反义序列时原样返回",
          _unescape_platform_text("普通中文文本") == "普通中文文本")
    check("反斜杠字面量不被吃掉",
          _unescape_platform_text("C:\\\\path") == "C:\\path")


if __name__ == "__main__":
    case_parse_real()
    case_terminal_filtered()
    case_robust()
    case_thought_fallback()
    case_catalog()
    case_unescape()
    print("\n" + "=" * 60)
    print(f"总计: {PASSED[0]}/{PASSED[0] + PASSED[1]} 项通过")
    sys.exit(1 if PASSED[1] else 0)
