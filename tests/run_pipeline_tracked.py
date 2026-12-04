# -*- coding: utf-8 -*-
"""带进度文件的流水线运行器（替代黑盒的 run_pipeline_demo）。

  python tests/run_pipeline_tracked.py <名称> "<课题>" [--no-web]

实时写：
  outputs/<名称>.progress.jsonl   每个阶段 start/done 的时间戳与耗时（一行一个事件）
  outputs/<名称>.log              stdout（逐行刷新，不再缓冲到结束才出）
  outputs/<名称>.result.json      跑完后的结构化结果摘要（专家字数、校验结论、报告路径）
随时可用：python tests/run_pipeline_tracked.py --status <名称>
"""
import io
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
OUT = os.path.join(ROOT, "outputs")
os.makedirs(OUT, exist_ok=True)


def status(name):
    p = os.path.join(OUT, name + ".progress.jsonl")
    if not os.path.exists(p):
        print("无进度文件:", p)
        return
    rows = [json.loads(x) for x in open(p, encoding="utf-8") if x.strip()]
    now = time.time()
    for r in rows:
        print(f"{time.strftime('%H:%M:%S', time.localtime(r['t']))}  {r['event']:<22} {r.get('detail', '')}")
    last = rows[-1]
    print(f"\n最近事件距今 {int(now - last['t'])}s；总已用 {int(now - rows[0]['t'])}s")


def main():
    if "--status" in sys.argv:
        status(sys.argv[sys.argv.index("--status") + 1])
        return
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    name, topic = args[0], args[1]
    use_web = "--no-web" not in sys.argv
    prog = os.path.join(OUT, name + ".progress.jsonl")
    open(prog, "w").close()

    def emit(event, detail=""):
        with open(prog, "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": time.time(), "event": event, "detail": detail}, ensure_ascii=False) + "\n")

    # stdout 逐行落盘，并同步写日志文件
    logf = open(os.path.join(OUT, name + ".log"), "w", encoding="utf-8", buffering=1)

    class Tee(io.TextIOBase):
        def write(self, s):
            logf.write(s)
            sys.__stdout__.write(s)
            return len(s)

        def flush(self):
            logf.flush()
            sys.__stdout__.flush()

    sys.stdout = Tee()

    from web.routes.helpers import get_agents, get_orchestrator
    from core.pipeline import ResearchPipeline

    agents = get_agents()
    emit("agents_loaded", ",".join(agents))
    pipe = ResearchPipeline(get_orchestrator(), agents)
    t0 = time.time()
    starts = {}

    def on_progress(sid, nm, st, detail=""):
        if st == "start":
            starts[sid] = time.time()
            emit(f"step{sid}_start", nm)
        else:
            emit(f"step{sid}_{st}", f"{nm} {detail} ({int(time.time() - starts.get(sid, t0))}s)")

    emit("run_start", topic[:80])
    try:
        res = pipe.run(topic, use_web=use_web, make_report=True, on_progress=on_progress)
    except Exception as e:  # noqa: BLE001
        emit("run_failed", f"{type(e).__name__}: {e}"[:300])
        raise
    emit("run_done", f"{int(time.time() - t0)}s report={res.get('report_path')}")
    summary = {
        "topic": res.get("topic"), "seconds": int(time.time() - t0),
        "report_path": res.get("report_path"),
        "experts": [{"expert": e.get("expert"), "chars": len(e.get("answer") or ""),
                     "images": len(e.get("images") or []),
                     "hw_check_ok": (e.get("hw_check") or {}).get("ok"),
                     "tools": e.get("tools_used")} for e in res.get("experts", [])],
        "verdict_head": (res.get("verdict") or "")[:400],
    }
    with open(os.path.join(OUT, name + ".result.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    print(json.dumps(summary, ensure_ascii=False, indent=2)[:1500])


if __name__ == "__main__":
    main()
