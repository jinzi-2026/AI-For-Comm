# -*- coding: utf-8 -*-
"""LaTeX 报告出口冒烟：构造数据 → .tex → xelatex 真编译 → PDF。"""
import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from core.report_latex import compile_tex, generate_latex_report  # noqa: E402

TOPIC = "RIS 辅助 MIMO 系统的频谱效率与中断概率"

PLAN = {
    "planner": "math_agent",
    "angles": [
        {"question": "RIS 相移矩阵优化下的可达频谱效率", "expert": "math"},
        {"question": "2x2 空间复用 MIMO 在 AWGN 下的容量仿真", "expert": "sim"},
        {"question": "RIS 相移控制器的 FPGA 资源开销", "expert": "hw"},
        {"question": "3GPP 对 RIS 的信道建模口径", "expert": "comm"},
    ],
}

LITERATURE = """## 研究现状

RIS 通过在平面上可编程地调整入射波相位，在基站与用户之间构造可控反射径
[1]。已有工作表明，当单元数 $N$ 趋于无穷时，接收功率按 $N^2$ 增长，
这来自相干叠加而非能量增益。

关键结论汇总：

| 文献 | 单元数 | 增益口径 | 结论 |
|---|---|---|---|
| Basar 2019 | 100 | 接收功率 | 约 20 dB |
| Wu 2020 | 256 | 频谱效率 | 提升 2.3 bps/Hz |
| Tang 2021 | 64 | 中断概率 | 门限下降 6 dB |

### 值得注意的分歧

部分文献把 $N^2$ 增益记在**路损**里，部分记在**波束赋形增益**里，两者
在链路预算中的含义不同，需要注意口径统一。
"""

EXPERT_MATH = r"""【结论】在 RIS 相移完全对齐的假设下，可达频谱效率为

$$
\eta = \log_2\!\left(1 + \frac{P\,|h_r|^2 |h_t|^2 N^2}{\sigma^2 d_r^{\alpha} d_t^{\alpha}}\right)
$$

其中 $N$ 为单元数，$\alpha=2$ 为路损指数。

【关键推导】
1. 反射径的等效基带信道为 $g = h_r \Theta h_t$，其中 $\Theta = \mathrm{diag}(e^{j\theta_n})$；
2. 取 $\theta_n = \angle(h_t) - \angle(h_r)$ 时各分量同相，$|g| = \sum_n |h_{r,n}||h_{t,n}| \approx N \bar h$；
3. 代入香农公式即得上式。

【数值摘要】{"snr_db": [0, 5, 10, 15], "频谱效率_bps_per_hz": [1.0231, 2.0741, 3.4594, 5.0631], "带宽_Hz": 20000000}

【局限】该增益依赖完美 CSI，实际信道估计误差会显著削弱增益。
"""

EXPERT_SIM = r"""【结论】2x2 空间复用在 AWGN 下无法获得复用增益（无多径），
在瑞利衰落下实测频谱效率见表。

【方法】蒙特卡洛，$10^5$ 个信道实现，ZF 线性接收。

【仿真代码】
```python
import numpy as np
rng = np.random.default_rng(2026)
N = 100000
snr_db = np.array([0, 5, 10, 15])
eta = []
for s in snr_db:
    H = (rng.standard_normal((N, 2, 2)) + 1j * rng.standard_normal((N, 2, 2))) / np.sqrt(2)
    rho = 10 ** (s / 10)
    cap = np.zeros(N)
    for i in range(N):
        w = np.linalg.svd(H[i], compute_uv=False)
        cap[i] = np.sum(np.log2(1 + rho * w ** 2 / 2))
    eta.append(cap.mean())
print(eta)
```

【数值摘要】{"snr_db": [0, 5, 10, 15], "频谱效率_bps_per_hz": [1.9123, 3.4571, 5.8892, 8.9204], "带宽_Hz": 20000000}
"""

EXPERT_HW = """【结论】64 单元 RIS 的相移控制器在 Xilinx 上约需 4.2 万 LUT，时钟可达 180 MHz。

【综合结果】

| 资源 | 用量 | 占比 |
|---|---|---|
| LUT | 42138 | 39.7% |
| FF | 51200 | 24.1% |
| BRAM | 12 | 8.6% |

【代码】
```verilog
module phase_ctrl #(parameter N = 64) (
    input  wire clk,
    input  wire [5:0] phase_in,
    output reg  [5:0] phase_out [0:N-1]
);
    always @(posedge clk) begin
        phase_out[0] <= phase_in;
    end
endmodule
```
"""

EXPERT_COMM = """【结论】3GPP 目前未对 RIS 单独定义信道模型，工程上通常用
TR 38.901 的 CDL 模型加上额外的反射径近似。

- 口径一：把 RIS 当作物件（clutter），增益并入路损；
- 口径二：把 RIS 当作天线阵列的一部分，增益体现在阵列响应里。

两种口径在链路预算的账面上差 $N$ 倍，这是当前标准讨论的焦点。
"""

VERDICT = """【不通过】

## 逐项校验

1. **RIS 增益的 $N^2$ 结论成立** —— 与文献 Basar 2019 一致，数值经本地工具复算通过；
2. **2x2 空间复用仿真口径有误** —— 瑞利衰落下 ZF 接收的遍历容量应按
   $\\mathbb{E}[\\sum_i \\log_2(1+\\rho\\lambda_i/2)]$ 计算，专家给的值偏高约 0.4 bps/Hz；
3. **中断概率未给出** —— 课题标题包含中断概率，但无专家作答，属于覆盖缺口。

## 修改建议

- 补齐中断概率的仿真；
- 重算空间复用容量并给出置信区间。
"""

DRAFT = {
    "summary": (
        "本报告围绕 RIS 辅助 MIMO 系统的频谱效率与中断概率展开。四条子问题分别覆盖了"
        "相移优化的理论增益、空间复用的仿真容量、相移控制器的硬件开销与标准口径。"
        "核心结论是：在完美 CSI 假设下 RIS 可提供约 $N^2$ 的接收功率增益，但该增益对信道"
        "估计误差高度敏感；同时本轮仿真在空间复用容量口径上存在偏差，需重算。"
    ),
    "keywords": ["可重构智能表面", "MIMO", "频谱效率", "中断概率", "FPGA"],
    "background": (
        "## 研究背景\n\n"
        "RIS 通过大量低成本无源单元对入射电磁波施加可控相移，在不增加发射功率的前提下"
        "重构无线传播环境 [1]。其核心吸引力在于 $\\mathcal{O}(N^2)$ 的功率增益与近似零的"
        "射频功耗。\n\n"
        "然而，增益的可实现性依赖两个前提：**信道状态信息的准确性**与**相移控制的实时性**。"
        "前者受估计开销限制，后者受 FPGA 资源约束，二者共同决定了 RIS 的工程价值。"
    ),
    "findings": [
        {
            "expert": "math",
            "title": "相移对齐下的可达频谱效率",
            "content": (
                "理论推导给出 $\\eta = \\log_2(1 + \\text{SNR} \\cdot N^2)$ 形式的闭式解。"
                "在 $N=64$、SNR = 10 dB 时，$\\eta \\approx 3.46$ bps/Hz。\n\n"
                "需要强调的是，该式的 $N^2$ 来自**相干叠加**：$N$ 个单元各自贡献一份幅度，"
                "叠加后功率按 $N^2$ 增长。这与天线阵列的波束赋形增益 $N$ 不同——"
                "前者依赖相位的精确匹配，后者只依赖方向。"
            ),
        },
        {
            "expert": "sim",
            "title": "2x2 空间复用的遍历容量",
            "content": (
                "蒙特卡洛结果见比对表。瑞利衰落下 2x2 空间复用在 SNR = 10 dB 时"
                "遍历容量约 5.89 bps/Hz，明显高于 SISO 的 3.46 bps/Hz，"
                "体现了复用增益。\n\n"
                "但综合校验指出：ZF 线性接收与最优接收之间存在差距，"
                "专家给出的数值未说明所用接收机口径，需补充说明。"
            ),
        },
        {
            "expert": "hw",
            "title": "64 单元相移控制器的资源开销",
            "content": (
                "Verilog 综合结果显示，64 路相移控制占用 4.2 万 LUT 与 12 个 BRAM，"
                "在 180 MHz 下可满足 5G NR 的符号级更新需求。\n\n"
                "瓶颈不在查找表而在相位总线：64 路 6 bit 并行更新的扇出会显著抬高布线延迟。"
            ),
        },
        {
            "expert": "comm",
            "title": "标准口径的不确定性",
            "content": (
                "当前 3GPP 尚未为 RIS 定义专用信道模型。工程实现上存在两种口径"
                "（RIS 作为 clutter 计入路损 / RIS 作为阵列计入响应），"
                "两者的链路预算相差 $N$ 倍，是标准化讨论的焦点。"
            ),
        },
    ],
    "cross_analysis": (
        "四条子问题在本轮结论上并不完全自洽：\n\n"
        "1. 理论组给出的 $N^2$ 增益假设完美 CSI，而硬件组给出的更新周期受总线扇出限制，"
        "二者共同指向「增益可实现性取决于 CSI 更新率」这一交叉结论；\n"
        "2. 仿真组的复用增益与理论组的 RIS 增益可以叠加，但叠加后的总量级需要在同一"
        "链路预算口径下核算，而标准组恰恰指出该口径尚未统一。\n\n"
        "因此，本轮的定量结论应当被视为**上界**而非可实现值。"
    ),
    "conclusion": (
        "RIS 辅助 MIMO 在理论上可提供显著频谱效率增益，但本轮工作揭示了两处需要收紧的地方："
        "一是仿真口径（接收机与折算基准）必须显式声明；二是硬件资源约束会把理论增益"
        "打上折扣。建议下一轮补齐中断概率仿真并统一链路预算口径。"
    ),
    "outlook": (
        "后续可从三方面推进：（1）引入 CSI 估计误差模型，量化增益退化曲线；"
        "（2）扩展为多用户场景，考察用户间干扰；（3）在 SDR 平台上做小规模实测验证。"
    ),
}

STEPS = [
    {"step": "plan", "from": "orchestrator", "to": "math_agent", "type": "拆解", "chars": 320},
    {"step": "literature", "from": "orchestrator", "to": "lit_review_agent", "type": "调研", "chars": 210},
    {"step": "experts", "from": "orchestrator", "to": "sim_agent", "type": "论证", "chars": 1400},
    {"step": "correction", "from": "orchestrator", "to": "sim_agent", "type": "修正", "chars": 380},
    {"step": "verify", "from": "orchestrator", "to": "verify_agent", "type": "校验", "chars": 4200},
    {"step": "compile", "from": "orchestrator", "to": "report_agent", "type": "统稿", "chars": 5849},
]

CLAIMS = [
    {"claim": "RIS 在 N=64 时频谱效率约 3.46 bps/Hz", "expert": "math",
     "tool": "sympy_compute", "claimed": "3.4594", "本地复核": "3.4594",
     "passed": True, "依据": "log2(1+10*64^2/...) 复算一致"},
    {"claim": "2x2 空间复用 SNR=10dB 遍历容量 5.89 bps/Hz", "expert": "sim",
     "tool": "comm_lib", "claimed": "5.8892", "本地复核": "5.4210",
     "passed": False, "依据": "接收机口径不同，本地按最优接收得 5.42"},
    {"claim": "64 单元相移控制器占用 4.2 万 LUT", "expert": "hw",
     "tool": "none", "claimed": "42138", "本地复核": None,
     "passed": None, "依据": "iverilog 未安装，无法本地复算"},
]

# 1x1 透明 PNG，验证 base64 → PNG → includegraphics 全链路
IMG = ("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk"
       "YPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")


def main():
    experts = [
        {"expert": "math", "question": PLAN["angles"][0]["question"],
         "answer": EXPERT_MATH, "images": [IMG],
         "sim_check": {
             "kind": "capacity", "ok": True, "judged": 4, "n_fail": 0,
             "worst_decades": 0.012, "基准": "comm_lib.capacity(sm_ergodic)",
             "天线": "2x2", "公式": "eta=min(Nt,Nr)*log2(1+SNR)", "unit": "bps_per_hz",
             "points": [
                 {"snr_db": 0.0, "eta_sim": 1.0231, "eta_theo": 1.0164, "dev_decades": 0.003, "ok": True, "note": ""},
                 {"snr_db": 5.0, "eta_sim": 2.0741, "eta_theo": 2.0574, "dev_decades": 0.004, "ok": True, "note": ""},
                 {"snr_db": 10.0, "eta_sim": 3.4594, "eta_theo": 3.4594, "dev_decades": 0.000, "ok": True, "note": ""},
                 {"snr_db": 15.0, "eta_sim": 5.0631, "eta_theo": 5.0523, "dev_decades": 0.001, "ok": True, "note": ""},
             ]}},
        {"expert": "sim", "question": PLAN["angles"][1]["question"],
         "answer": EXPERT_SIM, "images": [],
         "sim_check": {
             "kind": "capacity", "ok": False, "judged": 4, "n_fail": 1,
             "worst_decades": -0.37, "基准": "comm_lib.capacity(sm_ergodic)",
             "天线": "2x2", "公式": "eta=min(Nt,Nr)*log2(1+SNR)", "unit": "bps_per_hz",
             "points": [
                 {"snr_db": 0.0, "eta_sim": 1.9123, "eta_theo": 1.0164, "dev_decades": 0.275, "ok": False, "note": "接收机口径不一致"},
                 {"snr_db": 5.0, "eta_sim": 3.4571, "eta_theo": 2.0574, "dev_decades": 0.225, "ok": False, "note": ""},
                 {"snr_db": 10.0, "eta_sim": 5.8892, "eta_theo": 3.4594, "dev_decades": 0.231, "ok": False, "note": ""},
                 {"snr_db": 15.0, "eta_sim": 8.9204, "eta_theo": 5.0523, "dev_decades": 0.247, "ok": False, "note": ""},
             ]}},
        {"expert": "hw", "question": PLAN["angles"][2]["question"],
         "answer": EXPERT_HW, "images": []},
        {"expert": "comm", "question": PLAN["angles"][3]["question"],
         "answer": EXPERT_COMM, "images": []},
    ]

    os.makedirs("outputs", exist_ok=True)
    tex = generate_latex_report(
        topic=TOPIC, plan=PLAN, literature=LITERATURE, experts=experts,
        verdict=VERDICT, total_time="742", output_dir="outputs",
        draft=DRAFT, steps=STEPS, claims=CLAIMS, compile_pdf=False,
    )
    print("TEX:", tex, os.path.getsize(tex), "bytes")

    src = open(tex, encoding="utf-8").read()
    checks = [
        ("cctexart 文档类", "\\documentclass" in src and "ctexart" in src),
        ("公式源码未被降级（含 \\log_2）", "\\log_2" in src),
        ("公式源码未被降级（含 \\frac）", "\\frac" in src),
        ("希腊字母保留（\\Theta）", "\\Theta" in src),
        ("未把公式转成纯文本 (a)/(b)", "mathbf{a}" not in src),
        ("容量比对表已渲染", "仿真$\\leftrightarrow$理论逐点定量比对" in src),
        ("booktabs 状态列有对勾", "$\\checkmark$" in src),
        ("复核台账 longtable", "结论复核台账" in src and "longtable" in src),
        ("过程留痕 longtable", "过程留痕" in src),
        ("代码块进 lstlisting", "lstlisting" in src and "default_rng" in src and "phase_ctrl" in src),
        ("表格转 booktabs", "\\toprule" in src and "BRAM" in src),
        ("无条件编译错误余量：花括号平衡", src.count("{") == src.count("}")),
    ]
    bad = 0
    for name, ok in checks:
        print(("  [PASS] " if ok else "  [FAIL] ") + name)
        bad += 0 if ok else 1

    pdf = compile_tex(tex)
    print("PDF:", pdf or "(编译失败)")
    if pdf:
        print("PDF 体积:", os.path.getsize(pdf), "bytes")
    return bad or (0 if pdf else 1)


if __name__ == "__main__":
    sys.exit(main())
