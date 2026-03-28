"""
Think Tools - Deep reasoning tools

letAgentEngage in deep thinking and reasoning for:
- Analyze complex situations
- Plan your next move
- Assess the severity of findings
- Decide if you need to create a childAgent
"""

import logging
from typing import Optional
from pydantic import BaseModel, Field

from .base import AgentTool, ToolResult

logger = logging.getLogger(__name__)


class ThinkInput(BaseModel):
    """ThinkTool input parameters"""
    thought: str = Field(
        ...,
        description="Thinking content, which can be analysis, planning, evaluation, etc."
    )
    category: Optional[str] = Field(
        default="general",
        description="Think Categories: analysis(analysis), planning(planning), evaluation(Assessment), decision(decision making)"
    )


class ThinkTool(AgentTool):
    """
    Think Tools
    
    This is a letAgentTools for deep reasoning.AgentYou can use it to:
    - Analyze complex situations: When faced with complex code logic or uncertain vulnerability clues
    - Plan your next move: Plan your strategy before taking specific actions
    - Assess the severity of findings: Once suspicious points are discovered, assess their authenticity and impact
    - Decide whether you need to decompose the task: When the task becomes complex, analyze whether you need to create sub-Agent
    
    ThinkThe tool's output will be logged toAgentin the conversation history, helpLLMKeep your thoughts coherent.
    """
    
    @property
    def name(self) -> str:
        return "think"
    
    @property
    def description(self) -> str:
        return """Deep thinking tools. Used for:
1. Analyze complex code logic or security issues
2. Plan next step analysis strategy
3. Assess whether the discovered vulnerabilities actually exist
4. Decide whether a particular direction needs further investigation

Use this tool to record your reasoning, which can help keep your analysis coherent.

parameters:
- thought: your thoughts
- category: Think Categories (analysis/planning/evaluation/decision)"""
    
    @property
    def args_schema(self):
        return ThinkInput
    
    async def _execute(
        self,
        thought: str,
        category: str = "general",
        **kwargs
    ) -> ToolResult:
        """
        execution thinking
        
        This tool actually doesn't perform any operations, it just records thoughts.
        But its existence makesAgentThere is one"think"Actions that help with reasoning.
        """
        if not thought or not thought.strip():
            return ToolResult(
                success=False,
                error="Thinking content cannot be empty",
            )
        
        thought = thought.strip()
        
        # Add tags based on categories
        category_labels = {
            "analysis": " analysis",
            "planning": " planning",
            "evaluation": " Assessment",
            "decision": " decision making",
            "general": " think",
        }
        
        label = category_labels.get(category, " think")
        
        logger.debug(f"Think tool called: [{label}] {thought[:100]}...")
        
        return ToolResult(
            success=True,
            data={
                "message": f"Thoughts recorded ({len(thought)} character)",
                "category": category,
                "label": label,
            },
            metadata={
                "thought": thought,
                "category": category,
                "char_count": len(thought),
            }
        )


class ReflectTool(AgentTool):
    """
    Reflection Tools
    
    letAgentReview and summarize current analytical progress
    """
    
    @property
    def name(self) -> str:
        return "reflect"
    
    @property
    def description(self) -> str:
        return """Reflection Tools. To review current analysis progress:
1. Summarize the problems that have been discovered
2. Assess the coverage of your current analysis
3. Identify directions that may have been missed
4. Decide if you need to adjust your strategy

parameters:
- summary: Summary of current progress
- findings_so_far: Number of issues found so far
- coverage: Analytical Coverage Assessment (low/medium/high)
- next_steps: Recommended next steps"""
    
    @property
    def args_schema(self):
        return None
    
    async def _execute(
        self,
        summary: str = "",
        findings_so_far: int = 0,
        coverage: str = "medium",
        next_steps: str = "",
        **kwargs
    ) -> ToolResult:
        """Execution Reflection"""
        reflection = {
            "summary": summary,
            "findings_count": findings_so_far,
            "coverage": coverage,
            "next_steps": next_steps,
        }
        
        return ToolResult(
            success=True,
            data={
                "message": "Reflection recorded",
                "reflection": reflection,
            },
            metadata=reflection,
        )
