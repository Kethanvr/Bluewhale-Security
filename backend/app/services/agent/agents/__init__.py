"""
mix Agent Architecture
contains Orchestrator,Recon,Analysis Agent

Collaboration mechanism:
- Agent pass between TaskHandoff Pass structured context
- each Agent Generate after completion handoff to the next one Agent
"""

from .base import BaseAgent, AgentConfig, AgentResult, TaskHandoff
from .orchestrator import OrchestratorAgent
from .recon import ReconAgent
from .analysis import AnalysisAgent

__all__ = [
    "BaseAgent",
    "AgentConfig",
    "AgentResult",
    "TaskHandoff",
    "OrchestratorAgent",
    "ReconAgent",
    "AnalysisAgent",
]

