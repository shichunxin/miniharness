import json
from dataclasses import dataclass
from typing import Any, Dict


@dataclass
class Action:
    """Agent 要执行的动作"""
    name:str
    params:Dict[str,Any]

@dataclass
class Observation:
    """动作执行后的观察"""
    success:bool
    data:Any
    message:str

class MockLLM:
    """模拟 LLM，用于演示"""
    def generate(self, prompt: str) -> str:
        """根据 prompt 生成响应"""
        print(f"\n🤖 LLM 收到 Prompt:\n{prompt}\n")

        # 简单的规则模拟 Agent 思考
        if "search" in prompt.lower():
            return json.dumps({
                "thought": "我需要搜索相关信息",
                "action": {"name": "search", "params": {"query": "Harness架构"}}
            })
        elif "calculate" in prompt.lower() or "math" in prompt.lower():
            return json.dumps({
                "thought": "我需要进行数学计算",
                "action": {"name": "calculate", "params": {"expression": "256 * 1024"}}
            })
        elif "finished" in prompt.lower() or "complete" in prompt.lower():
            return json.dumps({
                "thought": "任务已完成，准备总结",
                "action": {"name": "finish", "params": {"summary": "任务成功完成"}}
            })
        else:
            return json.dumps({
                "thought": "让我分析一下这个任务",
                "action": {"name": "think", "params": {"message": "分析中..."}}
            })

class MathAgent:

    def think(self,goal:str)->Action:
        if "加" in goal or "+" in goal:
            numbers = [int(s) for s in goal.replace("+", " ").split() if s.isdigit()]
            return Action("add", {"a": numbers[0], "b": numbers[1]})
        elif "减" in goal or "-" in goal:
            numbers = [int(s) for s in goal.replace("-", " ").split() if s.isdigit()]
            return Action("subtract", {"a": numbers[0], "b": numbers[1]})
        return Action("unknown", {})

    def act(self,action: Action)->Observation:
        try:
            if action.name == "add":
                result = action.params["a"] + action.params["b"]
            elif action.name == "subtract":
                result = action.params["a"] - action.params["b"]
                return Observation(True, result, "计算成功")
            return Observation(False, None, "未知操作")
        except Exception as e:
            return Observation(False, None, f"执行失败：{e}")

    def is_goal_achieved(self, observation: Observation) -> bool:
        return observation.success
