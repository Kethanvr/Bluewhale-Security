"""
Agent communication mechanism

Provided by:
- Message type definition
- Message queue management
- Agentmessage passing
"""

import logging
import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


class MessageType(str, Enum):
    """Message type"""
    QUERY = "query"              # Query message (request information)
    INSTRUCTION = "instruction"  # Command message (request to perform an action)
    INFORMATION = "information"  # Information messages (share findings or status)
    RESULT = "result"            # Result messages (task completion reports)
    ERROR = "error"              # error message


class MessagePriority(str, Enum):
    """Message priority"""
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    URGENT = "urgent"


@dataclass
class AgentMessage:
    """
    Agent news
    
    used forAgentMessage structure for communication between
    """
    id: str = field(default_factory=lambda: f"msg_{uuid.uuid4().hex[:8]}")
    from_agent: str = ""
    to_agent: str = ""
    content: str = ""
    message_type: MessageType = MessageType.INFORMATION
    priority: MessagePriority = MessagePriority.NORMAL
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    
    # Status
    delivered: bool = False
    read: bool = False
    
    # Additional data
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            "id": self.id,
            "from": self.from_agent,
            "to": self.to_agent,
            "content": self.content,
            "message_type": self.message_type.value if isinstance(self.message_type, MessageType) else self.message_type,
            "priority": self.priority.value if isinstance(self.priority, MessagePriority) else self.priority,
            "timestamp": self.timestamp,
            "delivered": self.delivered,
            "read": self.read,
            "metadata": self.metadata,
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "AgentMessage":
        """Create from dictionary"""
        return cls(
            id=data.get("id", f"msg_{uuid.uuid4().hex[:8]}"),
            from_agent=data.get("from", ""),
            to_agent=data.get("to", ""),
            content=data.get("content", ""),
            message_type=MessageType(data.get("message_type", "information")),
            priority=MessagePriority(data.get("priority", "normal")),
            timestamp=data.get("timestamp", datetime.now(timezone.utc).isoformat()),
            delivered=data.get("delivered", False),
            read=data.get("read", False),
            metadata=data.get("metadata", {}),
        )
    
    def to_xml(self) -> str:
        """Convert toXMLformat (forLLMunderstand)"""
        return f"""<inter_agent_message>
    <sender>
        <agent_id>{self.from_agent}</agent_id>
    </sender>
    <message_metadata>
        <type>{self.message_type.value if isinstance(self.message_type, MessageType) else self.message_type}</type>
        <priority>{self.priority.value if isinstance(self.priority, MessagePriority) else self.priority}</priority>
        <timestamp>{self.timestamp}</timestamp>
    </message_metadata>
    <content>
{self.content}
    </content>
</inter_agent_message>"""


class MessageBus:
    """
    message bus
    
    managementAgentmessage passing between
    """
    
    def __init__(self):
        self._queues: Dict[str, List[AgentMessage]] = {}
        self._message_history: List[AgentMessage] = []
    
    def create_queue(self, agent_id: str) -> None:
        """forAgentCreate message queue"""
        if agent_id not in self._queues:
            self._queues[agent_id] = []
            logger.debug(f"Created message queue for agent: {agent_id}")
    
    def delete_queue(self, agent_id: str) -> None:
        """DeleteAgentmessage queue"""
        if agent_id in self._queues:
            del self._queues[agent_id]
            logger.debug(f"Deleted message queue for agent: {agent_id}")
    
    def send_message(
        self,
        from_agent: str,
        to_agent: str,
        content: str,
        message_type: MessageType = MessageType.INFORMATION,
        priority: MessagePriority = MessagePriority.NORMAL,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> AgentMessage:
        """
        Send message
        
        Args:
            from_agent: senderAgent ID
            to_agent: receiverAgent ID
            content: Message content
            message_type: Message type
            priority: priority
            metadata: Additional data
            
        Returns:
            Sent message
        """
        message = AgentMessage(
            from_agent=from_agent,
            to_agent=to_agent,
            content=content,
            message_type=message_type,
            priority=priority,
            metadata=metadata or {},
        )
        
        # Make sure the target queue exists
        if to_agent not in self._queues:
            self.create_queue(to_agent)
        
        # add to queue
        self._queues[to_agent].append(message)
        message.delivered = True
        
        # record history
        self._message_history.append(message)
        
        logger.debug(f"Message sent from {from_agent} to {to_agent}: {content[:50]}...")
        return message
    
    def get_messages(
        self,
        agent_id: str,
        unread_only: bool = True,
        mark_as_read: bool = True,
    ) -> List[AgentMessage]:
        """
        getAgentnews
        
        Args:
            agent_id: Agent ID
            unread_only: Whether to get only unread messages
            mark_as_read: Whether to mark as read
            
        Returns:
            Message list
        """
        if agent_id not in self._queues:
            return []
        
        messages = self._queues[agent_id]
        
        if unread_only:
            messages = [m for m in messages if not m.read]
        
        if mark_as_read:
            for m in messages:
                m.read = True
        
        return messages
    
    def has_unread_messages(self, agent_id: str) -> bool:
        """Check if there are any unread messages"""
        if agent_id not in self._queues:
            return False
        return any(not m.read for m in self._queues[agent_id])
    
    def get_unread_count(self, agent_id: str) -> int:
        """Get the number of unread messages"""
        if agent_id not in self._queues:
            return 0
        return sum(1 for m in self._queues[agent_id] if not m.read)
    
    def send_user_message(
        self,
        to_agent: str,
        content: str,
        priority: MessagePriority = MessagePriority.HIGH,
    ) -> AgentMessage:
        """Send user messages toAgent"""
        return self.send_message(
            from_agent="user",
            to_agent=to_agent,
            content=content,
            message_type=MessageType.INSTRUCTION,
            priority=priority,
        )
    
    def send_completion_report(
        self,
        from_agent: str,
        to_agent: str,
        summary: str,
        findings: List[Dict[str, Any]],
        success: bool = True,
    ) -> AgentMessage:
        """Send task completion report"""
        content = f"""<agent_completion_report>
    <status>{"SUCCESS" if success else "FAILED"}</status>
    <summary>{summary}</summary>
    <findings_count>{len(findings)}</findings_count>
</agent_completion_report>"""
        
        return self.send_message(
            from_agent=from_agent,
            to_agent=to_agent,
            content=content,
            message_type=MessageType.RESULT,
            priority=MessagePriority.HIGH,
            metadata={
                "summary": summary,
                "findings": findings,
                "success": success,
            },
        )
    
    def clear_queue(self, agent_id: str) -> None:
        """ClearAgentmessage queue"""
        if agent_id in self._queues:
            self._queues[agent_id] = []
    
    def clear_all(self) -> None:
        """Clear all messages"""
        self._queues.clear()
        self._message_history.clear()
    
    def get_message_history(
        self,
        agent_id: Optional[str] = None,
        limit: int = 100,
    ) -> List[AgentMessage]:
        """Get message history"""
        history = self._message_history
        
        if agent_id:
            history = [
                m for m in history
                if m.from_agent == agent_id or m.to_agent == agent_id
            ]
        
        return history[-limit:]


# Global message bus instance
message_bus = MessageBus()
