# MiniHarness说明

## 1. 概述

MiniHarness 是一个轻量级的 AI Agent 框架，实现了 Agent 的思考-行动循环（Think-Act Loop）、安全防护、记忆管理、工具调用等核心功能。

## 2. 核心模块关系图

```mermaid
graph TD
    subgraph Core["核心系统"]
        Harness["harness.py<br/>(核心调度器)"]
        Agents["agents.py<br/>(数据结构+LLM)"]
        Memory["memory.py<br/>(记忆管理)"]
        Tools["tools.py<br/>(工具注册)"]
        Guardrails["guardrails.py<br/>(安全防护)"]
        Prompts["prompts.py<br/>(提示词)"]
    end
    
    subgraph Extensions["可选扩展"]
        DAG["dag.py<br/>(任务DAG管理)"]
        Sessions["sessions.py<br/>(会话管理)"]
    end
    
    Harness --> Agents
    Harness --> Memory
    Harness --> Tools
    Harness --> Guardrails
    Harness --> Prompts
```

## 3. 各模块详细分析

### 3.1 harness.py - 核心调度器

**职责**：作为整个框架的入口和协调中心， orchestrates（编排）所有其他模块

**核心流程**：

```mermaid
flowchart TD
    Start([开始]) --> Init[初始化 step_count=0]
    Init --> CheckStep{step_count < max_steps?}
    CheckStep -->|是| Think[1. 思考: LLM+Prompts+Memory]
    CheckStep -->|否| Timeout[超时: 达到最大步数]
    
    Think --> BeforeCheck[2. 防护栏检查]
    BeforeCheck --> CheckPass1{检查通过?}
    CheckPass1 -->|否| Fail1[返回错误]
    
    CheckPass1 -->|是| Execute[3. 执行动作: Tools]
    Execute --> AfterCheck[4. 动作后检查]
    AfterCheck --> CheckPass2{检查通过?}
    CheckPass2 -->|否| Fail2[返回错误]
    
    CheckPass2 -->|是| SaveMemory[5. 保存记忆: Memory]
    SaveMemory --> IsFinish{Action 是 finish?}
    IsFinish -->|是| Success[🎉 任务完成]
    IsFinish -->|否| Increment[step_count += 1]
    Increment --> CheckStep
    
    Timeout -.-> Result
    Fail1 -.-> Result
    Fail2 -.-> Result
    Success -.-> Result
    
    Result([返回结果])
```

**依赖关系**：
- 导入并使用：`agents.py`, `guardrails.py`, `memory.py`, `prompts.py`, `tools.py`
- 核心类：`MinimalHarness`

### 3.2 agents.py - Agent 数据结构与模拟

**职责**：定义核心数据模型和模拟 LLM

**核心组件**：
- `Action` 数据类：定义 Agent 要执行的动作
- `Observation` 数据类：定义动作执行后的结果
- `MockLLM` 类：模拟 LLM，根据 prompt 生成响应

**被依赖情况**：
- `harness.py` 使用 `MockLLM`、`Action`、`Observation`
- `memory.py` 使用 `Action`、`Observation`
- `guardrails.py` 使用 `Action`
- `tools.py` 使用 `Observation`

### 3.3 guardrails.py - 安全防护栏

**职责**：在动作执行前后进行安全检查

**核心组件**：
- `Guardrail` 基类：定义防护栏接口（`before_action`、`after_action`）
- `SafeCalculateGuardrail`：防止危险表达式计算
- `MaxStepsGuardrail`：限制最大执行步数
- `RateLimitGuardrail`：速率限制

**工作原理**：在 `harness.py` 中，动作执行前后都会遍历所有防护栏进行检查

### 3.4 memory.py - 记忆管理

**职责**：记录和管理 Agent 的历史执行记录

**核心组件**：
- `MemoryItem` 数据类：存储单步执行记录（step, thought, action, observation）
- `MemoryManager` 类：管理记忆列表，提供上下文检索

**功能**：
- 保存每一步的执行记录
- 生成历史上下文（最近5条记录）

### 3.5 prompts.py - 提示词构建

**职责**：构建 LLM 所需的提示词

**核心函数**：
- `build_thought_prompt(goal, context)`：构建思考用的提示词，整合目标和历史上下文

### 3.6 tools.py - 工具注册与执行

**职责**：管理可调用的工具集

**核心组件**：
- `ToolRegistry` 类：工具注册中心，支持工具注册和执行
- 内置工具：`search_tool`、`calculate_tool`、`finish_tool`

**工作原理**：
1. 工具通过 `register` 方法注册
2. 通过 `execute` 方法调用工具，返回 `Observation`

### 3.7 dag.py - 任务DAG管理（可选扩展）

**职责**：管理任务的有向无环图，支持任务分解和依赖管理

**核心组件**：
- `Task` 数据类：任务定义
- `TaskDAG` 类：任务图管理（拓扑排序、环检测、就绪任务获取）
- `TaskDecomposer` 类：将目标分解为任务DAG

### 3.8 sessions.py - 会话管理（可选扩展）

**职责**：管理多轮对话会话，支持持久化和分布式存储

**核心组件**：
- `Message`、`ConversationTurn`、`Session` 数据类
- `SessionSerializer`：会话序列化
- `SessionLocalStorage`、`DistributedSessionStore`：存储实现
- `SessionRepository`、`SessionService`：高层服务
- 支持 Redis 分布式存储、会话锁定、负载均衡等高级特性

## 4. 数据流向

```mermaid
sequenceDiagram
    participant User as 用户
    participant H as harness.run()
    participant M as Memory
    participant P as Prompts
    participant L as LLM
    participant G as Guardrails
    participant T as Tools
    
    User->>H: 输入 Goal
    loop 循环直到完成或超时
        H->>M: 获取历史上下文
        H->>P: 构建提示词
        H->>L: 生成 Action
        H->>G: 动作前检查
        alt 检查通过
            H->>T: 执行 Action
            H->>G: 动作后检查
            alt 检查通过
                H->>M: 保存记录
                alt Action 是 finish
                    H->>User: 返回结果
                end
            else 检查失败
                H->>User: 返回错误
            end
        else 检查失败
            H->>User: 返回错误
        end
    end
```

## 5. 关键交互示例

以 `harness.py` 的 `run` 方法为例：

```python
# 1. 思考 - 整合 memory、prompts、agents
context = self.memory.get_context()
prompt = build_thought_prompt(goal, context)
llm_response = self.llm.generate(prompt)

# 2. 防护栏检查
for gu in self.guardrails:
    passed, message = gu.before_action(action)
    if not passed: return

# 3. 执行动作
observation = self.tools.execute(action.name, action.params)

# 4. 保存记忆
item = MemoryItem(step_count, thought, action, observation)
self.memory.add(item)
```

## 6. 架构特点

1. **模块化设计**：各功能模块独立，职责清晰
2. **可扩展性**：
   - 可以轻松添加新的 Guardrail
   - 可以注册新的 Tool
   - 可以替换 LLM 实现
3. **安全性**：通过 Guardrails 机制在执行前后进行安全检查
4. **记忆能力**：支持历史上下文管理
5. **可选扩展**：提供了 DAG 任务管理和 Sessions 会话管理的扩展能力

## 7. 文件依赖汇总

### 7.1 依赖关系图

```mermaid
graph LR
    Harness["harness.py"] --> Agents["agents.py"]
    Harness --> Guardrails["guardrails.py"]
    Harness --> Memory["memory.py"]
    Harness --> Prompts["prompts.py"]
    Harness --> Tools["tools.py"]
    
    Guardrails --> Agents
    Memory --> Agents
    Tools --> Agents
    
    DAG["dag.py<br/>(可选)"]
    Sessions["sessions.py<br/>(可选)"]
    
    style Harness fill:#e1f5ff
    style Agents fill:#fff4e1
    style Guardrails fill:#ffe1e1
    style Memory fill:#e1ffe1
    style Prompts fill:#ffe1ff
    style Tools fill:#e1ffe1
```

### 7.2 依赖关系表

| 文件 | 导入的模块 | 被哪些文件导入 |
|------|-----------|---------------|
| harness.py | agents, guardrails, memory, prompts, tools | (主入口) |
| agents.py | - | harness, guardrails, memory, tools |
| guardrails.py | agents | harness |
| memory.py | agents | harness |
| prompts.py | - | harness |
| tools.py | agents | harness |
| dag.py | - | (可选扩展) |
| sessions.py | - | (可选扩展) |

## 8 未完成功能
### 8.1 记忆持久化与会话压缩
### 8.2 工具调用重试、降级策略
### 8.3 LLM网关实现
### 8.4 链路追踪、日志、指标等可观测性实现
### 8.5 推理引擎抽象与实现
### 8.6 分层记忆实现与记忆写入策略实现
### 8.6 多Agent协作
### 8.6 防护栏更多功能实现，安全，权限，成本控制等
