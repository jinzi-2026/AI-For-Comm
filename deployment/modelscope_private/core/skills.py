"""由人显式调用的科研技能契约。"""
import copy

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
     "description": "设计指定硬件模块，按需申请编译、仿真或综合。",
     "instructions": "写明接口、时序、资源约束与设计；需要执行代码时申请工具，未运行不得声称编译或综合通过。",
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


def get_skill(skill_id):
    if not isinstance(skill_id, str):
        raise WorkspaceError("必须显式选择技能。")
    item = next((s for s in SKILLS if s["id"] == skill_id), None)
    if item is None:
        raise WorkspaceError("技能不存在。", 404)
    skill = copy.deepcopy(item)
    skill.update(version="1.0.0", invocation="human", automatic_followup=False,
                 context_policy="explicit_sources", model_retries=0,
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
        if set(data) - {"operation", "skill_id", "inputs", "use_web", "max_model_calls"}:
            raise WorkspaceError("技能调用只接受技能标识、输入、联网开关和模型预算；不能指定其他执行器。")
        skill = get_skill(data.get("skill_id"))
        inputs = data.get("inputs")
        if not isinstance(inputs, dict) or set(inputs) - {"objective", "material", "source_run_ids"}:
            raise WorkspaceError("技能输入必须为对象，且只包含目标、材料和来源任务。")
        objective = _text(inputs, "objective", 2000)
        material = _text(inputs, "material", 20000, "")
        sources = inputs.get("source_run_ids", [])
        if (not isinstance(sources, list) or len(sources) > 5
                or any(not isinstance(s, str) or len(s) != 32
                       or any(c not in "0123456789abcdef" for c in s) for s in sources)):
            raise WorkspaceError("来源必须是最多五个有效任务标识。")
        if len(set(sources)) != len(sources):
            raise WorkspaceError("不能重复引用同一个任务。")
        if skill.get("requires_material") and not (material or sources):
            raise WorkspaceError("此技能需要提供材料或显式选择已有任务结果。")
        payload.update(question=objective, skill_id=skill["id"],
                       inputs={"objective": objective, "material": material, "source_run_ids": list(sources)})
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
    budget = data.get("max_model_calls", 80)
    if type(budget) is not int or not 1 <= budget <= 500:
        raise WorkspaceError("模型调用预算必须为 1 到 500 的整数。")
    payload.update(use_web=use_web, max_model_calls=budget)
    return payload
