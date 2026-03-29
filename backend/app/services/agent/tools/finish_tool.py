"""
Scan completion tool

for mainAgentEnd the security audit task and ensure that all sub-AgentCompleted.
"""

import logging
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field

from .base import AgentTool, ToolResult
from ..core.registry import agent_registry

logger = logging.getLogger(__name__)


class FinishScanInput(BaseModel):
    """Scan completed input parameters"""
    content: str = Field(
        ..., 
        description="Final scan report content, including a summary of all discovered vulnerabilities"
    )
    success: bool = Field(
        default=True, 
        description="Did the scan complete successfully?"
    )


class FinishScanTool(AgentTool):
    """
    Scan completion tool
    
    only rootAgent(LordAgent) to use this tool to officially end the security audit task.
    
    Use preconditions:
    1. All childrenAgentmust have been completed (completed, failed, or stopped status)
    2. Final report content must be provided
    
    Use constraints:
    - sonAgentMust use agent_finish Tools
    - rootAgentThis tool is required
    """
    
    def __init__(self, agent_id: str, agent_state=None, tracer=None):
        super().__init__()
        self.agent_id = agent_id
        self.agent_state = agent_state
        self.tracer = tracer
    
    @property
    def name(self) -> str:
        return "finish_scan"
    
    @property
    def description(self) -> str:
        return """Complete the entire security scan and generate a final report.

only rootAgent(Main arrangerAgent) to use this tool.

Conditions of use:
1. All childrenAgentmust have been completed
2. A complete summary of the scan must be provided

parameters:
- content: The final scan report content includes:
  - Scan overview
  - List of discovered vulnerabilities
  - risk assessment
  - Repair suggestions
- success: Did the scan complete successfully?

Don't use this tool:
- if you are a childAgent(please use agent_finish)
- If there is still a childAgentRunning"""
    
    @property
    def args_schema(self):
        return FinishScanInput
    
    async def _execute(
        self,
        content: str,
        success: bool = True,
        **kwargs
    ) -> ToolResult:
        """Execution scan completed"""
        
        # Verify if it is rootAgent
        validation_error = self._validate_root_agent()
        if validation_error:
            return validation_error
        
        # Verify content
        if not content or not content.strip():
            return ToolResult(success=False, error=")")
        
        # Check if there is an active subAgent
        active_check = self._check_active_agents()
        if active_check:
            return active_check
        
        # update status
        final_result = {
            "scan_completed": True,
            "content": content.strip(),
            "success": success,
            "completed_at": datetime.now(timezone.utc).isoformat(),
        }
        
        # Collect all findings
        all_findings = self._collect_all_findings()
        final_result["total_findings"] = len(all_findings)
        final_result["findings_summary"] = self._summarize_findings(all_findings)
        
        # updateAgentStatus
        if self.agent_state:
            self.agent_state.set_completed(final_result)
        
        agent_registry.update_agent_status(
            self.agent_id,
            "completed" if success else "failed",
            final_result,
        )
        
        # Save to tracker
        if self.tracer:
            try:
                self.tracer.set_final_scan_result(
                    content=content.strip(),
                    success=success,
                )
            except Exception as e:
                logger.warning(f"Failed to update tracer: {e}")
        
        # Get statistics
        stats = agent_registry.get_statistics()
        
        return ToolResult(
            success=True,
            data={
                "scan_completed": True,
                "message": "Scan completed successfully" if success else "Scan completed with errors",
                "report_length": len(content),
                "total_findings": len(all_findings),
                "agent_statistics": stats,
            },
            metadata=final_result,
        )
    
    def _validate_root_agent(self) -> Optional[ToolResult]:
        """Verify if it is rootAgent"""
        # Check if there is a parentAgent
        parent_id = agent_registry.get_parent(self.agent_id)
        
        if parent_id is not None:
            return ToolResult(
                success=False,
                error="This tool can only be used by rootAgentUse. sonAgentPlease use agent_finish Tools."
            )
        
        # Check if it is a registered rootAgent
        root_id = agent_registry.get_root_agent_id()
        if root_id and root_id != self.agent_id:
            return ToolResult(
                success=False,
                error=f"currentAgentnot rootAgent. rootAgent ID: {root_id}"
            )
        
        return None
    
    def _check_active_agents(self) -> Optional[ToolResult]:
        """Check if there is an active subAgent"""
        try:
            tree = agent_registry.get_agent_tree()
            
            running_agents = []
            waiting_agents = []
            stopping_agents = []
            
            for agent_id, node in tree["nodes"].items():
                # skip currentAgent
                if agent_id == self.agent_id:
                    continue
                
                status = node.get("status", "")
                
                if status == "running":
                    running_agents.append({
                        "id": agent_id,
                        "name": node.get("name", "Unknown"),
                        "task": node.get("task", "No task description")[:80],
                    })
                elif status == "waiting":
                    waiting_agents.append({
                        "id": agent_id,
                        "name": node.get("name", "Unknown"),
                    })
                elif status == "stopping":
                    stopping_agents.append({
                        "id": agent_id,
                        "name": node.get("name", "Unknown"),
                    })
            
            if running_agents or stopping_agents:
                message_parts = ["Unable to complete scan, there are active sub-Agent:"]
                
                if running_agents:
                    message_parts.append("\n\nRunningAgent:")
                    for agent in running_agents:
                        message_parts.append(
                            f"  - {agent['name']} ({agent['id']}): {agent['task']}"
                        )
                
                if stopping_agents:
                    message_parts.append("\n\nStoppingAgent:")
                    for agent in stopping_agents:
                        message_parts.append(f"  - {agent['name']} ({agent['id']})")
                
                message_parts.extend([
                    "\n\nRecommended Action:",
                    "1. Use wait_for_message waiting for allAgentComplete",
                    "2. Use view_agent_graph ViewAgentStatus",
                    "3. If emergency termination is required, send a message requestingAgentComplete",
                ])
                
                return ToolResult(
                    success=False,
                    error="\n".join(message_parts),
                    metadata={
                        "running_count": len(running_agents),
                        "stopping_count": len(stopping_agents),
                        "waiting_count": len(waiting_agents),
                    }
                )
            
            return None
            
        except Exception as e:
            logger.warning(f"Failed to check active agents: {e}")
            return None
    
    def _collect_all_findings(self) -> List[Dict[str, Any]]:
        """collect all subAgentdiscovery"""
        all_findings = []
        
        try:
            tree = agent_registry.get_agent_tree()
            
            for agent_id, node in tree["nodes"].items():
                result = node.get("result")
                if not result:
                    continue
                
                # fromresultextracted fromfindings
                if isinstance(result, dict):
                    findings = result.get("findings", [])
                    if isinstance(findings, list):
                        for finding in findings:
                            if isinstance(finding, dict):
                                finding["discovered_by"] = {
                                    "agent_id": agent_id,
                                    "agent_name": node.get("name", "Unknown"),
                                }
                                all_findings.append(finding)
                            elif isinstance(finding, str):
                                all_findings.append({
                                    "description": finding,
                                    "discovered_by": {
                                        "agent_id": agent_id,
                                        "agent_name": node.get("name", "Unknown"),
                                    }
                                })
        except Exception as e:
            logger.warning(f"Failed to collect findings: {e}")
        
        return all_findings
    
    def _summarize_findings(self, findings: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Generate discovery summary"""
        severity_counts = {
            "critical": 0,
            "high": 0,
            "medium": 0,
            "low": 0,
            "info": 0,
        }
        
        type_counts = {}
        
        for finding in findings:
            # statistical severity
            severity = finding.get("severity", "medium").lower()
            if severity in severity_counts:
                severity_counts[severity] += 1
            
            # Statistics type
            vuln_type = finding.get("vulnerability_type", finding.get("type", "unknown"))
            type_counts[vuln_type] = type_counts.get(vuln_type, 0) + 1
        
        return {
            "total": len(findings),
            "by_severity": severity_counts,
            "by_type": type_counts,
        }
