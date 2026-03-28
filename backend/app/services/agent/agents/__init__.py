"""
混合 Agent 架构
包含 Orchestrator、Recon、Analysis Agent

协作机制：
- Agent 之间通过 TaskHandoff 传递结构化上下文
- 每个 Agent 完成后生成 handoff 给下一个 Agent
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

