"""
Dynamic Agent tree executor

Achieve complete dynamics Agent Tree execution logic:
- son Agent actual execution
- Parallel Agent execute
- Summary of results
- Estimate input
"""

import asyncio
import logging
import time
from typing import Dict, Any, List, Optional, Callable, Awaitable
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime, timezone

from .state import AgentState, AgentStatus
from .registry import agent_registry
from .message import message_bus, MessageType

logger = logging.getLogger(__name__)


class ExecutionMode(str, Enum):
    """execution mode"""
    SEQUENTIAL = "sequential"  # sequential execution
    PARALLEL = "parallel"      # Parallel execution
    ADAPTIVE = "adaptive"      # Adaptive (depending on task type)


@dataclass
class ExecutionTask:
    """perform tasks"""
    agent_id: str
    agent_type: str
    task: str
    context: Dict[str, Any] = field(default_factory=dict)
    priority: int = 0  # Priority, the larger the number, the higher the priority.
    dependencies: List[str] = field(default_factory=list)  # Other tasks that depend on ID
    
    # Execution status
    status: str = "pending"  # pending, running, completed, failed
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None


@dataclass
class ExecutionResult:
    """Execution result"""
    success: bool
    total_agents: int = 0
    completed_agents: int = 0
    failed_agents: int = 0
    
    # Summary of findings
    all_findings: List[Dict[str, Any]] = field(default_factory=list)
    
    # each Agent the result
    agent_results: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    
    # Execution statistics
    total_duration_ms: int = 0
    total_tokens: int = 0
    total_tool_calls: int = 0
    
    # error message
    errors: List[str] = field(default_factory=list)


class DynamicAgentExecutor:
    """
    Dynamic Agent tree executor
    
    Responsible for:
    1. management Agent creation and execution of
    2. Handle parallel execution and dependencies
    3. Summary execution results
    4. Handling errors and timeouts
    """
    
    def __init__(
        self,
        llm_service,
        tools: Dict[str, Any],
        event_emitter=None,
        max_parallel: int = 5,
        default_timeout: int = 600,
    ):
        """
        Initialize the executor
        
        Args:
            llm_service: LLM service
            tools: Available tools
            event_emitter: event emitter
            max_parallel: maximum parallelism Agent number
            default_timeout: Default timeout (seconds)
        """
        self.llm_service = llm_service
        self.tools = tools
        self.event_emitter = event_emitter
        self.max_parallel = max_parallel
        self.default_timeout = default_timeout
        
        # Execution status
        self._tasks: Dict[str, ExecutionTask] = {}
        self._running_tasks: Dict[str, asyncio.Task] = {}
        self._semaphore = asyncio.Semaphore(max_parallel)
        
        # Cancel sign
        self._cancelled = False
    
    def cancel(self):
        """Cancel all executions"""
        self._cancelled = True
        
        # Cancel all running tasks
        for task_id, task in self._running_tasks.items():
            if not task.done():
                task.cancel()
                logger.info(f"Cancelled task: {task_id}")
    
    @property
    def is_cancelled(self) -> bool:
        return self._cancelled
    
    async def execute_agent(
        self,
        agent_class,
        agent_config: Dict[str, Any],
        input_data: Dict[str, Any],
        parent_id: Optional[str] = None,
        knowledge_modules: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """
        Execute a single Agent
        
        Args:
            agent_class: Agent class
            agent_config: Agent Configuration
            input_data: Enter data
            parent_id: father Agent ID
            knowledge_modules: Knowledge module list
            
        Returns:
            Agent Execution result
        """
        if self._cancelled:
            return {"success": False, "error": "Execution cancelled"}
        
        async with self._semaphore:
            try:
                # create Agent Example
                agent = agent_class(
                    llm_service=self.llm_service,
                    tools=self.tools,
                    event_emitter=self.event_emitter,
                    parent_id=parent_id,
                    knowledge_modules=knowledge_modules,
                    **agent_config,
                )
                
                # execute Agent
                start_time = time.time()
                result = await asyncio.wait_for(
                    agent.run(input_data),
                    timeout=self.default_timeout,
                )
                duration_ms = int((time.time() - start_time) * 1000)
                
                return {
                    "success": result.success,
                    "data": result.data,
                    "error": result.error,
                    "agent_id": agent.agent_id,
                    "iterations": result.iterations,
                    "tokens_used": result.tokens_used,
                    "tool_calls": result.tool_calls,
                    "duration_ms": duration_ms,
                    "handoff": result.handoff.to_dict() if result.handoff else None,
                }
                
            except asyncio.TimeoutError:
                logger.error(f"Agent execution timed out")
                return {"success": False, "error": "Execution timed out"}
            except asyncio.CancelledError:
                logger.info(f"Agent execution cancelled")
                return {"success": False, "error": "Execution cancelled"}
            except Exception as e:
                logger.error(f"Agent execution failed: {e}", exc_info=True)
                return {"success": False, "error": str(e)}
    
    async def execute_parallel(
        self,
        tasks: List[ExecutionTask],
        agent_factory: Callable[[ExecutionTask], Awaitable[Dict[str, Any]]],
    ) -> ExecutionResult:
        """
        Execute multiple in parallel Agent Task
        
        Args:
            tasks: task list
            agent_factory: Agent Factory function, receives tasks and returns execution results
            
        Returns:
            Aggregated execution results
        """
        if not tasks:
            return ExecutionResult(success=True)
        
        start_time = time.time()
        
        # Sort by priority
        sorted_tasks = sorted(tasks, key=lambda t: t.priority, reverse=True)
        
        # Separate dependent and non-dependent tasks
        independent_tasks = [t for t in sorted_tasks if not t.dependencies]
        dependent_tasks = [t for t in sorted_tasks if t.dependencies]
        
        # Store tasks
        for task in sorted_tasks:
            self._tasks[task.agent_id] = task
        
        result = ExecutionResult(
            success=True,
            total_agents=len(tasks),
        )
        
        # Execute tasks without dependencies first
        if independent_tasks:
            await self._execute_task_batch(independent_tasks, agent_factory, result)
        
        # Then execute dependent tasks
        for task in dependent_tasks:
            if self._cancelled:
                break
            
            # Wait for dependencies to complete
            await self._wait_for_dependencies(task)
            
            # perform tasks
            await self._execute_single_task(task, agent_factory, result)
        
        # Calculate total duration
        result.total_duration_ms = int((time.time() - start_time) * 1000)
        
        # Determine overall success status
        result.success = result.failed_agents == 0
        
        return result
    
    async def _execute_task_batch(
        self,
        tasks: List[ExecutionTask],
        agent_factory: Callable[[ExecutionTask], Awaitable[Dict[str, Any]]],
        result: ExecutionResult,
    ):
        """Execute a batch of tasks"""
        async_tasks = []
        
        for task in tasks:
            if self._cancelled:
                break
            
            async_task = asyncio.create_task(
                self._execute_single_task(task, agent_factory, result)
            )
            self._running_tasks[task.agent_id] = async_task
            async_tasks.append(async_task)
        
        # Note: some
        if async_tasks:
            await asyncio.gather(*async_tasks, return_exceptions=True)
    
    async def _execute_single_task(
        self,
        task: ExecutionTask,
        agent_factory: Callable[[ExecutionTask], Awaitable[Dict[str, Any]]],
        result: ExecutionResult,
    ):
        """Perform a single task"""
        task.status = "running"
        task.started_at = datetime.now(timezone.utc)
        
        try:
            # Call factory function to execute Agent
            agent_result = await agent_factory(task)
            
            task.finished_at = datetime.now(timezone.utc)
            task.result = agent_result
            
            if agent_result.get("success"):
                task.status = "completed"
                result.completed_agents += 1
                
                # collect discoveries
                findings = agent_result.get("data", {}).get("findings", [])
                result.all_findings.extend(findings)
                
                # statistics
                result.total_tokens += agent_result.get("tokens_used", 0)
                result.total_tool_calls += agent_result.get("tool_calls", 0)
            else:
                task.status = "failed"
                task.error = agent_result.get("error")
                result.failed_agents += 1
                result.errors.append(f"{task.agent_id}: {task.error}")
            
            # Save results
            result.agent_results[task.agent_id] = agent_result
            
        except Exception as e:
            task.status = "failed"
            task.error = str(e)
            task.finished_at = datetime.now(timezone.utc)
            result.failed_agents += 1
            result.errors.append(f"{task.agent_id}: {str(e)}")
            logger.error(f"Task {task.agent_id} failed: {e}", exc_info=True)
        
        finally:
            # Clean up running tasks
            self._running_tasks.pop(task.agent_id, None)
    
    async def _wait_for_dependencies(self, task: ExecutionTask):
        """Wait for task dependencies to complete"""
        for dep_id in task.dependencies:
            dep_task = self._tasks.get(dep_id)
            if not dep_task:
                continue
            
            # Wait for dependent tasks to complete
            while dep_task.status in ["pending", "running"]:
                if self._cancelled:
                    return
                await asyncio.sleep(0.1)
    
    def get_execution_summary(self) -> Dict[str, Any]:
        """Get executive summary"""
        return {
            "total_tasks": len(self._tasks),
            "completed": sum(1 for t in self._tasks.values() if t.status == "completed"),
            "failed": sum(1 for t in self._tasks.values() if t.status == "failed"),
            "pending": sum(1 for t in self._tasks.values() if t.status == "pending"),
            "running": sum(1 for t in self._tasks.values() if t.status == "running"),
            "tasks": {
                tid: {
                    "status": t.status,
                    "agent_type": t.agent_type,
                    "error": t.error,
                }
                for tid, t in self._tasks.items()
            },
        }


class SubAgentExecutor:
    """
    son Agent actuator
    
    Knowledge query failed Agent Create and execute sub Agent
    """
    
    def __init__(
        self,
        parent_agent,
        llm_service,
        tools: Dict[str, Any],
        event_emitter=None,
    ):
        self.parent_agent = parent_agent
        self.llm_service = llm_service
        self.tools = tools
        self.event_emitter = event_emitter
        
        self._child_agents: Dict[str, Any] = {}
        self._executor = DynamicAgentExecutor(
            llm_service=llm_service,
            tools=tools,
            event_emitter=event_emitter,
        )
    
    async def create_and_run_sub_agent(
        self,
        agent_type: str,
        task: str,
        context: Dict[str, Any] = None,
        knowledge_modules: List[str] = None,
    ) -> Dict[str, Any]:
        """
        Create and run sub Agent
        
        Args:
            agent_type: Agent Type (analysis, specialist)
            task: Task description
            context: task context
            knowledge_modules: Knowledge module
            
        Returns:
            son Agent Execution result
        """
        from ..agents import AnalysisAgent
        
        # Choose according to type Agent class
        agent_class_map = {
            "analysis": AnalysisAgent,
        }
        
        agent_class = agent_class_map.get(agent_type)
        if not agent_class:
            return {"success": False, "error": f"Unknown agent type: {agent_type}"}
        
        # Prepare to enter data
        input_data = {
            "task": task,
            "task_context": context or {},
            "project_info": context.get("project_info", {}) if context else {},
            "config": context.get("config", {}) if context else {},
        }
        
        # if parent Agent Yes handoff, passed to the child Agent
        if hasattr(self.parent_agent, "_incoming_handoff") and self.parent_agent._incoming_handoff:
            input_data["parent_handoff"] = self.parent_agent._incoming_handoff.to_dict()
        
        # executor Agent
        result = await self._executor.execute_agent(
            agent_class=agent_class,
            agent_config={},
            input_data=input_data,
            parent_id=self.parent_agent.agent_id,
            knowledge_modules=knowledge_modules,
        )
        
        # recorder Agent
        if result.get("agent_id"):
            self._child_agents[result["agent_id"]] = result
        
        return result
    
    async def run_parallel_sub_agents(
        self,
        sub_agent_configs: List[Dict[str, Any]],
    ) -> ExecutionResult:
        """
        Run multiple subs in parallel Agent
        
        Args:
            sub_agent_configs: son Agent Configuration list
                [{"agent_type": "analysis", "task": "...", "context": {...}, "knowledge_modules": [...]}]
                
        Returns:
            Aggregated execution results
        """
        tasks = []
        
        for i, config in enumerate(sub_agent_configs):
            task = ExecutionTask(
                agent_id=f"sub_{self.parent_agent.agent_id}_{i}",
                agent_type=config.get("agent_type", "analysis"),
                task=config.get("task", ""),
                context=config.get("context", {}),
                priority=config.get("priority", 0),
                dependencies=config.get("dependencies", []),
            )
            tasks.append(task)
        
        async def agent_factory(task: ExecutionTask) -> Dict[str, Any]:
            return await self.create_and_run_sub_agent(
                agent_type=task.agent_type,
                task=task.task,
                context=task.context,
                knowledge_modules=task.context.get("knowledge_modules"),
            )
        
        return await self._executor.execute_parallel(tasks, agent_factory)
    
    def get_child_results(self) -> Dict[str, Dict[str, Any]]:
        """Get all children Agent the result"""
        return self._child_agents.copy()
    
    def get_all_findings(self) -> List[Dict[str, Any]]:
        """Get all children Agent Vulnerabilities discovered"""
        findings = []
        for result in self._child_agents.values():
            if result.get("success") and result.get("data"):
                findings.extend(result["data"].get("findings", []))
        return findings
