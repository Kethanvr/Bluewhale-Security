"""
Agent Graph Management module

provide the big pictureAgentThe graph management function is designed with reference to industry best practices:
- DynamicAgenttree structure
- AgentStatus management
- AgentControl (stop, message, etc.)
- Statistics and monitoring
"""

import logging
import threading
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from .registry import agent_registry
from .message import message_bus, MessageType, MessagePriority

logger = logging.getLogger(__name__)


class AgentGraphController:
    """
    Agent graph controller
    
    Provide forAgentAdvanced tree control operations
    """
    
    def __init__(self):
        self._lock = threading.RLock()
    
    # ============ Agent control ============
    
    def stop_agent(self, agent_id: str) -> Dict[str, Any]:
        """
        Stop specifyingAgent
        
        Args:
            agent_id: Agent ID
            
        Returns:
            Operation result
        """
        with self._lock:
            node = agent_registry.get_agent_node(agent_id)
            if not node:
                return {
                    "success": False,
                    "error": f"Agent '{agent_id}' not found",
                }
            
            # check status
            status = node.get("status", "")
            if status in ["completed", "failed", "stopped"]:
                return {
                    "success": True,
                    "message": f"Agent '{node['name']}' Already {status} Status",
                    "previous_status": status,
                }
            
            # getAgentstate object
            agent_state = agent_registry.get_agent_state(agent_id)
            if agent_state:
                agent_state.request_stop()
            
            # getAgentExample
            agent_instance = agent_registry.get_agent(agent_id)
            if agent_instance:
                if hasattr(agent_instance, "cancel"):
                    agent_instance.cancel()
                if hasattr(agent_instance, "_cancelled"):
                    agent_instance._cancelled = True
            
            # update status
            agent_registry.update_agent_status(agent_id, "stopping")
            
            logger.info(f"Stop request sent to agent: {node['name']} ({agent_id})")
            
            return {
                "success": True,
                "message": f"Already sent to Agent '{node['name']}' Send a stop request",
                "agent_id": agent_id,
                "agent_name": node["name"],
                "note": "Agentwill stop after the current iteration completes",
            }
    
    def stop_all_agents(self, exclude_root: bool = True) -> Dict[str, Any]:
        """
        stop allAgent
        
        Args:
            exclude_root: Whether to exclude rootAgent
            
        Returns:
            Operation result
        """
        tree = agent_registry.get_agent_tree()
        root_id = tree.get("root_agent_id")
        
        stopped = []
        failed = []
        
        for agent_id, node in tree["nodes"].items():
            if exclude_root and agent_id == root_id:
                continue
            
            if node.get("status") in ["completed", "failed", "stopped"]:
                continue
            
            result = self.stop_agent(agent_id)
            if result.get("success"):
                stopped.append(agent_id)
            else:
                failed.append({"id": agent_id, "error": result.get("error")})
        
        return {
            "success": len(failed) == 0,
            "stopped_count": len(stopped),
            "failed_count": len(failed),
            "stopped": stopped,
            "failed": failed,
        }
    
    def send_message_to_agent(
        self,
        from_agent: str,
        target_agent_id: str,
        message: str,
        message_type: str = "information",
        priority: str = "normal",
    ) -> Dict[str, Any]:
        """
        to specifyAgentSend message
        
        Args:
            from_agent: senderAgent ID(or "user")
            target_agent_id: targetAgent ID
            message: Message content
            message_type: Message type
            priority: priority
            
        Returns:
            Operation result
        """
        node = agent_registry.get_agent_node(target_agent_id)
        if not node:
            return {
                "success": False,
                "error": f"Target agent '{target_agent_id}' not found",
            }
        
        # conversion type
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
            from_agent=from_agent,
            to_agent=target_agent_id,
            content=message,
            message_type=msg_type,
            priority=msg_priority,
        )
        
        return {
            "success": True,
            "message_id": sent_message.id,
            "message": f"Message has been sent to '{node['name']}'",
            "target_agent": {
                "id": target_agent_id,
                "name": node["name"],
                "status": node["status"],
            },
        }
    
    def send_user_message(
        self,
        target_agent_id: str,
        message: str,
    ) -> Dict[str, Any]:
        """
        Send user messages toAgent
        
        Args:
            target_agent_id: targetAgent ID
            message: Message content
            
        Returns:
            Operation result
        """
        return self.send_message_to_agent(
            from_agent="user",
            target_agent_id=target_agent_id,
            message=message,
            message_type="instruction",
            priority="high",
        )
    
    # ============ Status query ============
    
    def get_agent_graph(self, current_agent_id: Optional[str] = None) -> Dict[str, Any]:
        """
        getAgentgraph structure
        
        Args:
            current_agent_id: currentAgent ID(for identification)
            
        Returns:
            Agentgraph information
        """
        tree = agent_registry.get_agent_tree()
        stats = agent_registry.get_statistics()
        
        # Build a tree view
        tree_view = self._build_tree_view(tree, current_agent_id)
        
        return {
            "graph_structure": tree_view,
            "summary": stats,
            "nodes": tree["nodes"],
            "edges": tree["edges"],
            "root_agent_id": tree.get("root_agent_id"),
        }
    
    def _build_tree_view(
        self,
        tree: Dict[str, Any],
        current_agent_id: Optional[str] = None,
    ) -> str:
        """Build tree view text"""
        lines = ["=== AGENT GRAPH STRUCTURE ==="]
        
        root_id = tree.get("root_agent_id")
        if not root_id or root_id not in tree["nodes"]:
            return "No agents in the graph"
        
        def _build_node(agent_id: str, depth: int = 0) -> None:
            node = tree["nodes"].get(agent_id)
            if not node:
                return
            
            indent = "  " * depth
            
            # status flag
            status_emoji = {
                "running": "",
                "waiting": "",
                "completed": "",
                "failed": "",
                "stopped": "",
                "stopping": "",
                "created": "",
            }.get(node.get("status", ""), "")
            
            # currentAgentmark
            you_marker = "  current" if agent_id == current_agent_id else ""
            
            lines.append(f"{indent}{status_emoji} {node['name']} ({agent_id}){you_marker}")
            lines.append(f"{indent}   Task: {node.get('task', 'N/A')[:60]}...")
            lines.append(f"{indent}   Status: {node.get('status', 'unknown')}")
            
            if node.get("knowledge_modules"):
                lines.append(f"{indent}   Modules: {', '.join(node['knowledge_modules'])}")
            
            # recursive handlerAgent
            children = node.get("children", [])
            for child_id in children:
                _build_node(child_id, depth + 1)
        
        _build_node(root_id)
        return "\n".join(lines)
    
    def get_agent_status_summary(self) -> Dict[str, Any]:
        """getAgentstatus summary"""
        stats = agent_registry.get_statistics()
        tree = agent_registry.get_agent_tree()
        
        # Detailed status list
        agents_by_status = {
            "running": [],
            "waiting": [],
            "completed": [],
            "failed": [],
            "stopped": [],
        }
        
        for agent_id, node in tree["nodes"].items():
            status = node.get("status", "unknown")
            if status in agents_by_status:
                agents_by_status[status].append({
                    "id": agent_id,
                    "name": node.get("name"),
                    "task": node.get("task", "")[:50],
                })
        
        return {
            "summary": stats,
            "agents_by_status": agents_by_status,
            "has_active_agents": stats.get("running", 0) > 0 or stats.get("waiting", 0) > 0,
        }
    
    def check_active_agents(self, exclude_agent_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Check if there are activeAgent
        
        Args:
            exclude_agent_id: to be excludedAgent ID
            
        Returns:
            activeAgentinformation
        """
        tree = agent_registry.get_agent_tree()
        
        running = []
        waiting = []
        stopping = []
        
        for agent_id, node in tree["nodes"].items():
            if agent_id == exclude_agent_id:
                continue
            
            status = node.get("status", "")
            agent_info = {
                "id": agent_id,
                "name": node.get("name", "Unknown"),
                "task": node.get("task", "")[:60],
            }
            
            if status == "running":
                running.append(agent_info)
            elif status == "waiting":
                waiting.append(agent_info)
            elif status == "stopping":
                stopping.append(agent_info)
        
        has_active = len(running) > 0 or len(stopping) > 0
        
        return {
            "has_active_agents": has_active,
            "running_count": len(running),
            "waiting_count": len(waiting),
            "stopping_count": len(stopping),
            "running": running,
            "waiting": waiting,
            "stopping": stopping,
        }
    
    # ============ Result collection ============
    
    def collect_all_findings(self) -> List[Dict[str, Any]]:
        """collect allAgentdiscovery"""
        tree = agent_registry.get_agent_tree()
        all_findings = []
        
        for agent_id, node in tree["nodes"].items():
            result = node.get("result")
            if not result or not isinstance(result, dict):
                continue
            
            findings = result.get("findings", [])
            if not isinstance(findings, list):
                continue
            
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
        
        return all_findings
    
    def get_findings_summary(self) -> Dict[str, Any]:
        """Get a summary of findings"""
        findings = self.collect_all_findings()
        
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
            vuln_type = finding.get("vulnerability_type", finding.get("type", "other"))
            type_counts[vuln_type] = type_counts.get(vuln_type, 0) + 1
        
        return {
            "total": len(findings),
            "by_severity": severity_counts,
            "by_type": type_counts,
            "findings": findings,
        }
    
    # ============ clean up ============
    
    def cleanup(self) -> None:
        """clean allAgentand news"""
        agent_registry.clear()
        message_bus.clear_all()
        logger.info("Agent graph cleaned up")
    
    def cleanup_finished_agents(self) -> int:
        """Clean up completedAgentExample"""
        return agent_registry.cleanup_finished_agents()


# Global controller instance
agent_graph_controller = AgentGraphController()


# ============ Convenience function ============

def stop_agent(agent_id: str) -> Dict[str, Any]:
    """Stop specifyingAgent"""
    return agent_graph_controller.stop_agent(agent_id)


def stop_all_agents(exclude_root: bool = True) -> Dict[str, Any]:
    """stop allAgent"""
    return agent_graph_controller.stop_all_agents(exclude_root)


def send_user_message(target_agent_id: str, message: str) -> Dict[str, Any]:
    """Send user message"""
    return agent_graph_controller.send_user_message(target_agent_id, message)


def get_agent_graph(current_agent_id: Optional[str] = None) -> Dict[str, Any]:
    """getAgentFigure"""
    return agent_graph_controller.get_agent_graph(current_agent_id)


def check_active_agents(exclude_agent_id: Optional[str] = None) -> Dict[str, Any]:
    """Check activeAgent"""
    return agent_graph_controller.check_active_agents(exclude_agent_id)


def collect_all_findings() -> List[Dict[str, Any]]:
    """Collect all findings"""
    return agent_graph_controller.collect_all_findings()


def cleanup_graph() -> None:
    """clean upAgentFigure"""
    agent_graph_controller.cleanup()


__all__ = [
    "AgentGraphController",
    "agent_graph_controller",
    "stop_agent",
    "stop_all_agents",
    "send_user_message",
    "get_agent_graph",
    "check_active_agents",
    "collect_all_findings",
    "cleanup_graph",
]
