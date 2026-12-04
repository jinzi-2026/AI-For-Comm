# -*- coding: utf-8 -*-
"""本地实跑演示 —— 真实调用平台 Agent，产出独立 HTML 报告。

走的是生产路径（web/routes/helpers.get_agents + core/tool_driver.ask_with_tools），
不是另写一套调用，所以报告里出现的本地工具/平台工具就是用户在网页上会看到的。

用法：
    python tests/run_live_demo.py            # 默认 3 个问题
    python tests/run_live_demo.py --all      # 7 位专家各一问
    python tests/run_live_demo.py --out D:\\某目录
"""
import argparse
import html
import json
import os
import sys
import time
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from core.tool_driver import ask_with_tools            # noqa: E402
from web.routes.helpers import get_agents, route_question  # noqa: E402
from tools import label as tool_label                  # noqa: E402

# 默认选题：覆盖「能预跑本地工具」「必须用平台知识库」两类
DEFAULT_CASES = [
    "请计算 20MHz 带宽、信噪比 10dB 下的香农信道容量",
    "5G 随机接入流程的信令是怎样的？",
    "用 Verilog 设计一个 BPSK 调制模块",
]

ALL_CASES = [
    "请推导香农信道容量公式，并解释各参数含义",
    "5G 随机接入流程的信令是怎样的？",
    "用 Verilog 设计一个 BPSK 调制模块",
    "写一段 BPSK 在 AWGN 信道下的蒙特卡洛仿真代码",
    "帮我调研 MIMO-OFDM 信道容量研究的代表性文献",
    "如何校验一份通信仿真研究报告的正确性？",
    "把前面几位专家的结论整理成一份结构化研究报告的提纲",
]


def run_case(agent, question: str) -> dict:
    """问一个问题，收集回答 + 两类工具。返回结构化结果。"""
    tools_used = []

    def _on_event(rnd, calls, blocks):
        tools_used.extend(c["name"] for c in calls)

    t0 = time.time()
    rec = {"question": question, "agent": agent.name, "ok": True}
    try:
        answer = ask_with_tools(agent, question, on_event=_on_event,
                                preflight_ctx=question)
        rec["answer"] = answer
        rec["tools_text"] = "、".join(
            tool_label(n) for n in dict.fromkeys(tools_used))
        p = list(dict.fromkeys(c.get("name") for c in
                               getattr(agent, "platform_tools", []) if c.get("name")))
        rec["platform_tools"] = p
        rec["platform_tools_text"] = "、".join(p)
        # 平台侧那次调用的原始参数（工具码 / 检索词），报告里折叠展示
        rec["platform_calls"] = list(getattr(agent, "platform_tools", []) or [])
        rec["catalog"] = list(getattr(agent, "platform_tool_catalog", []) or [])
    except Exception as e:
        rec["ok"] = False
        rec["answer"] = f"{type(e).__name__}: {e}"
        rec["traceback"] = traceback.format_exc()[-2000:]
        rec["tools_text"] = ""
        rec["platform_tools_text"] = ""
        rec["platform_calls"] = []
        rec["catalog"] = []
    rec["seconds"] = round(time.time() - t0, 1)
    return rec


# 设计令牌与版式取自 skills/research-report-aesthetic/SKILL.md（"靛蓝瓷"主题）：
# 瓷白正文 + 靛蓝扉页 + 琥珀金强调；正文栏宽 ≤720px，行高 1.8，圆角 ≤6px，
# 打印时不铺黑底（省墨）。与 core/report.py 的 _RESEARCH_STYLE_V2 同源。
CSS = """
*{box-sizing:border-box;margin:0;padding:0}
:root{
 --ink:#0a1f3d;          /* 靛蓝：扉页 */
 --ink-tint:#152a4a;
 --paper:#f1f3f5;        /* 纸色：正文区 */
 --paper-tint:#e4e8ec;
 --gold:#c9973f;         /* 琥珀金：强调 */
 --hairline:#d5dbe2;
 --text:#1a2332;
 --muted:#5b6472;
 --fail:#b03030;
 --serif:"Songti SC","STSong","Noto Serif SC","SimSun",serif;
 --sans:"PingFang SC","Microsoft YaHei","Noto Sans SC",sans-serif;
 --mono:"JetBrains Mono","Consolas",monospace;
}
body{background:var(--paper);color:var(--text);font-family:var(--sans);
 font-size:15px;line-height:1.8}

/* ── 扉页：满幅靛蓝 + 衬线标题 ── */
.cover{background:var(--ink);color:var(--paper);padding:72px 32px 52px;position:relative;overflow:hidden}
.cover::before{content:"";position:absolute;top:0;right:0;width:44%;height:100%;
 background:radial-gradient(ellipse at 70% 18%,rgba(201,151,63,.14),transparent 62%);pointer-events:none}
.cover-inner{max-width:920px;margin:0 auto;position:relative}
.cover .eyebrow{font-size:12px;letter-spacing:.45em;color:var(--gold);
 text-transform:uppercase;margin-bottom:24px}
.cover h1{font-family:var(--serif);font-size:38px;font-weight:700;line-height:1.35}
.cover .badge{display:inline-block;margin-top:26px;padding:6px 18px;border:1px solid var(--gold);
 background:rgba(201,151,63,.14);color:#f5d7a3;border-radius:2px;
 font-size:14px;font-weight:700;letter-spacing:.1em}
.cover .meta-row{margin-top:32px;padding-top:14px;display:flex;flex-wrap:wrap;
 border-top:1px solid rgba(241,243,245,.22)}
.cover .meta-item{padding-right:26px;margin-right:26px;font-size:13px;color:rgba(241,243,245,.72)}
.cover .meta-item b{color:var(--paper);font-weight:600;margin-left:8px}

/* ── 正文：栏宽 ≤720px ── */
.wrap{max-width:720px;margin:0 auto;padding:48px 24px 40px}
.sec-head{display:flex;align-items:baseline;gap:14px;border-bottom:1px solid var(--ink);
 padding-bottom:10px;margin:0 0 24px}
.sec-no{font-family:var(--serif);font-size:28px;color:var(--gold);font-weight:700;line-height:1}
.sec-head h2{font-family:var(--serif);font-size:21px;font-weight:700;color:var(--ink)}

/* ── 汇总数字 ── */
.summary-bar{display:flex;gap:28px;flex-wrap:wrap;margin-bottom:34px}
.summary-bar div{font-size:12.5px;color:var(--muted)}
.summary-bar b{display:block;font-family:var(--serif);font-size:26px;
 color:var(--ink);font-weight:700;line-height:1.2}

.card{background:#fff;border:1px solid var(--hairline);border-radius:6px;
 padding:22px 26px;margin-bottom:18px}
.q{font-family:var(--serif);font-size:16px;font-weight:700;color:var(--ink);margin-bottom:12px}
.meta{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:16px}
.tag{font-size:12px;padding:2px 10px;border-radius:2px;border:1px solid var(--hairline);
 color:var(--ink-tint);background:var(--paper)}
.tag-agent{color:var(--ink);border-color:var(--ink);background:#fff;font-weight:600}
.tag-local{color:#3a4a63;border-color:#c3ccd8;background:var(--paper-tint)}
.tag-plat{color:#8a6420;border-color:var(--gold);background:rgba(201,151,63,.12)}
.tag-fail{color:var(--fail);border-color:#d9a3a3;background:rgba(176,48,48,.08)}

.ans{white-space:pre-wrap;word-break:break-word;color:var(--text);
 line-height:1.8;font-size:14.5px}
details{margin-top:16px;border-top:1px dashed var(--hairline);padding-top:12px}
summary{cursor:pointer;color:var(--muted);font-size:13px;user-select:none}
summary::before{content:"▸";color:var(--gold);margin-right:8px}
details[open] summary::before{content:"▾"}
pre{background:var(--paper-tint);border:1px solid var(--hairline);border-radius:4px;
 padding:14px;overflow:auto;font-family:var(--mono);font-size:12.5px;
 color:var(--ink-tint);margin-top:10px;white-space:pre-wrap;word-wrap:break-word}
.footer{max-width:720px;margin:0 auto;padding:28px 24px 44px;border-top:1px solid var(--hairline);
 text-align:center;color:#9aa3b0;font-size:12px}

@media print{
  body{background:#fff}
  .cover{-webkit-print-color-adjust:exact;print-color-adjust:exact;padding:44px 28px}
  .card{page-break-inside:avoid}
}
@media (max-width:760px){.cover h1{font-size:27px}}
"""


def render(records: list, meta: dict) -> str:
    total = len(records)
    ok = sum(1 for r in records if r["ok"])
    plat = sum(1 for r in records if r.get("platform_tools_text"))
    local = sum(1 for r in records if r.get("tools_text"))
    rows = []

    for i, r in enumerate(records, 1):
        tags = [f'<span class="tag tag-agent">⌁ {html.escape(r["agent"])}</span>',
                f'<span class="tag">{r["seconds"]}s</span>',
                f'<span class="tag">{len(r.get("answer",""))} 字</span>']
        if not r["ok"]:
            tags.append('<span class="tag tag-fail">✕ 调用失败</span>')
        if r.get("tools_text"):
            tags.append(f'<span class="tag tag-local">本地工具：'
                        f'{html.escape(r["tools_text"])}</span>')
        if r.get("platform_tools_text"):
            tags.append(f'<span class="tag tag-plat">平台工具：'
                        f'{html.escape(r["platform_tools_text"])}</span>')

        detail = ""
        if r.get("platform_calls"):
            detail += ("<details><summary>平台侧原始调用参数</summary><pre>"
                       + html.escape(json.dumps(r["platform_calls"],
                                                ensure_ascii=False, indent=2))
                       + "</pre></details>")
        if r.get("catalog"):
            detail += ("<details><summary>平台上挂载的工具目录</summary><pre>"
                       + html.escape(json.dumps(r["catalog"],
                                                ensure_ascii=False, indent=2))
                       + "</pre></details>")
        if r.get("traceback"):
            detail += ("<details><summary>异常堆栈</summary><pre>"
                       + html.escape(r["traceback"]) + "</pre></details>")

        rows.append(
            f'<div class="card"><div class="q">{i}. {html.escape(r["question"])}</div>'
            f'<div class="meta">{"".join(tags)}</div>'
            f'<div class="ans">{html.escape(r.get("answer",""))}</div>'
            f'{detail}</div>')

    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>本地实跑测试报告</title><style>{CSS}</style></head>
<body>

<div class="cover"><div class="cover-inner">
 <div class="eyebrow">Multi-Agent Live Test</div>
 <h1>通信领域多智能体协作系统<br>本地实跑测试报告</h1>
 <div class="badge">{ok}/{total} 调用成功</div>
 <div class="meta-row">
  <div class="meta-item">生成时间<b>{html.escape(meta["time"])}</b></div>
  <div class="meta-item">平台<b>{html.escape(meta["base"])}</b></div>
  <div class="meta-item">调用链<b>get_agents → ask_with_tools</b></div>
 </div>
</div></div>

<div class="wrap">
 <section>
  <div class="sec-head"><span class="sec-no">00</span><h2>汇总</h2></div>
  <div class="summary-bar">
   <div><b>{ok}/{total}</b>调用成功</div>
   <div><b>{local}</b>用到本地工具</div>
   <div><b>{plat}</b>用到平台工具</div>
  </div>
 </section>
 <section>
  <div class="sec-head"><span class="sec-no">01</span><h2>逐题实录</h2></div>
  {"".join(rows)}
 </section>
</div>

<div class="footer">本报告由本地编排器实跑生成 · 版式遵循
 skills/research-report-aesthetic（靛蓝瓷）· 瓷白正文，打印不铺黑底</div>
</body></html>"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true", help="7 位专家各一问")
    ap.add_argument("--out", default=os.path.join(ROOT, "outputs"),
                    help="HTML 输出目录")
    ap.add_argument("--tag", default="", help="文件名后缀")
    args = ap.parse_args()

    cases = ALL_CASES if args.all else DEFAULT_CASES
    agents = get_agents()
    if not agents:
        print("未配置任何 Agent（检查 config.json）")
        return 1
    print(f"已加载 {len(agents)} 个 Agent：{'、'.join(agents)}\n")

    records = []
    for i, q in enumerate(cases, 1):
        target = route_question(q)
        if target not in agents:
            target = next(iter(agents))
        print(f"[{i}/{len(cases)}] → {target}：{q[:40]}")
        rec = run_case(agents[target], q)
        flag = "OK " if rec["ok"] else "FAIL"
        print(f"        {flag} {rec['seconds']}s  "
              f"本地[{rec['tools_text'] or '—'}]  "
              f"平台[{rec['platform_tools_text'] or '—'}]")
        records.append(rec)

    from core.config import OPENTREK_BASE_URL
    # 只取 origin，避免把带密钥的完整 URL 写进报告
    base = OPENTREK_BASE_URL.split("/sfm-agent-studio")[0]
    os.makedirs(args.out, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    name = f"live-demo{'-' + args.tag if args.tag else ''}-{stamp}.html"
    path = os.path.join(args.out, name)
    with open(path, "w", encoding="utf-8") as f:
        f.write(render(records, {"time": time.strftime("%Y-%m-%d %H:%M:%S"),
                                 "base": base}))
    print(f"\n报告已生成：{path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
