"""由人显式调用的科研技能契约。"""
import copy
from pathlib import Path

from core.workspace import WorkspaceError


SKILLS = (
    {"id": "literature_review", "name": "文献调研", "agent": "lit_review_agent",
     "description": "围绕指定主题检索与整理文献，不启动后续研究。",
     "instructions": "归纳研究现状、方法差异与不足；每项论断标明真实来源，区分检索证据与模型知识。",
     "expected_outputs": ["主题综述", "来源与引用", "资料不足与待核对项"]},
    {"id": "math_derivation", "name": "数学推导", "agent": "math_agent",
     "description": "完成指定通信数学问题的推导与局部核验。",
     "instructions": "写明假设、变量、单位和推导步骤；使用真实计算结果核对，不把推导当作仿真实验。",
     "expected_outputs": ["假设与符号", "推导和计算", "适用条件与局限"]},
    {"id": "protocol_analysis", "name": "通信协议分析", "agent": "comm_agent",
     "description": "分析指定协议、信令或通信方案。",
     "instructions": "标明协议版本、条款与信令条件；区分规范要求、设计建议和未核实内容。",
     "expected_outputs": ["协议分析", "规范依据", "约束与待确认项"]},
    {"id": "hardware_design", "name": "硬件设计", "agent": "hw_agent",
     "description": "设计 Verilog 硬件，通过本机 Vivado XSim 功能仿真、综合和单时钟布局布线；实现需指定器件与时钟。",
     "instructions": "写明接口、时序和设计，调用 vivado_version 检查环境；按需求编写独立自检测试台并调用 vivado_simulate，成功时输出独立一行 AI4COMM_TEST_PASS、失败输出 AI4COMM_TEST_FAIL，真实工具返回无判定标记不得说功能通过。可用 vivado_synth 以用户指定器件综合，或用 vivado_implement 布局布线并查看报告；未执行不得声称通过，实现完成不代表时序、板级约束或上板通过。",
     "expected_outputs": ["设计与代码", "实际执行记录（如有）", "未验证项"]},
    {"id": "simulation", "name": "数值仿真", "agent": "sim_agent",
     "description": "完成指定数值实验，代码执行前由人确认。",
     "instructions": "明确模型、参数、随机种子与对照基线；通过工具执行实验，区分真实结果、理论值和未执行方案。",
     "expected_outputs": ["实验配置与代码", "真实结果（如有）", "误差与局限"]},
    {"id": "verification", "name": "交叉校验", "agent": "verify_agent",
     "description": "校验人提供或选定的已有材料，不自动返工其他技能。",
     "requires_material": True,
     "instructions": "逐项核对提供的论断、推导和证据；标明通过、冲突、证据不足，给出理由；不自动启动返工。",
     "expected_outputs": ["逐项校验意见", "证据与冲突", "需人工决定的事项"]},
    {"id": "report_writing", "name": "报告统稿", "agent": "report_agent",
     "description": "将人选定的材料组织成报告正文，不重跑研究或自动发布文件。",
     "requires_material": True,
     "instructions": "仅基于提供的材料统稿；保留来源、分歧和未验证标记，不补造实验、引用或科学评级。",
     "expected_outputs": ["报告正文", "引用与来源", "局限和未完成事项"]},
)

# These are research assistants, not device or training integrations. Their
# descriptions expose that limitation directly in the skill picker.
_RESEARCH_SKILLS = (
    ("instrument_plan", "仪器连接与采集方案", "instrument_agent", "仪器", "支持 VISA 资源发现及身份查询；波形采集需适配具体型号。"),
    ("waveform_analysis", "波形与频谱分析", "data_agent", "仪器", "分析提供的波形或频谱材料；没有数据时仅给出方案。"),
    ("rainfall_qc", "雨量数据质检", "data_agent", "数据", "检查雨量记录；已计数翻斗事件可使用 rain_tips 按时间窗口汇总。"),
    ("isac_rainfall", "ISAC 降雨与信道分析", "data_agent", "数据", "检查 CSI 与雨量数据的质量和口径，分析已提供的单帧及配对雨强；不自动验证时空同步。"),
    ("data_qc", "科研数据质检", "data_agent", "数据", "检查提供的科研数据；CSV 文本可统计字段缺失和显式选择的数值列。"),
    ("data_analysis", "科研数据分析", "data_agent", "数据", "分析 CSV 数值、已配对雨强指标和单帧复数 CSI 统计；不能代替时间对齐或设备校准。"),
    ("time_alignment", "多源时间对齐", "data_agent", "数据", "对明确时区的时间序列按容差匹配并报告时差、未匹配和重复使用；需自行核实设备同步与空间代表性。"),
    ("dataset_preparation", "数据集准备", "data_agent", "数据", "设计数据清洗与按实验场次划分，防止训练测试泄漏。"),
    ("channel_estimation", "信道估计与验证", "sim_agent", "通信", "支持显式复数导频的 MIMO LS/LMMSE，以及单链路 OFDM 导频 LS 和区间插值；真实采集尚未接入。"),
    ("near_field_isac", "近场 ISAC 建模", "sim_agent", "通信", "分析近场球面波和宽带波束偏斜；复杂系统与真实测量须另行验证。"),
    ("otfs_fractional", "OTFS 分数多普勒", "sim_agent", "通信", "分析分数多普勒和频谱泄漏；完整 OTFS 信道估计器尚未接入。"),
    ("isac_modeling", "ISAC 方案建模", "comm_agent", "方案", "设计通信感知实验，区分假设、参考测量和待验证问题。"),
    ("experiment_sweep", "参数扫描方案", "sim_agent", "实验", "设计受预算约束的参数扫描；仅在工具真实执行时报告结果。"),
    ("experiment_compare", "实验结果对比", "verify_agent", "实验", "对比提供的实验配置和指标，说明统计和数据划分限制。"),
    ("model_training", "模型训练与方案", "model_agent", "模型", "支持使用提供的训练集和测试集计算线性回归基线；大模型微调尚未接入。"),
    ("model_evaluation", "模型评估", "model_agent", "模型", "分析提供的模型结果、基线及独立测试，未执行不声称评估通过。"),
    ("rtl_verification", "RTL 验证", "hw_agent", "硬件", "针对 RTL 编写独立自检测试台，可调用 Vivado XSim 功能仿真和 Vivado 综合。"),
    ("verilog_coding", "Verilog 可综合编码", "hw_agent", "硬件", "按接口与时序编写 Verilog；使用 Vivado XSim 自检时全部检查通过输出独立一行 AI4COMM_TEST_PASS，失败输出 AI4COMM_TEST_FAIL，必要时以指定器件进行 Vivado 综合。"),
    ("verilog_testbench", "Verilog 自检测试台", "hw_agent", "硬件", "编写独立自检 testbench，调用 Vivado XSim 时使用 AI4COMM_TEST_PASS/AI4COMM_TEST_FAIL 标记检查结果。"),
    ("lean_formalization", "Lean 基础形式化验证", "lean_agent", "数学", "以 Lean 受限基础命题和 tactic 实际检查证明；不支持任意代码、mathlib 或自动证明。"),
    ("report_layout", "科研报告排版", "report_agent", "报告", "基于提供的材料优化报告结构和排版；本地报告样式手册可供参考。"),
    ("citation_check", "引用核验", "lit_review_agent", "知识", "核对可获得的引用来源，无法确认的文献标记为未核验。"),
)
SKILLS += tuple({"id": sid, "name": name, "agent": agent, "category": category,
                 "description": desc, "instructions": desc + " 严格区分实际工具结果、用户材料与推测，不编造数据或执行记录。",
                 "expected_outputs": ["分析或执行结果", "证据与方法", "未完成事项和限制"]}
                for sid, name, agent, category, desc in _RESEARCH_SKILLS)

_ASSET_GUIDES = {"verilog_coding": "verilog-rtl-coding-guide", "verilog_testbench": "verilog-selfcheck-testbench", "report_layout": "research-report-aesthetic"}

_PLAYBOOKS = {
    "channel_estimation": "channel_estimation.md",
    "near_field_isac": "near_field_isac.md", "otfs_fractional": "otfs_fractional.md",
    "model_training": "model_training.md", "model_evaluation": "model_training.md",
    "data_qc": "data_processing.md", "data_analysis": "data_processing.md", "dataset_preparation": "data_processing.md",
    "time_alignment": "data_processing.md", "rainfall_qc": "data_processing.md",
    "isac_rainfall": "isac_rainfall.md",
    "waveform_analysis": "data_processing.md",
    "lean_formalization": "lean_agent.md",
}


def get_skill(skill_id):
    if not isinstance(skill_id, str):
        raise WorkspaceError("必须显式选择技能。")
    item = next((s for s in SKILLS if s["id"] == skill_id), None)
    if item is None:
        raise WorkspaceError("技能不存在。", 404)
    skill = copy.deepcopy(item)
    if skill_id in _ASSET_GUIDES:
        skill["instructions"] += " 当本地资产工具可用时，使用 local_skill_read 读取 " + _ASSET_GUIDES[skill_id] + "，区分建议与实际执行记录。"
    if skill_id in _PLAYBOOKS:
        path = Path(__file__).resolve().parents[1] / "knowledge" / "specialists" / _PLAYBOOKS[skill_id]
        skill["instructions"] += "\n【本地技能手册 " + path.name + "】\n" + path.read_text(encoding="utf-8")
    skill.update(version=("1.2.0" if skill_id in ("channel_estimation", "model_training")
                          else "1.1.0" if skill_id in _PLAYBOOKS else "1.0.0"), invocation="human", automatic_followup=False,
                 context_policy="session_history_and_explicit_sources", model_retries=0,
                 resume="completed_skill_or_restart",
                 output_schema={"answer": "text", "evidence": "run_evidence",
                                "evaluation": "not_evaluated"})
    skill["input_schema"] = {
        "type": "object", "additionalProperties": False, "required": ["objective"],
        "properties": {
            "objective": {"type": "string", "minLength": 1, "maxLength": 2000, "title": "任务目标"},
            "material": {"type": "string", "maxLength": 20000, "title": "本次提供的材料"},
            "source_run_ids": {"type": "array", "maxItems": 5, "uniqueItems": True,
                               "items": {"type": "string", "pattern": "^[0-9a-f]{32}$"},
                               "title": "同项目中由人选定的已完成任务结果"},
        },
    }
    if skill_id == "channel_estimation":
        from core.capability_catalog import CHANNEL_OPTIONS
        skill["research_options"] = copy.deepcopy(CHANNEL_OPTIONS)
        skill["input_schema"]["properties"]["research_options"] = {
            "type": "object", "additionalProperties": False,
            "properties": {key: {"type": "string", "enum": list(value["choices"])}
                           for key, value in CHANNEL_OPTIONS.items()},
        }
    if skill.get("requires_material"):
        skill["input_schema"]["anyOf"] = [
            {"required": ["material"], "properties": {"material": {"minLength": 1}}},
            {"required": ["source_run_ids"], "properties": {"source_run_ids": {"minItems": 1}}},
        ]
    return skill


def _text(data, key, maximum, default=None):
    value = data.get(key, default)
    if not isinstance(value, str) or (default is None and not value.strip()):
        raise WorkspaceError(f"{key} 必须是非空文本。")
    if len(value) > maximum:
        raise WorkspaceError(f"{key} 长度不能超过 {maximum} 字。")
    return value.strip()


def operation_for(mode, data):
    if mode == "assistant":
        operation = data.get("operation", "skill" if "skill_id" in data else "chat")
        if operation not in ("chat", "skill"):
            raise WorkspaceError("科研助手仅支持自由对话或由人显式选择 Skill，不支持自动研究流水线。")
        return operation
    expected = {"agent": "chat", "auto": "research"}[mode]
    if data.get("operation", expected) != expected:
        raise WorkspaceError({
            "agent": "专家问答模式仅支持对话。",
            "auto": "全自动模式仅支持研究任务。",
        }[mode])
    return expected


def normalize_run_input(data, session):
    if not isinstance(data, dict):
        raise WorkspaceError("任务输入必须为对象。")
    operation = operation_for(session["mode"], data)
    payload = {"operation": operation}
    if operation == "skill":
        if set(data) - {"operation", "skill_id", "inputs", "use_web", "max_model_calls", "use_project_memory", "use_project_knowledge"}:
            raise WorkspaceError("技能调用只接受技能标识、输入、联网开关和模型预算；不能指定其他执行器。")
        skill = get_skill(data.get("skill_id"))
        inputs = data.get("inputs")
        if not isinstance(inputs, dict) or set(inputs) - {"objective", "material", "source_run_ids", "research_options"}:
            raise WorkspaceError("技能输入必须为对象，且只包含目标、材料和来源任务。")
        options = inputs.get("research_options", {})
        if options:
            from core.capability_catalog import CHANNEL_OPTIONS
            if skill["id"] != "channel_estimation" or not isinstance(options, dict) or any(
                key not in CHANNEL_OPTIONS or not isinstance(value, str)
                or value not in CHANNEL_OPTIONS[key]["choices"] for key, value in options.items()
            ):
                raise WorkspaceError("研究选项不适用于此技能或包含无效值。")
        elif not isinstance(options, dict):
            raise WorkspaceError("研究选项必须为对象。")
        objective = _text(inputs, "objective", 2000)
        material = _text(inputs, "material", 20000, "")
        sources = inputs.get("source_run_ids", [])
        if (not isinstance(sources, list) or len(sources) > 5
                or any(not isinstance(s, str) or len(s) != 32
                       or any(c not in "0123456789abcdef" for c in s) for s in sources)):
            raise WorkspaceError("来源必须是最多五个有效任务标识。")
        if len(set(sources)) != len(sources):
            raise WorkspaceError("不能重复引用同一个任务。")
        if skill.get("requires_material") and not (material or sources or data.get('use_project_knowledge') is True):
            raise WorkspaceError("此技能需要提供材料或显式选择已有任务结果。")
        payload.update(question=objective, skill_id=skill["id"],
                       inputs={"objective": objective, "material": material, "source_run_ids": list(sources)})
        if options:
            payload["inputs"]["research_options"] = dict(options)
    else:
        if "skill_id" in data or "inputs" in data:
            raise WorkspaceError("技能输入只能用于显式 Skill 调用，不能混入普通对话或全自动研究。")
        payload["question"] = _text(data, "question", 2000)
        selected = data.get("agent")
        if selected is not None and (session["mode"] != "agent" or selected != session["agent"]):
            raise WorkspaceError("普通助手对话使用固定执行器；仅专家问答模式可通过更新会话切换专家。")
        if operation == "research":
            latex = data.get("latex", False)
            if type(latex) is not bool:
                raise WorkspaceError("latex 必须为布尔值。")
            payload["latex"] = latex
    use_web = data.get("use_web", True)
    if type(use_web) is not bool:
        raise WorkspaceError("use_web 必须为布尔值。")
    memory = data.get("use_project_memory", False)
    if type(memory) is not bool:
        raise WorkspaceError("use_project_memory 必须为布尔值。")
    knowledge = data.get("use_project_knowledge", False)
    if type(knowledge) is not bool:
        raise WorkspaceError("use_project_knowledge 必须为布尔值。")
    retriever = data.get('project_retriever', 'lexical')
    if retriever not in ('lexical', 'sag2_local') or (retriever != 'lexical' and (operation != 'research' or not knowledge)):
        raise WorkspaceError('SAG2 实验检索仅可用于启用项目资料的自动研究。')
    budget = data.get("max_model_calls", 80)
    if type(budget) is not int or not 1 <= budget <= 500:
        raise WorkspaceError("模型调用预算必须为 1 到 500 的整数。")
    payload.update(use_web=use_web, max_model_calls=budget)
    if memory:
        payload['use_project_memory'] = True
    if knowledge:
        payload['use_project_knowledge'] = True
    if retriever != 'lexical':
        payload['project_retriever'] = retriever
    return payload
