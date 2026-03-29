"""
Agent Status management module

Provide completeAgentStatus management supports:
- Complete lifecycle management
- State serialization and persistence
- Pause and resume
- DynamicAgenttree structure
"""

import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


def _generate_agent_id() -> str:
    """generate uniqueAgent ID"""
    return f"agent_{uuid.uuid4().hex[:8]}"


class AgentStatus(str, Enum):
    """Agent Running status"""
    CREATED = "created"          # Created, not started
    RUNNING = "running"          # Running
    WAITING = "waiting"          # Waiting (waiting for message or input)
    PAUSED = "paused"            # Suspended
    COMPLETED = "completed"      # Completed
    FAILED = "failed"            # failed
    STOPPED = "stopped"          # stopped
    STOPPING = "stopping"        # Stopping


class AgentState(BaseModel):
    """
    Agent state model
    
    containsAgentAll state information required for execution, supporting:
    - Complete lifecycle management
    - State serialization and persistence
    - Pause and resume
    - DynamicAgenttree structure
    """
    
    # ============ Basic information ============
    agent_id: str = Field(default_factory=_generate_agent_id)
    agent_name: str = "BlueWhale Agent"
    agent_type: str = "generic"  # recon, analysis, verification, specialist
    parent_id: Optional[str] = None  # fatherAgent ID(for dynamicAgenttree)
    
    # ============ Mission information ============
    task: str = ""
    task_context: Dict[str, Any] = Field(default_factory=dict)
    inherited_context: Dict[str, Any] = Field(default_factory=dict)  # from fatherAgentInherited context
    
    # ============ Knowledge module ============
    knowledge_modules: List[str] = Field(default_factory=list)  # Loaded knowledge module name
    
    # ============ Execution status ============
    status: AgentStatus = AgentStatus.CREATED
    iteration: int = 0
    max_iterations: int = 50
    
    # ============ Conversation history ============
    messages: List[Dict[str, Any]] = Field(default_factory=list)
    system_prompt: str = ""
    
    # ============ Execution record ============
    actions_taken: List[Dict[str, Any]] = Field(default_factory=list)
    observations: List[Dict[str, Any]] = Field(default_factory=list)
    errors: List[str] = Field(default_factory=list)
    
    # ============ discovery list ============
    findings: List[Dict[str, Any]] = Field(default_factory=list)
    
    # ============ Timestamp ============
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    started_at: Optional[str] = None
    last_updated: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    finished_at: Optional[str] = None
    
    # ============ waiting state ============
    waiting_for_input: bool = False
    waiting_start_time: Optional[datetime] = None
    waiting_reason: str = ""
    waiting_timeout_seconds: int = 600  # 10minutes timeout
    
    # ============ final result ============
    final_result: Optional[Dict[str, Any]] = None
    
    # ============ Statistics ============
    total_tokens: int = 0
    tool_calls: int = 0
    
    # ============ Flag bit ============
    stop_requested: bool = False
    max_iterations_warning_sent: bool = False
    
    class Config:
        use_enum_values = True
    
    # ============ State management methods ============
    
    def start(self) -> None:
        """Start execution"""
        self.status = AgentStatus.RUNNING
        self.started_at = datetime.now(timezone.utc).isoformat()
        self._update_timestamp()
    
    def increment_iteration(self) -> None:
        """Increase the number of iterations"""
        self.iteration += 1
        self._update_timestamp()
    
    def set_completed(self, final_result: Optional[Dict[str, Any]] = None) -> None:
        """Mark as complete"""
        self.status = AgentStatus.COMPLETED
        self.final_result = final_result
        self.finished_at = datetime.now(timezone.utc).isoformat()
        self._update_timestamp()
    
    def set_failed(self, error: str) -> None:
        """Mark as failed"""
        self.status = AgentStatus.FAILED
        self.add_error(error)
        self.finished_at = datetime.now(timezone.utc).isoformat()
        self._update_timestamp()
    
    def request_stop(self) -> None:
        """Request to stop"""
        self.stop_requested = True
        self.status = AgentStatus.STOPPING
        self._update_timestamp()
    
    def set_stopped(self) -> None:
        """Mark as stopped"""
        self.status = AgentStatus.STOPPED
        self.finished_at = datetime.now(timezone.utc).isoformat()
        self._update_timestamp()
    
    # ============ Waiting state management ============
    
    def enter_waiting_state(self, reason: str = "waiting for news") -> None:
        """Enter waiting state"""
        self.waiting_for_input = True
        self.waiting_start_time = datetime.now(timezone.utc)
        self.waiting_reason = reason
        self.status = AgentStatus.WAITING
        self._update_timestamp()
    
    def resume_from_waiting(self, new_task: Optional[str] = None) -> None:
        """Resume from waiting state"""
        self.waiting_for_input = False
        self.waiting_start_time = None
        self.waiting_reason = ""
        self.stop_requested = False
        self.status = AgentStatus.RUNNING
        if new_task:
            self.task = new_task
        self._update_timestamp()
    
    def has_waiting_timeout(self) -> bool:
        """Check if the wait times out"""
        if not self.waiting_for_input or not self.waiting_start_time:
            return False
        
        if self.stop_requested or self.status in [AgentStatus.COMPLETED, AgentStatus.FAILED]:
            return False
        
        elapsed = (datetime.now(timezone.utc) - self.waiting_start_time).total_seconds()
        return elapsed > self.waiting_timeout_seconds
    
    def is_waiting_for_input(self) -> bool:
        """Are you waiting for input?"""
        return self.waiting_for_input
    
    # ============ executive control ============
    
    def should_stop(self) -> bool:
        """should it stop"""
        return (
            self.stop_requested or 
            self.status in [AgentStatus.COMPLETED, AgentStatus.FAILED, AgentStatus.STOPPED] or
            self.has_reached_max_iterations()
        )
    
    def has_reached_max_iterations(self) -> bool:
        """Whether the maximum number of iterations has been reached"""
        return self.iteration >= self.max_iterations
    
    def is_approaching_max_iterations(self, threshold: float = 0.85) -> bool:
        """Is it close to the maximum number of iterations?"""
        return self.iteration >= int(self.max_iterations * threshold)
    
    # ============ Message management ============
    
    def add_message(self, role: str, content: Any) -> None:
        """Add message"""
        self.messages.append({
            "role": role,
            "content": content,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })
        self._update_timestamp()
    
    def get_conversation_history(self) -> List[Dict[str, Any]]:
        """Get conversation history (without timestamp, forLLMcall)"""
        return [{"role": m["role"], "content": m["content"]} for m in self.messages]
    
    # ============ Execution record ============
    
    def add_action(self, action: Dict[str, Any]) -> None:
        """Record actions performed"""
        self.actions_taken.append({
            "iteration": self.iteration,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": action,
        })
        self.tool_calls += 1
        self._update_timestamp()
    
    def add_observation(self, observation: Dict[str, Any]) -> None:
        """Record observations"""
        self.observations.append({
            "iteration": self.iteration,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "observation": observation,
        })
        self._update_timestamp()
    
    def add_error(self, error: str) -> None:
        """Log errors"""
        self.errors.append(f"Iteration {self.iteration}: {error}")
        self._update_timestamp()
    
    def add_finding(self, finding: Dict[str, Any]) -> None:
        """Add discovery"""
        finding["discovered_at"] = datetime.now(timezone.utc).isoformat()
        finding["discovered_by"] = self.agent_id
        self.findings.append(finding)
        self._update_timestamp()
    
    # ============ context management ============
    
    def update_context(self, key: str, value: Any) -> None:
        """Update task context"""
        self.task_context[key] = value
        self._update_timestamp()
    
    def inherit_context(self, parent_context: Dict[str, Any]) -> None:
        """inherit from parentAgentcontext"""
        self.inherited_context = parent_context.copy()
        self._update_timestamp()
    
    # ============ Statistics and summaries ============
    
    def add_tokens(self, tokens: int) -> None:
        """addtokenUsage"""
        self.total_tokens += tokens
        self._update_timestamp()
    
    def get_execution_summary(self) -> Dict[str, Any]:
        """Get executive summary"""
        return {
            "agent_id": self.agent_id,
            "agent_name": self.agent_name,
            "agent_type": self.agent_type,
            "parent_id": self.parent_id,
            "task": self.task,
            "status": self.status,
            "iteration": self.iteration,
            "max_iterations": self.max_iterations,
            "total_tokens": self.total_tokens,
            "tool_calls": self.tool_calls,
            "findings_count": len(self.findings),
            "errors_count": len(self.errors),
            "created_at": self.created_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "duration_seconds": self._calculate_duration(),
            "knowledge_modules": self.knowledge_modules,
        }
    
    def _calculate_duration(self) -> Optional[float]:
        """Calculate execution time"""
        if not self.started_at:
            return None
        
        end_time = self.finished_at or datetime.now(timezone.utc).isoformat()
        start = datetime.fromisoformat(self.started_at.replace('Z', '+00:00'))
        end = datetime.fromisoformat(end_time.replace('Z', '+00:00'))
        return (end - start).total_seconds()
    
    def _update_timestamp(self) -> None:
        """Update last modified time"""
        self.last_updated = datetime.now(timezone.utc).isoformat()
