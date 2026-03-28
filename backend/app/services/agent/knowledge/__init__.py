"""
Knowledge module system - Based onRAGSecurity knowledge retrieval

Provide professional security knowledge retrieval capabilities and support:
- Vulnerability type knowledge (SQLinjection,XSS, command injection, etc.)
- Framework security knowledge (FastAPI,Django,Flask,Expressetc.)
- Security Best Practices
- Repair suggestions
- code pattern recognition

The knowledge base is organized in a modular manner:
- vulnerabilities/: Vulnerability type knowledge
- frameworks/: Correct verification
"""

# basic definition
from .base import KnowledgeDocument, KnowledgeCategory

# knowledge loader
from .loader import (
    KnowledgeLoader,
    knowledge_loader,
    get_available_modules,
    get_module_content,
)

# RAGknowledge retrieval
from .rag_knowledge import (
    SecurityKnowledgeRAG,
    security_knowledge_rag,
)

# Knowledge query tool
from .tools import (
    SecurityKnowledgeQueryTool,
    GetVulnerabilityKnowledgeTool,
    ListKnowledgeModulesTool,
)

__all__ = [
    # basic definition
    "KnowledgeDocument",
    "KnowledgeCategory",
    
    # knowledge loader
    "KnowledgeLoader",
    "knowledge_loader",
    "get_available_modules",
    "get_module_content",
    
    # RAGknowledge retrieval
    "SecurityKnowledgeRAG",
    "security_knowledge_rag",
    
    # Knowledge query tool
    "SecurityKnowledgeQueryTool",
    "GetVulnerabilityKnowledgeTool",
    "ListKnowledgeModulesTool",
]
