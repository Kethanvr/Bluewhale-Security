"""
Basic definition of knowledge module

Define data structures and categories of knowledge documents
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class KnowledgeCategory(Enum):
    """knowledge category"""
    VULNERABILITY = "vulnerability"      # Vulnerability type
    FRAMEWORK = "framework"              # Frame safe
    BEST_PRACTICE = "best_practice"      # best practices
    REMEDIATION = "remediation"          # Repair suggestions
    CODE_PATTERN = "code_pattern"        # code pattern
    COMPLIANCE = "compliance"            # Compliance requirements


@dataclass
class KnowledgeDocument:
    """knowledge document"""
    id: str
    title: str
    content: str
    category: KnowledgeCategory
    tags: List[str] = field(default_factory=list)
    severity: Optional[str] = None
    cwe_ids: List[str] = field(default_factory=list)
    owasp_ids: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "content": self.content,
            "category": self.category.value,
            "tags": self.tags,
            "severity": self.severity,
            "cwe_ids": self.cwe_ids,
            "owasp_ids": self.owasp_ids,
            "metadata": self.metadata,
        }
    
    def to_embedding_text(self) -> str:
        """Generate text for embedding"""
        parts = [
            f"Title: {self.title}",
            f"Category: {self.category.value}",
        ]
        if self.tags:
            parts.append(f"Tags: {', '.join(self.tags)}")
        if self.cwe_ids:
            parts.append(f"CWE: {', '.join(self.cwe_ids)}")
        if self.owasp_ids:
            parts.append(f"OWASP: {', '.join(self.owasp_ids)}")
        parts.append(f"Content: {self.content}")
        return "\n".join(parts)
