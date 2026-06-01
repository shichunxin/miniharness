


def build_thought_prompt(goal: str, context: str):
    """构建思考用的 Prompt"""
    return f"""你是一个 AI Agent。目标是: {goal}

    {context}

    下一步应该做什么？返回 JSON 格式，包含:
    - thought: 你的思考过程
    - action: 要执行的动作，包含 name 和 params

    可用的工具:
    - search: 搜索信息
    - calculate: 数学计算
    - finish: 完成任务
    """
