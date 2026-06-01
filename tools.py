import time
from typing import Dict, Any

from miniharness.agents import Observation


class ToolRegistry:
    """工具注册中心"""
    def __init__(self):
        self.tools = {}

    def register(self,name: str, func):
        self.tools[name] = func

    def execute(self,name:str,param:Dict[str,Any]) -> Observation:
        if name not in self.tools:
            return Observation(False, None, f"工具不存在: {name}")
        try:
            result = self.tools[name](**param)
            return Observation(True,result,f"执行成功{name}")
        except Exception as e:
            return Observation(False, None, f"执行失败: {name}")


# 内置工具
def search_tool(query: str) -> str:
    """搜索工具"""
    print(f"🔍 执行搜索: {query}")
    time.sleep(0.5)  # 模拟耗时
    return f"搜索结果: 找到了关于 '{query}' 的 3 篇文章"


def calculate_tool(expression: str) -> Any:
    """计算工具（安全版）"""
    print(f"🧮 执行计算: {expression}")
    time.sleep(0.3)

    # 安全计算
    allowed_chars = set("0123456789+-*/(). ")
    if not all(c in allowed_chars for c in expression):
        raise ValueError("表达式包含非法字符")

    try:
        result = eval(expression, {"__builtins__": {}})
        return result
    except Exception as e:
        raise ValueError(f"计算错误: {str(e)}")


def finish_tool(summary: str) -> str:
    """结束工具"""
    print(f"✅ 完成任务: {summary}")
    return summary