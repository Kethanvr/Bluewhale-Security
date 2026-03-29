"""
BlueWhale Agent service module
Based on dynamics Agent tree-structured AI Code security audit

Architecture:
- OrchestratorAgent As an orchestration layer, dynamic scheduler Agent
- ReconAgent Responsible for reconnaissance and document analysis
- AnalysisAgent Responsible for vulnerability analysis

Workflow:
    START  Orchestrator  [Recon/Analysis]  Report  END

    Support dynamic creation of subAgentPerform professional analysis
"""

# event management
from .event_manager import EventManager, AgentEventEmitter

# Agent class
from .agents import (
    BaseAgent, AgentConfig, AgentResult,
    OrchestratorAgent, ReconAgent, AnalysisAgent,
)

# Core modules (status management, registry, messages)
from .core import (
    AgentState, AgentStatus,
    AgentRegistry, agent_registry,
    AgentMessage, MessageType, MessagePriority, MessageBus,
)

# Knowledge module system (based onRAG)
from .knowledge import (
    KnowledgeLoader, knowledge_loader,
    get_available_modules, get_module_content,
    SecurityKnowledgeRAG, security_knowledge_rag,
    SecurityKnowledgeQueryTool, GetVulnerabilityKnowledgeTool,
)

# Collaboration tools
from .tools import (
    ThinkTool, ReflectTool,
    CreateVulnerabilityReportTool,
    FinishScanTool,
    CreateSubAgentTool, SendMessageTool, ViewAgentGraphTool,
    WaitForMessageTool, AgentFinishTool,
)

# telemetry module
from .telemetry import Tracer, get_global_tracer, set_global_tracer


__all__ = [
    # event management
    "EventManager",
    "AgentEventEmitter",

    # Agent class
    "BaseAgent",
    "AgentConfig",
    "AgentResult",
    "OrchestratorAgent",
    "ReconAgent",
    "AnalysisAgent",

    # core module
    "AgentState",
    "AgentStatus",
    "AgentRegistry",
    "agent_registry",
    "AgentMessage",
    "MessageType",
    "MessagePriority",
    "MessageBus",

    # Knowledge module (based onRAG)
    "KnowledgeLoader",
    "knowledge_loader",
    "get_available_modules",
    "get_module_content",
    "SecurityKnowledgeRAG",
    "security_knowledge_rag",
    "SecurityKnowledgeQueryTool",
    "GetVulnerabilityKnowledgeTool",

    # Collaboration tools
    "ThinkTool",
    "ReflectTool",
    "CreateVulnerabilityReportTool",
    "FinishScanTool",
    "CreateSubAgentTool",
    "SendMessageTool",
    "ViewAgentGraphTool",
    "WaitForMessageTool",
    "AgentFinishTool",

    # telemetry module
    "Tracer",
    "get_global_tracer",
    "set_global_tracer",
]
