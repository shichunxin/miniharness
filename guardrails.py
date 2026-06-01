import time

from miniharness.agents import Action


class Guardrail:
    def befor_action(self,action:Action)->tuple[bool, str]:
        return True,""

    def after_action(self,observation)->tuple[bool, str]:
        return True,""


class RateLimitGuardrail(Guardrail):

    def __init__(self,max_calls_per_minute:int):
        self.max_calls = max_calls_per_minute
        self.calls = []

    def befor_action(self,action:Action) ->tuple[bool, str]:
        now = time.time()
        self.calls = [t for t in self.calls if now - t > 60]
        if len(self.calls) >= self.max_calls:
            return False,"超过速率限制"
        self.calls.append(now)
        return True,""

class SafeMathGuardrail(Guardrail):
    def before_action(self, action: Action) -> tuple[bool, str]:
        if action.name in ["add", "subtract"]:
            a = action.params.get("a", 0)
            b = action.params.get("b", 0)
            if abs(a) > 1000000 or abs(b) > 1000000:
                return False, "数字太大，存在风险"
        return True, ""


class SafeCalculateGuardrail(Guardrail):
    """安全计算防护栏"""
    def before_action(self, action: Action) -> tuple[bool, str]:
        if action.name == "calculate":
            expr = action.params.get("expression", "")
            if any(keyword in expr for keyword in ["import", "eval", "exec", "__"]):
                return False, "检测到危险表达式"
        return True, ""


class MaxStepsGuardrail(Guardrail):
    """最大步数防护栏"""
    def __init__(self, max_steps: int = 10):
        self.max_steps = max_steps
        self.current_step = 0

    def before_action(self, action: Action) -> tuple[bool, str]:
        self.current_step += 1
        if self.current_step > self.max_steps:
            return False, f"超过最大步数限制: {self.max_steps}"
        return True, ""