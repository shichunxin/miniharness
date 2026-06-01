from dataclasses import dataclass
from typing import List

from miniharness.agents import Action, Observation


@dataclass
class MemoryItem:
    """记忆中的一项"""
    step:int
    thought:str
    action:Action
    observation:Observation

class MemoryManager:
    """记忆管理"""
    def __init__(self):
        self.items:List[MemoryItem] = []

    def add(self,item:MemoryItem):
        self.items.append(item)

    def get_context(self)->str:
        context = "历史记录:\n"
        for item in self.items[-5:]:
            context += f"step:{item.step}\n"
            context += f"思考:{item.thought}\n"
            context += f"动作:{item.action.name}\n"
            context += f"结果:{item.observation.message}"
        return context

