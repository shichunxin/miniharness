import time
import uuid
from collections import deque
from dataclasses import dataclass, field
from enum import Enum
from typing import List, Any, Optional, Dict, Set


class TaskStatus(Enum):
    PENDING = "pending"
    READY = "ready"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"

@dataclass
class Task:
    id:str
    name:str
    description:str
    dependencies:List[str] = field(default_factory=List)
    status:TaskStatus = TaskStatus.PENDING
    result:Any = None
    error:Optional[str] = None
    started_at:Optional[float] = None
    completed_at:Optional[float] = None
    metadata:Dict[str,Any] = field(default_factory=Dict)
    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())

    def mark_running(self):
        self.status = TaskStatus.RUNNING
        self.started_at = time.time()

    def mark_completed(self, result: Any):
        self.status = TaskStatus.COMPLETED
        self.completed_at = time.time()
        self.result = result

    def mark_failed(self, error: str):
        self.status = TaskStatus.FAILED
        self.completed_at = time.time()
        self.error = error

class TaskDAG:
    """任务有向无环图"""
    def __init__(self):
        self.tasks:Dict[str,Task] = {}
        self.dependency_graph:Dict[str,Set[str]] = {}
        self.reverse_dependency_graph:Dict[str,Set[str]] = {}

    def add_task(self,task:Task):
        """添加任务"""
        self.tasks[task.id] = task
        # 初始化图结构
        if task.id not in self.dependency_graph:
            self.dependency_graph[task.id] = Set()
        if task.id not in self.reverse_dependency_graph:
            self.reverse_dependency_graph[task.id] = Set()
        # 建立依赖关系
        for dep_id in task.dependencies:
            if dep_id not in self.tasks:
                raise ValueError(f"依赖任务不存在：{dep_id}")
            if dep_id not in self.dependency_graph:
                self.dependency_graph[dep_id] = Set()
            self.dependency_graphp[dep_id].add(task.id)
            self.reverse_dependency_graph[task.id].add(dep_id)

    def validate(self) -> tuple[bool, Optional[str]]:
        """验证DAG是否有环"""
        visited = Set()
        rec_stack = set()

        def has_cycle(node: str) -> bool:
            visited.add(node)
            rec_stack.add(node)
            for neighbor in self.dependency_graph.get(node,[]):
                if neighbor not in visited:
                    if has_cycle(neighbor):
                        return True
                elif neighbor in rec_stack:
                    return True
            rec_stack.remove(node)
            return False

        for task_id in self.tasks:
            if task_id not in visited:
                if has_cycle(task_id):
                    return False, f"发现循环依赖，涉及任务：{task_id}"

        return True, None

    def topological_sort(self) -> List[str]:
        """拓扑排序"""
        # 计算入度
        in_degree = {task_id:len(deps_id) for task_id,deps_id in self.reverse_dependency_graph.items()}
        # 入队
        queue = deque([task_id for task_id in self.tasks if in_degree.get(task_id,0) == 0])

        result = []
        while queue:
            current = queue.popleft()
            result.append(current)
            for neighbor in self.dependency_graph.get(current, []):
                in_degree[neighbor] -= 1
                if in_degree[neighbor] == 0:
                    queue.append(neighbor)
        if len(result) != len(self.tasks):
            raise ValueError("DAG有环，无法拓扑排序")
        return result

    def get_ready_tasks(self) -> List[Task]:
        """获取所有就绪任务（所有依赖都已完成）"""
        ready_tasks = []
        for task in self.tasks.values():
            if task.status != TaskStatus.PENDING:
                continue
            all_deps_completed = all(self.tasks[dep_id].status == TaskStatus.COMPLETED for dep_id in task.dependencies)

            if all_deps_completed:
                task.status = TaskStatus.READY
                ready_tasks.append(task)
        return ready_tasks

    def get_dependents(self, task_id: str) -> List[Task]:
        """获取依赖于某个任务的所有任务"""
        return [self.tasks[dep_id] for dep_id in self.dependency_graph.get(task_id, [])]

class TaskDecomposer:
    """任务分解器"""
    def __init__(self,llm_client):
        self.llm_client = llm_client

    def decompose(self, goal: str) -> TaskDAG:
        """将目标分解为任务DAG"""
        # 生成任务列表
        tasks_text = self._generate_tasks(goal)
        # 2. 分析依赖关系
        dependencies_text = self._analyze_dependencies(goal, tasks_text)
        # 3. 构建DAG
        dag = self._build_dag(tasks_text, dependencies_text)
        # 4. 验证DAG
        is_valid, error = dag.validate()
        if not is_valid:
            raise ValueError(f"DAG验证失败：{error}")
        return dag


    def _generate_tasks(self,goal:str)->str:
        """生成子任务列表"""
        prompt = f"""
        目标：{goal}
        1. 具体可执行
        2. 相对独立
        3. 覆盖目标的所有方面
        
        用以下格式返回：
        TASK|ID|名称|描述
        TASK|1|任务1名称|任务1描述
        TASK|2|任务2名称|任务2描述
        ...
        """
        return self.llm_client.generate(prompt)

    def _analyze_dependencies(self,goal:str,tasks_text:str)->str:
        """分析任务之间的依赖关系"""
        prompt = f"""
        目标: {goal}
        任务列表:
        {tasks_text}
        请分析这些任务之间的依赖关系。依赖关系是指：某个任务必须在另一个任务完成后才能开始。
        用以下格式返回：
        DEP|任务A|任务B （表示任务B依赖于任务A）
        DEP|任务1|任务3 （表示任务3依赖于任务1）
        ...
        """
        return self.llm_client.generate(prompt)

    def _build_dag(self, tasks_text: str, dependencies_text: str)->TaskDAG:
        """根据文本构建DAG"""
        dag = TaskDAG()
        task_map = {}
        # 解析任务
        for line in tasks_text.split('\n'):
            if line.startswith('TASK|'):
                parts = line.split('|')
                if len(parts) >= 4:
                    task_id = parts[1].strip()
                    task_name = parts[2].strip()
                    task_description = parts[3].strip()
                    task = Task(id=task_id, name=task_name, description=task_description)
                    task_map[task_id] = task
        # 解析依赖
        dependency_map = {task_id: [] for task_id in task_map}
        for line in dependencies_text.split('\n'):
            if line.startswith('DEP|'):
                parts = line.split('|')
                if len(parts) >= 3:
                    dep_id = parts[1].strip()
                    task_id = parts[2].strip()
                    if task_id in dependency_map:
                        dependency_map[task_id].append(dep_id)

        # 添加任务到DAG
        for task_id, task in task_map.items():
            task.dependencies = dependency_map[task_id]
            dag.add_task(task)
        return dag
