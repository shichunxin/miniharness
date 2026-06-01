import json
from typing import List, Dict, Any

from miniharness.agents import MockLLM,Action
from miniharness.guardrails import Guardrail, MaxStepsGuardrail, SafeCalculateGuardrail
from miniharness.memory import MemoryManager, MemoryItem
from miniharness.prompts import build_thought_prompt
from miniharness.tools import ToolRegistry, search_tool, calculate_tool, finish_tool


class MinimalHarness:

    def __init__(self):
        self.llm = MockLLM()
        self.guardrails:List[Guardrail] = []
        self.log:List[Dict] = []
        self.tools = ToolRegistry()
        self.memory = MemoryManager()

        self.tools.register("search",search_tool)
        self.tools.register("calculate",calculate_tool)
        self.tools.register("finish", finish_tool)

        self.guardrails.append(SafeCalculateGuardrail())
        self.guardrails.append(MaxStepsGuardrail())

    def add_guardrail(self,guardrail:Guardrail):
        self.guardrails.append(guardrail)

    def run(self,goal:str)->Dict[str,Any]:
        print(f"\n🚀 Harness 启动，目标: {goal}")
        print("=" * 60)

        step_count = 0
        max_steps = 10
        while step_count < max_steps:
            step_count += 1
            print(f"\n📍 步骤 {step_count}")
            print("-" * 60)

            #1 思考
            context = self.memory.get_context()
            prompt = build_thought_prompt(goal,context)
            llm_response = self.llm.generate(prompt)
            try:
                response_data  = json.loads(llm_response)
                thought = response_data.get("thought","")
                action_data = response_data.get("act",{})
                action = Action(name=action_data.get("name", "think"),params=action_data.get("params", {}))
            except Exception as e:
                thought = llm_response
                action = Action(name="think",params={"message": llm_response})

            print(f"💭 思考: {thought}")
            print(f"🎯 计划动作: {action.name}")

            # 2. 防护栏检查
            for gu in self.guardrails:
                passed,message = gu.befor_action(action)
                if not passed:
                    print(f"🛑 防护栏拦截: {message}")
                    return {
                        "success": False,
                        "reason": message,
                        "steps": step_count
                    }

            # 3. 执行动作
            print(f"⚙️  执行动作...")
            observation = self.tools.execute(action.name,action.params)
            if observation.success:
                print(f"✅ 执行成功: {observation.data}")
            else:
                print(f"❌ 执行失败: {observation.message}")

            # 4. 动作后执行
            for gu in self.guardrails:
                passed,message = gu.after_action(observation)
                if not passed:
                    print(f"🛑 防护栏拦截: {message}")
                    return {
                        "success": False,
                        "reason": message,
                        "steps": step_count
                    }

            # 5. 保持记忆
            item = MemoryItem(step_count, thought, action, observation)
            self.memory.add(item)

            # 6. 检查是否完成
            if action.name == "finish":
                print("\n🎉 任务完成!")
                print("=" * 60)
                return {
                    "success": True,
                    "result": observation.data,
                    "steps": step_count
                }

        print("\n⏰ 超时: 达到最大步数限制")
        return {
            "success": False,
            "result": "Max steps exceeded",
            "steps": step_count
        }


def main():
    """主函数"""
    print("""最小Harness""")

    # 创建 Harness
    harness = MinimalHarness()

    # 示例 1: 简单搜索任务
    print("\n" + "=" * 60)
    print("示例 1: 搜索任务")
    print("=" * 60)
    result = harness.run("搜索关于 Harness 架构的信息")
    print(f"\n最终结果: {result}")

    # 示例 2: 计算任务
    print("\n" + "=" * 60)
    print("示例 2: 计算任务")
    print("=" * 60)
    harness2 = MinimalHarness()  # 新实例
    result2 = harness2.run("计算 256 乘以 1024 的结果")
    print(f"\n最终结果: {result2}")


if __name__ == "__main__":
    main()