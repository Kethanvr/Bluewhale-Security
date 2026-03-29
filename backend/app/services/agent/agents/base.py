"""
Agent base class
definition Agent Basic interfaces and common functions

Core principles:
1. LLM Yes Agent brain, participating in decision-making throughout the process
2. Agent pass between TaskHandoff Pass structured context
3. Events are divided into streaming events (front-end display) and persistent events (database records)
4. Support dynamicAgentTrees and expertise modules
5. Complete status management andAgentcommunication between
"""

from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional, AsyncGenerator, Tuple
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime, timezone
import asyncio
import json
import logging
import uuid

from ..core.state import AgentState, AgentStatus
from ..core.registry import agent_registry
from ..core.message import message_bus, MessageType, AgentMessage

logger = logging.getLogger(__name__)


class AgentType(Enum):
    """Agent Type"""
    ORCHESTRATOR = "orchestrator"
    RECON = "recon"
    ANALYSIS = "analysis"
    VERIFICATION = "verification"


class AgentPattern(Enum):
    """Agent operating mode"""
    REACT = "react"                    # Reactive: thinking-action-Observe loop
    PLAN_AND_EXECUTE = "plan_execute"  # Plan execution: plan first and then execute


@dataclass
class AgentConfig:
    """Agent Configuration"""
    name: str
    agent_type: AgentType
    pattern: AgentPattern = AgentPattern.REACT
    
    # LLM Configuration
    model: Optional[str] = None
    temperature: float = 0.1
    max_tokens: int = 8192
    
    # Enforcement restrictions
    max_iterations: int = 20
    timeout_seconds: int = 600
    
    # Tool configuration
    tools: List[str] = field(default_factory=list)
    
    # System prompt word
    system_prompt: Optional[str] = None
    
    # Metadata
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class AgentResult:
    """Agent Execution result"""
    success: bool
    data: Any = None
    error: Optional[str] = None
    
    # Execution statistics
    iterations: int = 0
    tool_calls: int = 0
    tokens_used: int = 0
    duration_ms: int = 0
    
    # intermediate results
    intermediate_steps: List[Dict[str, Any]] = field(default_factory=list)
    
    # Metadata
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    #  Collaboration information - Agent pass to next Agent structured information
    handoff: Optional["TaskHandoff"] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "success": self.success,
            "data": self.data,
            "error": self.error,
            "iterations": self.iterations,
            "tool_calls": self.tool_calls,
            "tokens_used": self.tokens_used,
            "duration_ms": self.duration_ms,
            "metadata": self.metadata,
            "handoff": self.handoff.to_dict() if self.handoff else None,
        }


@dataclass
class TaskHandoff:
    """
    Task handover agreement - Agent structured information passed between
    
    Design principles:
    1. Include enough context for the next Agent Understand pre-work
    2. Provide clear advice and concerns
    3. can be directly converted to LLM understandable prompt
    """
    # Basic information
    from_agent: str
    to_agent: str
    
    # Work summary
    summary: str
    work_completed: List[str] = field(default_factory=list)
    
    # Key findings and insights
    key_findings: List[Dict[str, Any]] = field(default_factory=list)
    insights: List[str] = field(default_factory=list)
    
    # Suggestions and concerns
    suggested_actions: List[Dict[str, Any]] = field(default_factory=list)
    attention_points: List[str] = field(default_factory=list)
    priority_areas: List[str] = field(default_factory=list)
    
    # contextual data
    context_data: Dict[str, Any] = field(default_factory=dict)
    
    # Confidence
    confidence: float = 0.8
    
    # Timestamp
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "from_agent": self.from_agent,
            "to_agent": self.to_agent,
            "summary": self.summary,
            "work_completed": self.work_completed,
            "key_findings": self.key_findings,
            "insights": self.insights,
            "suggested_actions": self.suggested_actions,
            "attention_points": self.attention_points,
            "priority_areas": self.priority_areas,
            "context_data": self.context_data,
            "confidence": self.confidence,
            "timestamp": self.timestamp.isoformat(),
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "TaskHandoff":
        return cls(
            from_agent=data.get("from_agent", ""),
            to_agent=data.get("to_agent", ""),
            summary=data.get("summary", ""),
            work_completed=data.get("work_completed", []),
            key_findings=data.get("key_findings", []),
            insights=data.get("insights", []),
            suggested_actions=data.get("suggested_actions", []),
            attention_points=data.get("attention_points", []),
            priority_areas=data.get("priority_areas", []),
            context_data=data.get("context_data", {}),
            confidence=data.get("confidence", 0.8),
        )
    
    def to_prompt_context(self) -> str:
        """
        Convert to LLM understandable contextual format
        This is the key! let LLM Able to understand the preamble Agent work
        """
        lines = [
            f"## from {self.from_agent} Agent handover of tasks",
            "",
            f"### Work summary",
            self.summary,
            "",
        ]
        
        if self.work_completed:
            lines.append("### completed work")
            for work in self.work_completed:
                lines.append(f"- {work}")
            lines.append("")
        
        if self.key_findings:
            lines.append("### Key findings")
            for i, finding in enumerate(self.key_findings[:15], 1):
                severity = finding.get("severity", "medium")
                title = finding.get("title", "Unknown")
                file_path = finding.get("file_path", "")
                lines.append(f"{i}. [{severity.upper()}] {title}")
                if file_path:
                    lines.append(f"   location: {file_path}:{finding.get('line_start', '')}")
                if finding.get("description"):
                    lines.append(f"   Description: {finding['description'][:100]}")
            lines.append("")
        
        if self.insights:
            lines.append("### Insights and Analysis")
            for insight in self.insights:
                lines.append(f"- {insight}")
            lines.append("")
        
        if self.suggested_actions:
            lines.append("### Recommended next steps")
            for action in self.suggested_actions:
                action_type = action.get("type", "general")
                description = action.get("description", "")
                priority = action.get("priority", "medium")
                lines.append(f"- [{priority.upper()}] {action_type}: {description}")
            lines.append("")
        
        if self.attention_points:
            lines.append("###  need special attention")
            for point in self.attention_points:
                lines.append(f"- {point}")
            lines.append("")
        
        if self.priority_areas:
            lines.append("### Priority analysis areas")
            for area in self.priority_areas:
                lines.append(f"- {area}")
        
        return "\n".join(lines)


class BaseAgent(ABC):
    """
    Agent base class
    
    Core principles:
    1. LLM Yes Agent brain, participating in decision-making throughout the process
    2. All logs should reflect LLM thought process
    3. The tool call is LLM decision-making results
    
    Collaboration principles:
    1. Pass TaskHandoff Message structure for communication between Agent context
    2. Generated after execution is complete TaskHandoff pass to next Agent
    3. Insights and findings should be documented in a structured way
    
    DynamicAgenttree:
    1. Support dynamic creation of subAgent
    2. Agentcommunicate via message bus
    3. Complete state management and lifecycle
    """
    
    def __init__(
        self,
        config: AgentConfig,
        llm_service,
        tools: Dict[str, Any],
        event_emitter=None,
        parent_id: Optional[str] = None,
        knowledge_modules: Optional[List[str]] = None,
    ):
        """
        initialization Agent
        
        Args:
            config: Agent Configuration
            llm_service: LLM service
            tools: Dictionary of available tools
            event_emitter: event emitter
            parent_id: fatherAgent ID(for dynamicAgenttree)
            knowledge_modules: Knowledge module to load
        """
        self.config = config
        self.llm_service = llm_service
        self.tools = tools
        self.event_emitter = event_emitter
        self.parent_id = parent_id
        self.knowledge_modules = knowledge_modules or []
        
        #  generate uniqueID
        self._agent_id = f"agent_{uuid.uuid4().hex[:8]}"
        
        #  Enhanced state management
        self._state = AgentState(
            agent_id=self._agent_id,
            agent_name=config.name,
            agent_type=config.agent_type.value,
            parent_id=parent_id,
            max_iterations=config.max_iterations,
            knowledge_modules=self.knowledge_modules,
        )
        
        # Running state (maintaining backward compatibility)
        self._iteration = 0
        self._total_tokens = 0
        self._tool_calls = 0
        self._cancelled = False

        # Get timeout configuration
        self._timeout_config = self._get_timeout_config()
        
        #  Collaboration status
        self._incoming_handoff: Optional[TaskHandoff] = None
        self._insights: List[str] = []  # Insights collected
        self._work_completed: List[str] = []  # Record of completed work
        
        #  Whether it has been registered to the registry
        self._registered = False
        
        #  Load the knowledge module to the system prompt word
        if self.knowledge_modules:
            self._load_knowledge_modules()
    
    def _register_to_registry(self, task: Optional[str] = None) -> None:
        """Register toAgentRegistry (delayed registration, inruncalled when)"""
        logger.debug(f"[AgentTree] _register_to_registry called: {self.config.name} (id={self._agent_id}, parent={self.parent_id}, _registered={self._registered})")
        
        if self._registered:
            logger.debug(f"[AgentTree] {self.config.name} Already registered, skip (id={self._agent_id})")
            return
        
        logger.debug(f"[AgentTree] Registering Agent: {self.config.name} (id={self._agent_id}, parent={self.parent_id})")
        
        agent_registry.register_agent(
            agent_id=self._agent_id,
            agent_name=self.config.name,
            agent_type=self.config.agent_type.value,
            task=task or self._state.task or "Initializing",
            parent_id=self.parent_id,
            agent_instance=self,
            state=self._state,
            knowledge_modules=self.knowledge_modules,
        )
        
        # Create message queue
        message_bus.create_queue(self._agent_id)
        self._registered = True
        
        tree = agent_registry.get_agent_tree()
        logger.debug(f"[AgentTree] Agent Registration completed: {self.config.name}, Current number of tree nodes: {len(tree['nodes'])}")
    
    def set_parent_id(self, parent_id: str) -> None:
        """set parentAgent ID(called during scheduling)"""
        self.parent_id = parent_id
        self._state.parent_id = parent_id
    
    def _load_knowledge_modules(self) -> None:
        """Load the knowledge module to the system prompt word"""
        if not self.knowledge_modules:
            return

        try:
            from ..knowledge import knowledge_loader

            enhanced_prompt = knowledge_loader.build_system_prompt_with_modules(
                self.config.system_prompt or "",
                self.knowledge_modules,
            )
            self.config.system_prompt = enhanced_prompt

            logger.info(f"[{self.name}] Loaded knowledge modules: {self.knowledge_modules}")
        except Exception as e:
            logger.warning(f"Failed to load knowledge modules: {e}")

    def _get_timeout_config(self) -> Dict[str, int]:
        """
        Get timeout configuration (seconds)

        Priority: User Configuration > Environment variable default value

        Returns:
            A dictionary containing various timeout configurations
        """
        from app.core.config import settings

        # try to start from llm_service Get the user-configured timeout value
        if hasattr(self.llm_service, 'get_agent_timeout_config'):
            return self.llm_service.get_agent_timeout_config()

        # Fallback to environment variable default values
        return {
            'llm_first_token_timeout': getattr(settings, 'LLM_FIRST_TOKEN_TIMEOUT', 30),
            'llm_stream_timeout': getattr(settings, 'LLM_STREAM_TIMEOUT', 60),
            'agent_timeout': getattr(settings, 'AGENT_TIMEOUT_SECONDS', 1800),
            'sub_agent_timeout': getattr(settings, 'SUB_AGENT_TIMEOUT_SECONDS', 600),
            'tool_timeout': getattr(settings, 'TOOL_TIMEOUT_SECONDS', 60),
        }
    
    @property
    def name(self) -> str:
        return self.config.name
    
    @property
    def agent_id(self) -> str:
        return self._agent_id
    
    @property
    def state(self) -> AgentState:
        return self._state
    
    @property
    def agent_type(self) -> AgentType:
        return self.config.agent_type
    
    # ============ AgentInter-message processing ============
    
    def check_messages(self) -> List[AgentMessage]:
        """
        Check and process received messages
        
        Returns:
            Unread message list
        """
        messages = message_bus.get_messages(
            self._agent_id,
            unread_only=True,
            mark_as_read=True,
        )
        
        for msg in messages:
            # Process messages
            if msg.from_agent == "user":
                # User messages are added directly to the conversation history
                self._state.add_message("user", msg.content)
            else:
                # AgentInter-message usageXMLTry a smaller scope of operations
                self._state.add_message("user", msg.to_xml())
            
            # If in waiting state, resume execution
            if self._state.is_waiting_for_input():
                self._state.resume_from_waiting()
                agent_registry.update_agent_status(self._agent_id, "running")
        
        return messages
    
    def has_pending_messages(self) -> bool:
        """Check if there are any pending messages"""
        return message_bus.has_unread_messages(self._agent_id)
    
    def send_message_to_parent(
        self,
        content: str,
        message_type: MessageType = MessageType.INFORMATION,
    ) -> None:
        """XiangfuAgentSend message"""
        if self.parent_id:
            message_bus.send_message(
                from_agent=self._agent_id,
                to_agent=self.parent_id,
                content=content,
                message_type=message_type,
            )
    
    def send_message_to_agent(
        self,
        target_id: str,
        content: str,
        message_type: MessageType = MessageType.INFORMATION,
    ) -> None:
        """to specifyAgentSend message"""
        message_bus.send_message(
            from_agent=self._agent_id,
            to_agent=target_id,
            content=content,
            message_type=message_type,
        )
    
    # ============ life cycle management ============
    
    def on_start(self) -> None:
        """AgentCalled when execution starts"""
        self._state.start()
        agent_registry.update_agent_status(self._agent_id, "running")
    
    def on_complete(self, result: Dict[str, Any]) -> None:
        """AgentCalled when complete"""
        self._state.set_completed(result)
        agent_registry.update_agent_status(self._agent_id, "completed", result)
        
        # XiangfuAgentslightly shorter)
        if self.parent_id:
            message_bus.send_completion_report(
                from_agent=self._agent_id,
                to_agent=self.parent_id,
                summary=result.get("summary", "Task completed"),
                findings=result.get("findings", []),
                success=True,
            )
    
    def on_error(self, error: str) -> None:
        """AgentCalled on error"""
        self._state.set_failed(error)
        agent_registry.update_agent_status(self._agent_id, "failed", {"error": error})
    
    @abstractmethod
    async def run(self, input_data: Dict[str, Any]) -> AgentResult:
        """
        execute Agent Task
        
        Args:
            input_data: Enter data
            
        Returns:
            Agent Execution result
        """
        pass
    
    def cancel(self):
        """Cancel execution"""
        self._cancelled = True
        logger.info(f"[{self.name}] Cancel requested")
    
        #  External cancel check callback
        self._cancel_callback = None

    def set_cancel_callback(self, callback) -> None:
        """Set external cancel check callback"""
        self._cancel_callback = callback

    @property
    def is_cancelled(self) -> bool:
        """Check if canceled (contains internal flag and external callback)"""
        if self._cancelled:
            return True
        # Check for external callbacks
        if self._cancel_callback and self._cancel_callback():
            self._cancelled = True
            logger.info(f"[{self.name}] Detected cancellation from callback")
            return True
        return False
    
    # ============ collaborative approach ============
    
    def receive_handoff(self, handoff: TaskHandoff):
        """
        Receive from preamble Agent handover of tasks
        
        Args:
            handoff: Task handover object
        """
        self._incoming_handoff = handoff
        logger.info(
            f"[{self.name}] Received handoff from {handoff.from_agent}: "
            f"{handoff.summary[:50]}..."
        )
    
    def get_handoff_context(self) -> str:
        """
        Get the handover context (used to build LLM prompt)
        
        Returns:
            Formatted context string
        """
        if not self._incoming_handoff:
            return ""
        return self._incoming_handoff.to_prompt_context()
    
    def add_insight(self, insight: str):
        """Record insights"""
        self._insights.append(insight)
    
    def record_work(self, work: str):
        """Record work completed"""
        self._work_completed.append(work)
    
    def create_handoff(
        self,
        to_agent: str,
        summary: str,
        key_findings: List[Dict[str, Any]] = None,
        suggested_actions: List[Dict[str, Any]] = None,
        attention_points: List[str] = None,
        priority_areas: List[str] = None,
        context_data: Dict[str, Any] = None,
    ) -> TaskHandoff:
        """
        Create task handover
        
        Args:
            to_agent: target Agent
            summary: Work summary
            key_findings: Key findings
            suggested_actions: Recommended action
            attention_points: Points that need attention
            priority_areas: Priority analysis areas
            context_data: contextual data
            
        Returns:
            TaskHandoff object
        """
        return TaskHandoff(
            from_agent=self.name,
            to_agent=to_agent,
            summary=summary,
            work_completed=self._work_completed.copy(),
            key_findings=key_findings or [],
            insights=self._insights.copy(),
            suggested_actions=suggested_actions or [],
            attention_points=attention_points or [],
            priority_areas=priority_areas or [],
            context_data=context_data or {},
        )
    
    def build_prompt_with_handoff(self, base_prompt: str) -> str:
        """
        Construct a handover context prompt
        
        Args:
            base_prompt: Basics prompt
            
        Returns:
            enhanced prompt
        """
        handoff_context = self.get_handoff_context()
        if not handoff_context:
            return base_prompt
        
        return f"""{base_prompt}

---
## Preface Agent handover information

{handoff_context}

---
Please preface based on the above Agent information and combine it with your professional capabilities.
"""
    
    # ============ Core event emission method ============
    
    async def emit_event(
        self,
        event_type: str,
        message: str,
        **kwargs
    ):
        """launch event"""
        if self.event_emitter:
            from ..event_manager import AgentEventData
            
            # Prepare metadata
            metadata = kwargs.get("metadata", {}) or {}
            if "agent_name" not in metadata:
                metadata["agent_name"] = self.name
            
            # Separate known fields and unknown fields
            known_fields = {
                "phase", "tool_name", "tool_input", "tool_output", 
                "tool_duration_ms", "finding_id", "tokens_used"
            }
            
            event_kwargs = {}
            for k, v in kwargs.items():
                if k in known_fields:
                    event_kwargs[k] = v
                elif k != "metadata":
                    # Put unknown fields into metadata
                    metadata[k] = v
            
            await self.event_emitter.emit(AgentEventData(
                event_type=event_type,
                message=message,
                metadata=metadata,
                **event_kwargs
            ))
    
    # ============ LLM Think about related events ============
    
    async def emit_thinking(self, message: str):
        """launch LLM Think about events"""
        await self.emit_event("thinking", message)
    
    async def emit_llm_start(self, iteration: int):
        """launch LLM start thinking about events"""
        await self.emit_event(
            "llm_start",
            f"[{self.name}] No. {iteration} Round iteration starts",
            metadata={"iteration": iteration}
        )
    
    async def emit_llm_thought(self, thought: str, iteration: int):
        """launch LLM Think content events - This is the core! show LLM what are you thinking about"""
        # Cut off long thoughts
        display_thought = thought[:500] + "..." if len(thought) > 500 else thought
        await self.emit_event(
            "llm_thought",
            f"[{self.name}] think: {display_thought}",
            metadata={
                "thought": thought,
                "iteration": iteration,
            }
        )
    
    async def emit_thinking_start(self):
        """Emit start thinking event (for streaming output)"""
        await self.emit_event("thinking_start", "start thinking...")
    
    async def emit_thinking_token(self, token: str, accumulated: str):
        """launch thinking token Event (for streaming output)"""
        await self.emit_event(
            "thinking_token",
            "",  # No need message, the front end starts from metadata get
            metadata={
                "token": token,
                "accumulated": accumulated,
            }
        )
    
    async def emit_thinking_end(self, full_response: str):
        """Emit the thought end event (for streaming output)"""
        await self.emit_event(
            "thinking_end",
            "Thinking completed",
            metadata={"accumulated": full_response}
        )
    
    async def emit_llm_decision(self, decision: str, reason: str = ""):
        """launch LLM decision event - show LLM what decision was made"""
        await self.emit_event(
            "llm_decision",
            f"[{self.name}] decision making: {decision}" + (f" ({reason})" if reason else ""),
            metadata={
                "decision": decision,
                "reason": reason,
            }
        )
    
    async def emit_llm_complete(self, result_summary: str, tokens_used: int):
        """launch LLM completion event"""
        await self.emit_event(
            "llm_complete",
            f"[{self.name}] Complete: {result_summary} (consume {tokens_used} tokens)",
            metadata={
                "tokens_used": tokens_used,
            }
        )
    
    async def emit_llm_action(self, action: str, action_input: Dict):
        """launch LLM action decision event"""
        await self.emit_event(
            "llm_action",
            f"[{self.name}] perform action: {action}",
            metadata={
                "action": action,
                "action_input": action_input,
            }
        )
    
    async def emit_llm_observation(self, observation: str):
        """launch LLM Observe events"""
        # Truncate observations that are too long
        display_obs = observation[:300] + "..." if len(observation) > 300 else observation
        await self.emit_event(
            "llm_observation",
            f"[{self.name}] Observations: {display_obs}",
            metadata={
                "observation": observation[:2000],  # Limit storage length
            }
        )
    
    # ============ Tool call related events ============
    
    async def emit_tool_call(self, tool_name: str, tool_input: Dict):
        """Emit tool call event"""
        await self.emit_event(
            "tool_call",
            f"[{self.name}] Call tool: {tool_name}",
            tool_name=tool_name,
            tool_input=tool_input,
        )
    
    async def emit_tool_result(self, tool_name: str, result: str, duration_ms: int):
        """Launch tool result event"""
        #  Fix: Make sure result Not for None, to avoid showing "None" string
        safe_result = result if result and result != "None" else ""
        tool_output_dict = {"result": safe_result[:2000] if safe_result else ""}  # Truncate long output
        await self.emit_event(
            "tool_result",
            f"[{self.name}] Tools {tool_name} Complete ({duration_ms}ms)",
            tool_name=tool_name,
            tool_output=tool_output_dict,
            tool_duration_ms=duration_ms,
        )
    
    # ============ Discover related events ============

    async def emit_finding(self, title: str, severity: str, vuln_type: str, file_path: str = "", is_verified: bool = False):
        """Launch vulnerability discovery event"""
        import uuid
        finding_id = str(uuid.uuid4())

        #  Use EventManager.emit_finding Send the correct event type
        if self.event_emitter and hasattr(self.event_emitter, 'emit_finding'):
            await self.event_emitter.emit_finding(
                finding_id=finding_id,
                title=title,
                severity=severity,
                vulnerability_type=vuln_type,
                is_verified=is_verified,
            )
        else:
            # Fallback: Use generic event emission
            severity_emoji = {
                "critical": "",
                "high": "",
                "medium": "",
                "low": "",
            }.get(severity.lower(), "")

            event_type = "finding_verified" if is_verified else "finding_new"
            await self.emit_event(
                event_type,
                f"{severity_emoji} [{self.name}] Discover vulnerabilities: [{severity.upper()}] {title}\n   Type: {vuln_type}\n   location: {file_path}",
                metadata={
                    "id": finding_id,
                    "title": title,
                    "severity": severity,
                    "vulnerability_type": vuln_type,
                    "file_path": file_path,
                    "is_verified": is_verified,
                }
            )
    
    # ============ common tool methods ============
    
    async def call_tool(self, tool_name: str, **kwargs) -> Any:
        """
        Call tool
        
        Args:
            tool_name: Tool name
            **kwargs: Tool parameters
            
        Returns:
            Tool execution results
        """
        tool = self.tools.get(tool_name)
        if not tool:
            logger.warning(f"Tool not found: {tool_name}")
            return None
        
        self._tool_calls += 1
        await self.emit_tool_call(tool_name, kwargs)
        
        import time
        start = time.time()
        
        result = await tool.execute(**kwargs)
        
        duration_ms = int((time.time() - start) * 1000)
        await self.emit_tool_result(tool_name, str(result.data)[:500], duration_ms)
        
        return result
    
    async def call_llm(
        self,
        messages: List[Dict[str, str]],
        tools: Optional[List[Dict]] = None,
    ) -> Dict[str, Any]:
        """
        call LLM
        
        Args:
            messages: Message list
            tools: Description of available tools

        Returns:
            LLM response
        """
        self._iteration += 1

        try:
            #  Not transitive temperature and max_tokens, let LLMService Use user configuration
            response = await self.llm_service.chat_completion(
                messages=messages,
                tools=tools,
            )

            if response.get("usage"):
                self._total_tokens += response["usage"].get("total_tokens", 0)

            return response

        except Exception as e:
            logger.error(f"LLM call failed: {e}")
            raise
    
    def get_tool_descriptions(self) -> List[Dict[str, Any]]:
        """Get tool description (for LLM)"""
        descriptions = []
        
        for name, tool in self.tools.items():
            if name.startswith("_"):
                continue
            
            desc = {
                "type": "function",
                "function": {
                    "name": name,
                    "description": tool.description,
                }
            }
            
            # Add parameters schema
            if hasattr(tool, 'args_schema') and tool.args_schema:
                desc["function"]["parameters"] = tool.args_schema.schema()
            
            descriptions.append(desc)
        
        return descriptions
    
    def get_stats(self) -> Dict[str, Any]:
        """Get execution statistics"""
        return {
            "agent": self.name,
            "type": self.agent_type.value,
            "iterations": self._iteration,
            "tool_calls": self._tool_calls,
            "tokens_used": self._total_tokens,
        }
    
    # ============ Memory Compression ============
    
    def compress_messages_if_needed(
        self,
        messages: List[Dict[str, str]],
        max_tokens: int = 100000,
    ) -> List[Dict[str, str]]:
        """
        If the message history is too long, automatically compress it
        
        Args:
            messages: Message list
            max_tokens: maximumtokennumber
            
        Returns:
            Compressed message list
        """
        from ...llm.memory_compressor import MemoryCompressor
        
        compressor = MemoryCompressor(max_total_tokens=max_tokens)
        
        if compressor.should_compress(messages):
            logger.info(f"[{self.name}] Compressing conversation history...")
            compressed = compressor.compress_history(messages)
            logger.info(f"[{self.name}] Compressed {len(messages)} -> {len(compressed)} messages")
            return compressed
        
        return messages
    
    # ============ Unified streaming LLM call ============

    async def stream_llm_call(
        self,
        messages: List[Dict[str, str]],
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        auto_compress: bool = True,
    ) -> Tuple[str, int]:
        """
        Unified streaming LLM call method

        all Agent Share this method to avoid duplication of code

        Args:
            messages: Message list
            temperature: temperature (None when using user configuration)
            max_tokens: maximum token number (None when using user configuration)
            auto_compress: Whether to automatically compress long message history

        Returns:
            (Full response content, tokenQuantity)
        """
        #  Automatically compress long message history
        if auto_compress:
            messages = self.compress_messages_if_needed(messages)

        accumulated = ""
        total_tokens = 0

        #  at the beginning LLM Check for cancellation before calling
        if self.is_cancelled:
            logger.info(f"[{self.name}] Cancelled before LLM call")
            return "", 0

        import asyncio
        logger.info(f"[{self.name}]  API RateLimit protection: sleeping 12s to avoid 429 quota errors...")
        await asyncio.sleep(12)

        logger.info(f"[{self.name}]  Starting stream_llm_call, emitting thinking_start...")
        await self.emit_thinking_start()
        logger.info(f"[{self.name}]  thinking_start emitted, starting LLM stream...")

        try:
            # Get the streaming iterator (passed in None when using user configuration)
            stream = self.llm_service.chat_completion_stream(
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            # Compatible with different versions python async generator
            iterator = stream.__aiter__()

            import time
            first_token_received = False
            last_activity = time.time()

            while True:
                # Check canceled
                if self.is_cancelled:
                    logger.info(f"[{self.name}] Cancelled during LLM streaming loop")
                    break
                
                try:
                    #  Use user-configured timeout
                    # first one token Use the firstTokentimeout, follow-up token Use streaming timeout
                    first_token_timeout = float(self._timeout_config.get('llm_first_token_timeout', 30))
                    stream_timeout = float(self._timeout_config.get('llm_stream_timeout', 60))
                    timeout = first_token_timeout if not first_token_received else stream_timeout

                    chunk = await asyncio.wait_for(iterator.__anext__(), timeout=timeout)

                    last_activity = time.time()
                    
                    if chunk["type"] == "token":
                        first_token_received = True
                        token = chunk["content"]
                        #  accumulate content, ensure accumulated Variable update
                        # Note: some adapter returned chunk["accumulated"] may already contain cumulative values,
                        # But to be on the safe side, if inconsistent, we accumulate it ourselves
                        if "accumulated" in chunk:
                            accumulated = chunk["accumulated"]
                        else:
                            # if adapter Did not return accumulated, we fight it ourselves
                            # NOTE: If it is token type,content is the increment
                            # if accumulated Covered, need to be careful.
                            # actually service.py in chat_completion_stream Guaranteed accumulated exist
                            # Here we trust service layered accumulated
                            pass

                        # Double check if accumulated is empty but we have token
                        if not accumulated and token:
                            accumulated += token # Fallback

                        await self.emit_thinking_token(token, accumulated)
                        #  CRITICAL: Yield control to the event loop and let SSE Opportunity to send events
                        await asyncio.sleep(0)

                    elif chunk["type"] == "done":
                        accumulated = chunk["content"]
                        if chunk.get("usage"):
                            total_tokens = chunk["usage"].get("total_tokens", 0)
                        break

                    elif chunk["type"] == "error":
                        accumulated = chunk.get("accumulated", "")
                        error_msg = chunk.get("error", "Unknown error")
                        error_type = chunk.get("error_type", "unknown")
                        user_message = chunk.get("user_message", error_msg)
                        logger.error(f"[{self.name}] Stream error ({error_type}): {error_msg}")

                        if chunk.get("usage"):
                            total_tokens = chunk["usage"].get("total_tokens", 0)

                        # Use special prefix tags API Error, so that the caller can identify
                        # Format:[API_ERROR:error_type] user_message
                        if error_type in ("rate_limit", "quota_exceeded", "authentication", "connection"):
                            accumulated = f"[API_ERROR:{error_type}] {user_message}"
                        elif not accumulated:
                            accumulated = f"[System error: {error_msg}] Please rethink and output your decision."
                        break

                except StopAsyncIteration:
                    break
                except asyncio.TimeoutError:
                    timeout_type = "First Token" if not first_token_received else "Stream"
                    logger.error(f"[{self.name}] LLM {timeout_type} Timeout ({timeout}s)")
                    error_msg = f"LLM Response timeout ({timeout_type}, {timeout}s)"
                    await self.emit_event("error", error_msg)
                    if not accumulated:
                         accumulated = f"[timeout error: {timeout}s No response] Please try simplifying the request or try again."
                    break
                    
        except asyncio.CancelledError:
            logger.info(f"[{self.name}] LLM call cancelled")
            raise
        except Exception as e:
            #  Enhance exception handling to avoid swallowing errors
            logger.error(f"[{self.name}] Unexpected error in stream_llm_call: {e}", exc_info=True)
            await self.emit_event("error", f"LLM Call error: {str(e)}")
            accumulated = f"[LLMCall error: {str(e)}] Please try again."
        finally:
            await self.emit_thinking_end(accumulated)
        
        #  Log empty response warnings to aid debugging
        if not accumulated or not accumulated.strip():
            logger.warning(f"[{self.name}] Empty LLM response returned (total_tokens: {total_tokens})")
        
        return accumulated, total_tokens
    
    async def execute_tool(self, tool_name: str, tool_input: Dict) -> str:
        """
        Unified tool execution method - Supports cancellation and timeout

        Args:
            tool_name: Tool name
            tool_input: Tool parameters

        Returns:
            Tool execution result string
        """
        #  Check for cancellation before executing tool
        if self.is_cancelled:
            return " Task canceled"

        tool = self.tools.get(tool_name)

        if not tool:
            return f"Error: Tools '{tool_name}' Doesn't exist. Available tools: {list(self.tools.keys())}"

        try:
            self._tool_calls += 1
            await self.emit_tool_call(tool_name, tool_input)

            import time
            start = time.time()

            #  Set different timeouts based on tool type
            tool_timeouts = {
                "semgrep_scan": 120,      # External scanning tools take longer
                "bandit_scan": 90,
                "gitleaks_scan": 60,
                "npm_audit": 90,
                "safety_scan": 60,
                "kunlun_scan": 180,
                "osv_scanner": 60,
                "trufflehog_scan": 90,
                "sandbox_exec": 60,
                "php_test": 30,
                "command_injection_test": 30,
                "sql_injection_test": 30,
                "xss_test": 30,
            }
            #  Use user-configured default tool timeout
            default_tool_timeout = self._timeout_config.get('tool_timeout', 60)
            timeout = tool_timeouts.get(tool_name, default_tool_timeout)

            #  Use asyncio.wait_for Add timeout control and support cancellation
            async def execute_with_cancel_check():
                """Packaging tool execution, periodically checking cancellation status"""
                # Create tools to perform tasks
                execute_task = asyncio.create_task(tool.execute(**tool_input))

                try:
                    # Use a loop to periodically check the cancellation status
                    while not execute_task.done():
                        if self.is_cancelled:
                            execute_task.cancel()
                            try:
                                await execute_task
                            except asyncio.CancelledError:
                                pass
                            raise asyncio.CancelledError("Task canceled")

                        # Wait for task completion or timeout check interval
                        try:
                            return await asyncio.wait_for(
                                asyncio.shield(execute_task),
                                timeout=0.5  # every0.5Check the cancellation status once every second
                            )
                        except asyncio.TimeoutError:
                            continue  # Continue checking

                    return await execute_task
                except asyncio.CancelledError:
                    if not execute_task.done():
                        execute_task.cancel()
                    raise

            try:
                result = await asyncio.wait_for(
                    execute_with_cancel_check(),
                    timeout=timeout
                )
            except asyncio.TimeoutError:
                duration_ms = int((time.time() - start) * 1000)
                await self.emit_tool_result(tool_name, f"timeout ({timeout}s)", duration_ms)
                return f" Tools '{tool_name}' Execution timeout ({timeout}seconds), please try other methods or reduce the operating range."
            except asyncio.CancelledError:
                duration_ms = int((time.time() - start) * 1000)
                await self.emit_tool_result(tool_name, "Canceled", duration_ms)
                return " Task canceled"

            duration_ms = int((time.time() - start) * 1000)
            #  Fix: Make sure to pass a meaningful result string, avoid "None"
            result_preview = str(result.data)[:200] if result.data is not None else (result.error[:200] if result.error else "")
            await self.emit_tool_result(tool_name, result_preview, duration_ms)

            #  Check again for cancellation after tool execution
            if self.is_cancelled:
                return " Task canceled"

            if result.success:
                output = str(result.data)

                # contains metadata additional information in
                if result.metadata:
                    if "issues" in result.metadata:
                        output += f"\n\nIssues found:\n{json.dumps(result.metadata['issues'], ensure_ascii=False, indent=2)}"
                    if "findings" in result.metadata:
                        output += f"\n\ndiscover:\n{json.dumps(result.metadata['findings'][:10], ensure_ascii=False, indent=2)}"

                # Truncate output that is too long
                if len(output) > 6000:
                    output = output[:6000] + f"\n\n... [The output has been truncated, totaling {len(str(result.data))} character]"
                return output
            else:
                #  Output detailed error information, including the original error
                error_msg = f""" Tool execution failed

**Tools**: {tool_name}
**parameters**: {json.dumps(tool_input, ensure_ascii=False, indent=2) if tool_input else 'None'}
**Error**: {result.error}

Please adjust parameters according to the error message or try other methods."""
                return error_msg

        except asyncio.CancelledError:
            logger.info(f"[{self.name}] Tool '{tool_name}' execution cancelled")
            return " Task canceled"
        except Exception as e:
            import traceback
            logger.error(f"Tool execution error: {e}")
            #  Output the complete original error message, including stack trace
            error_msg = f""" Tool execution exception

**Tools**: {tool_name}
**parameters**: {json.dumps(tool_input, ensure_ascii=False, indent=2) if tool_input else 'None'}
**Error type**: {type(e).__name__}
**error message**: {str(e)}
**stack trace**:
```
{traceback.format_exc()}
```

Please analyze the cause of the error. You may need to:
1. Check whether the parameter format is correct
2. Try other tools
3. If it is a permission or resource issue, skip this operation"""
            return error_msg
    
    def get_tools_description(self) -> str:
        """Generate tool description text (for prompt)"""
        tools_info = []
        for name, tool in self.tools.items():
            if name.startswith("_"):
                continue
            desc = f"- {name}: {getattr(tool, 'description', 'No description')}"
            tools_info.append(desc)
        return "\n".join(tools_info)
