"""
Agent Collaboration tools

Provide updatesAgentCreation, communication and management capabilities
"""

import logging
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field

from .base import AgentTool, ToolResult
from ..core.registry import agent_registry
from ..core.message import message_bus, MessageType, MessagePriority

logger = logging.getLogger(__name__)


class CreateAgentInput(BaseModel):
    """createAgentinput parameters"""
    name: str = Field(..., description="AgentName")
    task: str = Field(..., description="Task description")
    agent_type: str = Field(
        default="specialist",
        description="AgentType: analysis(analysis), verification(Verify), specialist(expert)"
    )
    knowledge_modules: Optional[str] = Field(
        default=None,
        description="Knowledge modules, comma separated, max5. Such as: sql_injection,xss,authentication"
    )
    inherit_context: bool = Field(
        default=True,
        description="Whether to inherit from parentAgentcontext"
    )
    execute_immediately: bool = Field(
        default=False,
        description="Whether to execute the child immediatelyAgent(Otherwise it will only be created but not executed)"
    )
    context: Optional[Dict[str, Any]] = Field(
        default=None,
        description="passed to childAgentcontextual data"
    )


class CreateSubAgentTool(AgentTool):
    """
    Create childAgentTools
    
    allowAgentDynamically create specialized sub-Agentto handle specific tasks.
    sonAgentSpecific knowledge modules can be loaded to focus on specific areas.
    
    Two modes are supported:
    1. Create only: createAgentBut it is not executed. It can be executed in batches later.
    2. Execute immediately: Create and execute immediatelyAgent, wait for the result to return
    """
    
    def __init__(
        self,
        parent_agent_id: str,
        llm_service=None,
        tools: Dict[str, Any] = None,
        event_emitter=None,
    ):
        super().__init__()
        self.parent_agent_id = parent_agent_id
        self.llm_service = llm_service
        self.tools = tools or {}
        self.event_emitter = event_emitter
        
        # sonAgentExecutor (lazy initialization)
        self._sub_executor = None
    
    def _get_executor(self):
        """Get subAgentactuator"""
        if self._sub_executor is None and self.llm_service:
            from ..core.executor import SubAgentExecutor
            # Need to get parentAgentExample
            parent_agent = agent_registry.get_agent(self.parent_agent_id)
            if parent_agent:
                self._sub_executor = SubAgentExecutor(
                    parent_agent=parent_agent,
                    llm_service=self.llm_service,
                    tools=self.tools,
                    event_emitter=self.event_emitter,
                )
        return self._sub_executor
    
    @property
    def name(self) -> str:
        return "create_sub_agent"
    
    @property
    def description(self) -> str:
        return """Create specialized subAgentto handle specific tasks.

Usage scenarios:
1. Discover specific vulnerability types that require in-depth analysis
2. Expertise is required to verify a finding
3. The task is too complex and needs to be broken down

parameters:
- name: AgentName (such as "SQLDetailed status list")
- task: Specific task description
- agent_type: AgentType (analysis/verification/specialist)
- knowledge_modules: Knowledge modules, comma separated (e.g. "sql_injection,database_security")
- inherit_context: Whether to inherit the current context
- execute_immediately: Whether to execute immediately (defaultfalse, create only)
- context: passed to childAgentcontextual data

NOTE: EachAgentMost loaded5knowledge module."""
    
    @property
    def args_schema(self):
        return CreateAgentInput
    
    async def _execute(
        self,
        name: str,
        task: str,
        agent_type: str = "specialist",
        knowledge_modules: Optional[str] = None,
        inherit_context: bool = True,
        execute_immediately: bool = False,
        context: Optional[Dict[str, Any]] = None,
        **kwargs
    ) -> ToolResult:
        """Create childAgent"""
        
        if not name or not name.strip():
            return ToolResult(success=False, error="AgentName cannot be empty")
        
        if not task or not task.strip():
            return ToolResult(success=False, error="Task description cannot be empty")
        
        # Analytical knowledge module
        modules = []
        if knowledge_modules:
            modules = [m.strip() for m in knowledge_modules.split(",") if m.strip()]
            if len(modules) > 5:
                return ToolResult(
                    success=False,
                    error="The number of knowledge modules cannot exceed5a"
                )
        
        # Verify knowledge module (if any)
        if modules:
            from ..knowledge import knowledge_loader
            validation = knowledge_loader.validate_modules(modules)
            if validation["invalid"]:
                available = knowledge_loader.get_all_module_names()
                return ToolResult(
                    success=False,
                    error=f"Invalid knowledge module: {validation['invalid']}. Available modules: {', '.join(available)}"
                )
        
        # generateAgent ID
        from ..core.state import _generate_agent_id
        agent_id = _generate_agent_id()
        
        # Register to the registry
        node = agent_registry.register_agent(
            agent_id=agent_id,
            agent_name=name.strip(),
            agent_type=agent_type,
            task=task.strip(),
            parent_id=self.parent_agent_id,
            knowledge_modules=modules,
        )
        
        # Create message queue
        message_bus.create_queue(agent_id)
        
        logger.info(f"Created sub-agent: {name} ({agent_id}), parent: {self.parent_agent_id}")
        
        # If you need to execute it immediately
        if execute_immediately:
            executor = self._get_executor()
            if executor:
                # Prepare context
                exec_context = context or {}
                exec_context["knowledge_modules"] = modules
                
                # executorAgent
                exec_result = await executor.create_and_run_sub_agent(
                    agent_type=agent_type if agent_type in ["analysis", "verification"] else "analysis",
                    task=task.strip(),
                    context=exec_context,
                    knowledge_modules=modules,
                )
                
                # Update registry status
                if exec_result.get("success"):
                    agent_registry.update_agent_status(agent_id, "completed", exec_result)
                else:
                    agent_registry.update_agent_status(agent_id, "failed", {"error": exec_result.get("error")})
                
                return ToolResult(
                    success=exec_result.get("success", False),
                    data={
                        "message": f"sonAgent '{name}' Execution completed" if exec_result.get("success") else f"sonAgent '{name}' Execution failed",
                        "agent_id": agent_id,
                        "execution_result": exec_result,
                        "findings": exec_result.get("data", {}).get("findings", []) if exec_result.get("success") else [],
                    },
                    error=exec_result.get("error"),
                    metadata=node,
                )
            else:
                logger.warning("SubAgentExecutor not available, agent created but not executed")
        
        return ToolResult(
            success=True,
            data={
                "message": f"sonAgent '{name}' Created",
                "agent_id": agent_id,
                "agent_info": {
                    "id": agent_id,
                    "name": name,
                    "type": agent_type,
                    "task": task[:100],
                    "knowledge_modules": modules,
                    "parent_id": self.parent_agent_id,
                    "status": "created",
                }
            },
            metadata=node,
        )


class SendMessageInput(BaseModel):
    """Send message input parameters"""
    target_agent_id: str = Field(..., description="targetAgent ID")
    message: str = Field(..., description="Message content")
    message_type: str = Field(
        default="information",
        description="Message type: query(Query), instruction(instructions), information(information)"
    )
    priority: str = Field(
        default="normal",
        description="priority: low, normal, high, urgent"
    )


class SendMessageTool(AgentTool):
    """
    Send message tool
    
    to otherAgentSend message, implementAgentcommunication between
    """
    
    def __init__(self, sender_agent_id: str):
        super().__init__()
        self.sender_agent_id = sender_agent_id
    
    @property
    def name(self) -> str:
        return "send_message"
    
    @property
    def description(self) -> str:
        return """to otherAgentSend message.

Usage scenarios:
1. XiangziAgentSend command
2. XiangfuAgentReport progress
3. Request otherAgentprovide information

parameters:
- target_agent_id: targetAgentofID
- message: Message content
- message_type: Message type (query/instruction/information)
- priority: priority (low/normal/high/urgent)"""
    
    @property
    def args_schema(self):
        return SendMessageInput
    
    async def _execute(
        self,
        target_agent_id: str,
        message: str,
        message_type: str = "information",
        priority: str = "normal",
        **kwargs
    ) -> ToolResult:
        """Send message"""
        
        if not target_agent_id:
            return ToolResult(success=False, error="targetAgent IDcannot be empty")
        
        if not message or not message.strip():
            return ToolResult(success=False, error="Message content cannot be empty")
        
        # Check targetAgentexists
        target_node = agent_registry.get_agent_node(target_agent_id)
        if not target_node:
            return ToolResult(
                success=False,
                error=f"targetAgent '{target_agent_id}' does not exist"
            )
        
        # Convert message type
        try:
            msg_type = MessageType(message_type)
        except ValueError:
            msg_type = MessageType.INFORMATION
        
        try:
            msg_priority = MessagePriority(priority)
        except ValueError:
            msg_priority = MessagePriority.NORMAL
        
        # Send message
        sent_message = message_bus.send_message(
            from_agent=self.sender_agent_id,
            to_agent=target_agent_id,
            content=message.strip(),
            message_type=msg_type,
            priority=msg_priority,
        )
        
        return ToolResult(
            success=True,
            data={
                "message": f"Message has been sent to '{target_node['name']}'",
                "message_id": sent_message.id,
                "target_agent": {
                    "id": target_agent_id,
                    "name": target_node["name"],
                    "status": target_node["status"],
                }
            },
            metadata=sent_message.to_dict(),
        )


class ViewAgentGraphTool(AgentTool):
    """
    ViewAgentDiagram tools
    
    view currentAgentTree structure and status
    """
    
    def __init__(self, current_agent_id: str):
        super().__init__()
        self.current_agent_id = current_agent_id
    
    @property
    def name(self) -> str:
        return "view_agent_graph"
    
    @property
    def description(self) -> str:
        return """view currentAgentTree structure and status.

Display:
- allAgentand its hierarchical relationship
- eachAgentstatus and tasks
- Loaded knowledge modules"""
    
    @property
    def args_schema(self):
        return None
    
    async def _execute(self, **kwargs) -> ToolResult:
        """ViewAgentFigure"""
        
        tree_view = agent_registry.get_agent_tree_view()
        stats = agent_registry.get_statistics()
        
        return ToolResult(
            success=True,
            data={
                "graph_structure": tree_view,
                "summary": stats,
                "current_agent_id": self.current_agent_id,
            },
        )


class WaitForMessageTool(AgentTool):
    """
    Waiting message tool
    
    letAgentEnter the waiting state and wait for otherAgentnews
    """
    
    def __init__(self, agent_id: str, agent_state=None):
        super().__init__()
        self.agent_id = agent_id
        self.agent_state = agent_state
    
    @property
    def name(self) -> str:
        return "wait_for_message"
    
    @property
    def description(self) -> str:
        return """Enter the waiting state and wait for otherAgentor user messages.

Usage scenarios:
1. waiting subAgentComplete tasks and report
2. Waiting for more information from the user
3. waiting for otherAgentcollaborative response

parameters:
- reason: Waiting reason"""
    
    @property
    def args_schema(self):
        return None
    
    async def _execute(
        self,
        reason: str = "waiting for news",
        **kwargs
    ) -> ToolResult:
        """Enter waiting state"""
        
        # updateAgentStatus
        if self.agent_state:
            self.agent_state.enter_waiting_state(reason)
        
        # Update registry
        agent_registry.update_agent_status(self.agent_id, "waiting")
        
        return ToolResult(
            success=True,
            data={
                "status": "waiting",
                "message": f"Agentwaiting: {reason}",
                "agent_id": self.agent_id,
                "resume_conditions": [
                    "received otherAgentnews",
                    "Receive user message",
                    "Wait timeout",
                ],
            },
        )


class AgentFinishInput(BaseModel):
    """AgentDetect data source type"""
    result_summary: str = Field(..., description="summary of results")
    findings: Optional[List[str]] = Field(default=None, description="discovery list")
    success: bool = Field(default=True, description="Is it successful?")
    recommendations: Optional[List[str]] = Field(default=None, description="Suggestion list")


class AgentFinishTool(AgentTool):
    """
    Agentcompletion tools
    
    sonAgentCalled after completing the task and reporting to the parentAgentReport results
    """
    
    def __init__(self, agent_id: str, agent_state=None):
        super().__init__()
        self.agent_id = agent_id
        self.agent_state = agent_state
    
    @property
    def name(self) -> str:
        return "agent_finish"
    
    @property
    def description(self) -> str:
        return """Complete the currentAgentmission and report to the fatherAgentReport.

Only sonAgentto use this tool. rootAgentshould be usedfinish_scan.

parameters:
- result_summary: summary of results
- findings: discovery list
- success: completed successfully
- recommendations: Suggestion list"""
    
    @property
    def args_schema(self):
        return AgentFinishInput
    
    async def _execute(
        self,
        result_summary: str,
        findings: Optional[List[str]] = None,
        success: bool = True,
        recommendations: Optional[List[str]] = None,
        **kwargs
    ) -> ToolResult:
        """CompleteAgentTask"""
        
        # Get parentAgent ID
        parent_id = agent_registry.get_parent(self.agent_id)
        
        if not parent_id:
            return ToolResult(
                success=False,
                error="This tool can only be used by subAgentUse. rootAgentPlease usefinish_scan."
            )
        
        # update status
        result = {
            "summary": result_summary,
            "findings": findings or [],
            "success": success,
            "recommendations": recommendations or [],
        }
        
        agent_registry.update_agent_status(
            self.agent_id,
            "completed" if success else "failed",
            result,
        )
        
        if self.agent_state:
            self.agent_state.set_completed(result)
        
        # XiangfuAgentSend completion report
        message_bus.send_completion_report(
            from_agent=self.agent_id,
            to_agent=parent_id,
            summary=result_summary,
            findings=[{"description": f} for f in (findings or [])],
            success=success,
        )
        
        agent_node = agent_registry.get_agent_node(self.agent_id)
        
        return ToolResult(
            success=True,
            data={
                "agent_completed": True,
                "parent_notified": True,
                "completion_summary": {
                    "agent_id": self.agent_id,
                    "agent_name": agent_node["name"] if agent_node else "Unknown",
                    "success": success,
                    "findings_count": len(findings or []),
                }
            },
        )


class RunSubAgentsInput(BaseModel):
    """batch executorAgentinput parameters"""
    agent_ids: List[str] = Field(..., description="to be executedAgent IDlist")
    parallel: bool = Field(default=True, description="Whether to execute in parallel")


class RunSubAgentsTool(AgentTool):
    """
    batch executorAgentTools
    
    Execute the created subAgent, supports parallel execution
    """
    
    def __init__(
        self,
        parent_agent_id: str,
        llm_service=None,
        tools: Dict[str, Any] = None,
        event_emitter=None,
    ):
        super().__init__()
        self.parent_agent_id = parent_agent_id
        self.llm_service = llm_service
        self.tools = tools or {}
        self.event_emitter = event_emitter
    
    @property
    def name(self) -> str:
        return "run_sub_agents"
    
    @property
    def description(self) -> str:
        return """Execute created children in batchesAgent.

Usage scenarios:
1. Create multiple childrenAgentLater batch execution
2. Execute multiple analysis tasks in parallel

parameters:
- agent_ids: to be executedAgent IDlist
- parallel: Whether to execute in parallel (defaulttrue)"""
    
    @property
    def args_schema(self):
        return RunSubAgentsInput
    
    async def _execute(
        self,
        agent_ids: List[str],
        parallel: bool = True,
        **kwargs
    ) -> ToolResult:
        """batch executorAgent"""
        
        if not agent_ids:
            return ToolResult(success=False, error="Agent IDList cannot be empty")
        
        # Verify allAgentexists and is currentAgentsonAgent
        valid_agents = []
        for aid in agent_ids:
            node = agent_registry.get_agent_node(aid)
            if not node:
                continue
            if node.get("parent_id") != self.parent_agent_id:
                continue
            if node.get("status") not in ["created", "pending"]:
                continue
            valid_agents.append(node)
        
        if not valid_agents:
            return ToolResult(
                success=False,
                error="No executable sub was foundAgent"
            )
        
        # Build execution tasks
        from ..core.executor import DynamicAgentExecutor, ExecutionTask
        
        executor = DynamicAgentExecutor(
            llm_service=self.llm_service,
            tools=self.tools,
            event_emitter=self.event_emitter,
        )
        
        tasks = []
        for node in valid_agents:
            task = ExecutionTask(
                agent_id=node["id"],
                agent_type=node["type"],
                task=node["task"],
                context={
                    "knowledge_modules": node.get("knowledge_modules", []),
                },
            )
            tasks.append(task)
        
        # definitionAgentFactory function
        async def agent_factory(task: ExecutionTask) -> Dict[str, Any]:
            from ..agents import AnalysisAgent
            
            agent_class_map = {
                "analysis": AnalysisAgent,
                "specialist": AnalysisAgent,  # Use analytics by defaultAgent
            }
            
            agent_class = agent_class_map.get(task.agent_type, AnalysisAgent)
            
            return await executor.execute_agent(
                agent_class=agent_class,
                agent_config={},
                input_data={
                    "task": task.task,
                    "task_context": task.context,
                },
                parent_id=self.parent_agent_id,
                knowledge_modules=task.context.get("knowledge_modules"),
            )
        
        # execute
        if parallel:
            result = await executor.execute_parallel(tasks, agent_factory)
        else:
            # sequential execution
            result = await executor.execute_parallel(tasks, agent_factory)
        
        return ToolResult(
            success=result.success,
            data={
                "message": f"Execution completed: {result.completed_agents}/{result.total_agents} success",
                "total_agents": result.total_agents,
                "completed": result.completed_agents,
                "failed": result.failed_agents,
                "findings_count": len(result.all_findings),
                "findings": result.all_findings[:20],  # Limit the number of returns
                "duration_ms": result.total_duration_ms,
                "tokens_used": result.total_tokens,
            },
            error="; ".join(result.errors) if result.errors else None,
            metadata={
                "agent_results": {
                    aid: {
                        "success": r.get("success"),
                        "findings_count": len(r.get("data", {}).get("findings", [])) if r.get("success") else 0,
                    }
                    for aid, r in result.agent_results.items()
                }
            },
        )


class CollectSubAgentResultsTool(AgentTool):
    """
    collectorAgentResults tools
    
    collect all subAgentexecution results and findings
    """
    
    def __init__(self, parent_agent_id: str):
        super().__init__()
        self.parent_agent_id = parent_agent_id
    
    @property
    def name(self) -> str:
        return "collect_sub_agent_results"
    
    @property
    def description(self) -> str:
        return """collect all subAgentexecution results.

Return:
- All childrenAgentstatus
- Summary list of findings
- Execution statistics"""
    
    @property
    def args_schema(self):
        return None
    
    async def _execute(self, **kwargs) -> ToolResult:
        """collectorAgentresult"""
        
        # Get all childrenAgent
        children = agent_registry.get_children(self.parent_agent_id)
        
        if not children:
            return ToolResult(
                success=True,
                data={
                    "message": "No sonAgent",
                    "children_count": 0,
                    "findings": [],
                }
            )
        
        all_findings = []
        completed = 0
        failed = 0
        running = 0
        
        child_summaries = []
        
        for child_id in children:
            node = agent_registry.get_agent_node(child_id)
            if not node:
                continue
            
            status = node.get("status", "unknown")
            
            if status == "completed":
                completed += 1
                # collect discoveries
                result = node.get("result", {})
                if isinstance(result, dict):
                    findings = result.get("findings", [])
                    if isinstance(findings, list):
                        all_findings.extend(findings)
            elif status == "failed":
                failed += 1
            elif status == "running":
                running += 1
            
            child_summaries.append({
                "id": child_id,
                "name": node.get("name"),
                "type": node.get("type"),
                "status": status,
                "findings_count": len(node.get("result", {}).get("findings", [])) if node.get("result") else 0,
            })
        
        return ToolResult(
            success=True,
            data={
                "message": f"Collection completed: {completed} Complete, {failed} failed, {running} Running",
                "children_count": len(children),
                "completed": completed,
                "failed": failed,
                "running": running,
                "total_findings": len(all_findings),
                "findings": all_findings,
                "children": child_summaries,
            },
        )
