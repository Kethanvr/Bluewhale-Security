"""
Memory Compressor - Conversation History Compressor

When the conversation history becomes very long, automatic compression is performed to maintain semantic integrity while reducingTokenconsumption.

Compression strategy:
1. Keep all system messages
2. keep the most recentNmessages
3. Digest compression of older messages
4. Preserve critical information (findings, decision points, errors)
"""

import logging
from typing import Any, Dict, List, Optional

from .tokenizer import TokenEstimator

logger = logging.getLogger(__name__)


# Configuration constants
MAX_TOTAL_TOKENS = 100_000  # Maximum totaltokennumber
MIN_RECENT_MESSAGES = 15    # Minimum number of recent messages to keep
COMPRESSION_THRESHOLD = 0.9  # The threshold that triggers compression (90%)


def estimate_tokens(text: str, model: str = "gpt-4") -> int:
    """
    Estimated texttokenQuantity

    UseTokenEstimatorMake an accurate count (tiktoken) or improved heuristic estimation.

    Args:
        text: text to estimate
        model: Model name

    Returns:
        TokenQuantity
    """
    return TokenEstimator.count_tokens(text, model)


def get_message_tokens(msg: Dict[str, Any]) -> int:
    """Get a single messagetokennumber"""
    content = msg.get("content", "")
    
    if isinstance(content, str):
        return estimate_tokens(content)
    
    if isinstance(content, list):
        total = 0
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                total += estimate_tokens(item.get("text", ""))
        return total
    
    return 0


def extract_message_text(msg: Dict[str, Any]) -> str:
    """Extract message text content"""
    content = msg.get("content", "")
    
    if isinstance(content, str):
        return content
    
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict):
                if item.get("type") == "text":
                    parts.append(item.get("text", ""))
                elif item.get("type") == "image_url":
                    parts.append("[IMAGE]")
        return " ".join(parts)
    
    return str(content)


class MemoryCompressor:
    """
    Conversation History Compressor
    
    When the conversation history exceedstokenWhen limiting, automatically compress older messages,
    All while preserving critical security audit context.
    """
    
    def __init__(
        self,
        max_total_tokens: int = MAX_TOTAL_TOKENS,
        min_recent_messages: int = MIN_RECENT_MESSAGES,
        llm_service=None,
    ):
        """
        Initialize compressor
        
        Args:
            max_total_tokens: Maximum totaltokennumber
            min_recent_messages: Minimum number of recent messages to keep
            llm_service: LLMService (used to generate summaries, optional)
        """
        self.max_total_tokens = max_total_tokens
        self.min_recent_messages = min_recent_messages
        self.llm_service = llm_service
    
    def compress_history(
        self,
        messages: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """
        Compress conversation history
        
        Strategy:
        1. Keep all system messages
        2. keep the most recentNmessages
        3. Digest compression of older messages
        4. Keep key information
        
        Args:
            messages: Original message list
            
        Returns:
            Compressed message list
        """
        if not messages:
            return messages
        
        # Separate system messages and ordinary messages
        system_msgs = []
        regular_msgs = []
        
        for msg in messages:
            if msg.get("role") == "system":
                system_msgs.append(msg)
            else:
                regular_msgs.append(msg)
        
        # Calculate the current totaltokennumber
        total_tokens = sum(get_message_tokens(msg) for msg in messages)
        
        # If threshold is not exceeded, no compression is required
        if total_tokens <= self.max_total_tokens * COMPRESSION_THRESHOLD:
            return messages
        
        logger.info(f"Compressing conversation history: {total_tokens} tokens -> target: {int(self.max_total_tokens * 0.7)}")
        
        # Separate recent and older messages
        recent_msgs = regular_msgs[-self.min_recent_messages:]
        old_msgs = regular_msgs[:-self.min_recent_messages] if len(regular_msgs) > self.min_recent_messages else []
        
        if not old_msgs:
            return messages
        
        # Compress older messages
        compressed = self._compress_messages(old_msgs)
        
        # Regroup
        result = system_msgs + compressed + recent_msgs
        
        new_total = sum(get_message_tokens(msg) for msg in result)
        logger.info(f"Compression complete: {total_tokens} -> {new_total} tokens ({100 - new_total * 100 // total_tokens}% reduction)")
        
        return result
    
    def _compress_messages(
        self,
        messages: List[Dict[str, Any]],
        chunk_size: int = 10,
    ) -> List[Dict[str, Any]]:
        """
        Compressed message list
        
        Args:
            messages: message to compress
            chunk_size: Number of messages compressed per time
            
        Returns:
            Compressed message list
        """
        if not messages:
            return []
        
        compressed = []
        
        # presschunkPacket compression
        for i in range(0, len(messages), chunk_size):
            chunk = messages[i:i + chunk_size]
            summary = self._summarize_chunk(chunk)
            if summary:
                compressed.append(summary)
        
        return compressed
    
    def _summarize_chunk(self, messages: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """
        Digest a set of messages
        
        Args:
            messages: Message to be summarized
            
        Returns:
            summary message
        """
        if not messages:
            return None
        
        # Extract key information
        key_info = self._extract_key_info(messages)
        
        # Build summary
        summary_parts = []
        
        if key_info["findings"]:
            summary_parts.append(f"discover: {', '.join(key_info['findings'][:5])}")
        
        if key_info["tools_used"]:
            summary_parts.append(f"Use tools: {', '.join(key_info['tools_used'][:5])}")
        
        if key_info["decisions"]:
            summary_parts.append(f"decision making: {', '.join(key_info['decisions'][:3])}")
        
        if key_info["errors"]:
            summary_parts.append(f"Error: {', '.join(key_info['errors'][:2])}")
        
        if not summary_parts:
            # If no key information is extracted, a simple summary is generated
            summary_parts.append(f"[Compressed {len(messages)} historical messages]")
        
        summary_text = " | ".join(summary_parts)
        
        return {
            "role": "assistant",
            "content": f"<context_summary message_count='{len(messages)}'>{summary_text}</context_summary>",
        }
    
    def _extract_key_info(self, messages: List[Dict[str, Any]]) -> Dict[str, List[str]]:
        """
        Extract key information from messages
        
        Args:
            messages: Message list
            
        Returns:
            Key information dictionary
        """
        import re
        
        key_info = {
            "findings": [],
            "tools_used": [],
            "decisions": [],
            "errors": [],
            "files_analyzed": [],
        }
        
        for msg in messages:
            text = extract_message_text(msg).lower()
            
            # Extract discovered vulnerability types
            vuln_patterns = {
                "sql": "SQLInject",
                "xss": "XSS",
                "ssrf": "SSRF",
                "idor": "IDOR",
                "auth": "Authentication issues",
                "injection": "injection vulnerability",
                "traversal": "path traversal",
                "deserialization": "Deserialization",
                "hardcoded": "Hardcoded credentials",
                "secret": "Key leak",
            }
            
            for pattern, label in vuln_patterns.items():
                if pattern in text and ("discover" in text or "loopholes" in text or "finding" in text or "vulnerability" in text):
                    if label not in key_info["findings"]:
                        key_info["findings"].append(label)
            
            # Extraction tool usage
            tool_match = re.search(r'action:\s*(\w+)', text, re.IGNORECASE)
            if tool_match:
                tool = tool_match.group(1)
                if tool not in key_info["tools_used"]:
                    key_info["tools_used"].append(tool)
            
            # Extract files for analysis
            file_patterns = [
                r'read file[::]\s*([^\s\n]+)',
                r'Analyze files[::]\s*([^\s\n]+)',
                r'file[_\s]?path[::]\s*["\']?([^\s\n"\']+)',
                r'\.py|\.js|\.ts|\.java|\.go|\.php',
            ]
            for pattern in file_patterns[:3]:
                matches = re.findall(pattern, text)
                for match in matches:
                    if match not in key_info["files_analyzed"]:
                        key_info["files_analyzed"].append(match)
            
            # Extract decisions
            if any(kw in text for kw in ["decide", "decision making", "decision", "Choose", "adopt"]):
                # Try to extract decision content
                decision_match = re.search(r'(decide|decision making|decision)[::\s]*([^\n..]{10,50})', text)
                if decision_match:
                    key_info["decisions"].append(decision_match.group(2)[:50])
                else:
                    key_info["decisions"].append("make decisions")
            
            # Extraction error
            if any(kw in text for kw in ["Error", "failed", "error", "failed", "exception"]):
                error_match = re.search(r'(Error|error|failed)[::\s]*([^\n]{10,50})', text, re.IGNORECASE)
                if error_match:
                    key_info["errors"].append(error_match.group(2)[:50])
                else:
                    key_info["errors"].append("Encountered an error")
        
        # Remove duplicates and limit quantity
        for key in key_info:
            key_info[key] = list(set(key_info[key]))[:5]
        
        return key_info
    
    def should_compress(self, messages: List[Dict[str, Any]]) -> bool:
        """
        Check if compression is required
        
        Args:
            messages: Message list
            
        Returns:
            Whether compression is required
        """
        total_tokens = sum(get_message_tokens(msg) for msg in messages)
        return total_tokens > self.max_total_tokens * COMPRESSION_THRESHOLD


# Convenience function
def compress_conversation(
    messages: List[Dict[str, Any]],
    max_tokens: int = MAX_TOTAL_TOKENS,
) -> List[Dict[str, Any]]:
    """
    Convenience function for compressing conversation history
    
    Args:
        messages: Message list
        max_tokens: maximumtokennumber
        
    Returns:
        Compressed message list
    """
    compressor = MemoryCompressor(max_total_tokens=max_tokens)
    return compressor.compress_history(messages)
