# -*- coding: utf-8 -*-
"""真实科研课题端到端测试。

走的是生产路径（与 Web 端 /pipeline 同一入口）：
    get_agents() → ResearchPipeline.run(topic) → core.report.generate_research_report()

报告由 core/report.py 的 _RESEARCH_STYLE_V2（"靛蓝瓷"主题）渲染，
即 skills/research-report-aesthetic/SKILL.md 规定的瓷白正文 + 靛蓝扉页版式。

用法：
    python tests/run_pipeline_demo.py
    python tests/run_pipeline_demo.py "你的课题"
    python tests/run_pipeline_demo.py --no-web "课题"     # 跳过公网检索，只用平台 KB
"""
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from web.routes.helpers import get_agents, get_orchestrator  # noqa: E402
from core.pipeline import ResearchPipeline                   # noqa: E402

DEFAULT_TOPIC = "面向 5G NR 的 MIMO-OFDM 系统信道容量与频谱效率分析"


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    use_web = "--no-web" not in sys.argv
    topic = args[0] if args else DEFAULT_TOPIC

    agents = get_agents()
    print(f"已加载 {len(agents)} 个 Agent: {', '.join(agents.keys())}")
    print(f"课题：{topic}")
    print(f"公网检索：{'开' if use_web else '关'}")
    print("─" * 60)

    pipe = ResearchPipeline(get_orchestrator(), agents)
    t0 = time.time()

    def on_progress(sid, name, status, detail=""):
        if status == "done":
            print(f"    [OK] {sid}/6 {name} {detail}")

    result = pipe.run(topic, use_web=use_web, make_report=True,
                      on_progress=on_progress)

    print("─" * 60)
    print(f"实际课题：{result['topic']}")
    print(f"子问题数：{len(result['plan'].get('angles', []))}")
    print(f"专家产出：{len(result['experts'])}")
    for e in result["experts"]:
        imgs = len(e.get("images") or [])
        print(f"    - {e.get('expert')}: {len(e.get('answer',''))} 字"
              + (f"，图表 {imgs} 张" if imgs else ""))
    print(f"校验结论：{(result['verdict'] or '')[:120]}")
    draft = result.get("draft") or {}
    print(f"统稿：{'有' if draft else '降级机械拼装'}"
          f"（核心发现 {len(draft.get('findings') or [])} 节）")
    print(f"总耗时：{time.time()-t0:.0f}s")
    print(f"报告路径：{result['report_path'] or '(未生成)'}")

    return result


if __name__ == "__main__":
    main()
