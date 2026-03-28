"""
Tool calls stream processor
Show the input, execution process and output of tool calls
"""

import asyncio
import time
import logging
from typing import Any, Dict, Optional, AsyncGenerator, List, Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum

logger = logging.getLogger(__name__)


class ToolCallState(str, Enum):
    """Tool call status"""
    PENDING = "pending"       # Waiting for execution
    RUNNING = "running"       # Executing
    SUCCESS = "success"       # success
    ERROR = "error"          # Error
    TIMEOUT = "timeout"      # timeout


@dataclass
class ToolCallEvent:
    """Tool call event"""
    tool_name: str
    state: ToolCallState
    
    # Input and output
    input_params: Dict[str, Any] = field(default_factory=dict)
    output_data: Optional[Any] = None
    error_message: Optional[str] = None
    
    # time
    start_time: Optional[float] = None
    end_time: Optional[float] = None
    duration_ms: int = 0
    
    # Metadata
    call_id: Optional[str] = None
    sequence: int = 0
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            "tool_name": self.tool_name,
            "state": self.state.value,
            "input_params": self._truncate(self.input_params),
            "output_data": self._truncate(self.output_data),
            "error_message": self.error_message,
            "duration_ms": self.duration_ms,
            "call_id": self.call_id,
            "sequence": self.sequence,
            "timestamp": self.timestamp,
        }
    
    def _truncate(self, data: Any, max_length: int = 500) -> Any:
        """Truncate data"""
        if data is None:
            return None
        if isinstance(data, str):
            return data[:max_length] + "..." if len(data) > max_length else data
        elif isinstance(data, dict):
            return {k: self._truncate(v, max_length // 2) for k, v in list(data.items())[:20]}
        elif isinstance(data, list):
            max_items = min(20, len(data))
            return [self._truncate(item, max_length // max_items) for item in data[:max_items]]
        else:
            s = str(data)
            return s[:max_length] + "..." if len(s) > max_length else s


class ToolStreamHandler:
    """
    Tool calls stream processor
    
    Function:
    1. Track tool call status
    2. Record input parameters
    3. Streaming output execution process
    4. Log output and execution time
    """
    
    def __init__(
        self,
        on_event: Optional[Callable[[ToolCallEvent], None]] = None,
    ):
        self.on_event = on_event
        self._sequence = 0
        self._active_calls: Dict[str, ToolCallEvent] = {}
        self._history: List[ToolCallEvent] = []
    
    def _next_sequence(self) -> int:
        """Get next serial number"""
        self._sequence += 1
        return self._sequence
    
    def _generate_call_id(self) -> str:
        """generate call ID"""
        import uuid
        return str(uuid.uuid4())[:8]
    
    async def emit_tool_start(
        self,
        tool_name: str,
        input_params: Dict[str, Any],
        call_id: Optional[str] = None,
    ) -> ToolCallEvent:
        """
        Launch tool start event
        
        Args:
            tool_name: Tool name
            input_params: input parameters
            call_id: call ID
            
        Returns:
            Tool call event
        """
        call_id = call_id or self._generate_call_id()
        
        event = ToolCallEvent(
            tool_name=tool_name,
            state=ToolCallState.RUNNING,
            input_params=input_params,
            start_time=time.time(),
            call_id=call_id,
            sequence=self._next_sequence(),
        )
        
        self._active_calls[call_id] = event
        
        if self.on_event:
            self.on_event(event)
        
        return event
    
    async def emit_tool_end(
        self,
        call_id: str,
        output_data: Any,
        is_error: bool = False,
        error_message: Optional[str] = None,
    ) -> ToolCallEvent:
        """
        Launch tool end event
        
        Args:
            call_id: call ID
            output_data: Output data
            is_error: Is it wrong?
            error_message: error message
            
        Returns:
            Tool call event
        """
        if call_id not in self._active_calls:
            logger.warning(f"Unknown tool call: {call_id}")
            return None
        
        event = self._active_calls[call_id]
        event.end_time = time.time()
        event.duration_ms = int((event.end_time - event.start_time) * 1000) if event.start_time else 0
        event.output_data = output_data
        event.sequence = self._next_sequence()
        
        if is_error:
            event.state = ToolCallState.ERROR
            event.error_message = error_message or str(output_data)
        else:
            event.state = ToolCallState.SUCCESS
        
        # Move to history
        del self._active_calls[call_id]
        self._history.append(event)
        
        if self.on_event:
            self.on_event(event)
        
        return event
    
    async def emit_tool_timeout(self, call_id: str, timeout_seconds: int) -> ToolCallEvent:
        """Launch tool timeout event"""
        if call_id not in self._active_calls:
            return None
        
        event = self._active_calls[call_id]
        event.end_time = time.time()
        event.duration_ms = int((event.end_time - event.start_time) * 1000) if event.start_time else 0
        event.state = ToolCallState.TIMEOUT
        event.error_message = f"Tool execution timed out after {timeout_seconds}s"
        event.sequence = self._next_sequence()
        
        del self._active_calls[call_id]
        self._history.append(event)
        
        if self.on_event:
            self.on_event(event)
        
        return event
    
    def wrap_tool(
        self,
        tool_func: Callable,
        tool_name: str,
        timeout: Optional[int] = None,
    ) -> Callable:
        """
        Wrap tool functions for automatic tracking
        
        Args:
            tool_func: Utility function
            tool_name: Tool name
            timeout: Timeout (seconds)
            
        Returns:
            Wrapped function
        """
        async def wrapped(*args, **kwargs):
            call_id = self._generate_call_id()
            
            # launch start event
            await self.emit_tool_start(
                tool_name=tool_name,
                input_params={"args": args, "kwargs": kwargs},
                call_id=call_id,
            )
            
            try:
                # Execution tool
                if asyncio.iscoroutinefunction(tool_func):
                    if timeout:
                        result = await asyncio.wait_for(
                            tool_func(*args, **kwargs),
                            timeout=timeout,
                        )
                    else:
                        result = await tool_func(*args, **kwargs)
                else:
                    if timeout:
                        result = await asyncio.wait_for(
                            asyncio.to_thread(tool_func, *args, **kwargs),
                            timeout=timeout,
                        )
                    else:
                        result = tool_func(*args, **kwargs)
                
                # launch end event
                await self.emit_tool_end(call_id, result)
                
                return result
                
            except asyncio.TimeoutError:
                await self.emit_tool_timeout(call_id, timeout or 0)
                raise
                
            except Exception as e:
                await self.emit_tool_end(call_id, None, is_error=True, error_message=str(e))
                raise
        
        return wrapped
    
    def get_active_calls(self) -> List[ToolCallEvent]:
        """Get active calls"""
        return list(self._active_calls.values())
    
    def get_history(self, limit: int = 100) -> List[ToolCallEvent]:
        """Get history"""
        return self._history[-limit:]
    
    def get_stats(self) -> Dict[str, Any]:
        """Get statistics"""
        total_calls = len(self._history)
        success_calls = sum(1 for e in self._history if e.state == ToolCallState.SUCCESS)
        error_calls = sum(1 for e in self._history if e.state == ToolCallState.ERROR)
        timeout_calls = sum(1 for e in self._history if e.state == ToolCallState.TIMEOUT)
        
        total_duration = sum(e.duration_ms for e in self._history)
        avg_duration = total_duration / total_calls if total_calls > 0 else 0
        
        # Statistics by tool
        tool_stats = {}
        for event in self._history:
            if event.tool_name not in tool_stats:
                tool_stats[event.tool_name] = {
                    "calls": 0,
                    "success": 0,
                    "errors": 0,
                    "total_duration_ms": 0,
                }
            tool_stats[event.tool_name]["calls"] += 1
            if event.state == ToolCallState.SUCCESS:
                tool_stats[event.tool_name]["success"] += 1
            elif event.state in [ToolCallState.ERROR, ToolCallState.TIMEOUT]:
                tool_stats[event.tool_name]["errors"] += 1
            tool_stats[event.tool_name]["total_duration_ms"] += event.duration_ms
        
        return {
            "total_calls": total_calls,
            "success_calls": success_calls,
            "error_calls": error_calls,
            "timeout_calls": timeout_calls,
            "success_rate": success_calls / total_calls if total_calls > 0 else 0,
            "total_duration_ms": total_duration,
            "avg_duration_ms": round(avg_duration, 2),
            "active_calls": len(self._active_calls),
            "by_tool": tool_stats,
        }
    
    def clear(self):
        """clear record"""
        self._active_calls.clear()
        self._history.clear()
        self._sequence = 0

