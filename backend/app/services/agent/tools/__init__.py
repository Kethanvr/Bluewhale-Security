"""
Agent Toolset

provide Agent Various tools used, including:
- Basic tools (file operations, code search)
- Analysis tools (pattern matching, data flow analysis)
- External security tools (Semgrep,Banditetc.)
- Collaboration tools (Think,Agentcommunication)
- Reporting tools (vulnerability reporting)
-  Intelligent scanning tools (batch scanning, quick audit)
"""

from .base import AgentTool, ToolResult
from .rag_tool import RAGQueryTool, SecurityCodeSearchTool, FunctionContextTool
from .pattern_tool import PatternMatchTool
from .code_analysis_tool import CodeAnalysisTool, DataFlowAnalysisTool, VulnerabilityValidationTool
from .file_tool import FileReadTool, FileSearchTool, ListFilesTool
from .sandbox_tool import (
    SandboxTool,
    SandboxHttpTool,
    VulnerabilityVerifyTool,
    SandboxManager,
)

#  Multilingual code testing tool
from .sandbox_language import (
    PhpTestTool,
    PythonTestTool,
    JavaScriptTestTool,
    JavaTestTool,
    GoTestTool,
    RubyTestTool,
    ShellTestTool,
    UniversalCodeTestTool,
)

#  Special tools for vulnerability verification
from .sandbox_vuln import (
    CommandInjectionTestTool,
    SqlInjectionTestTool,
    XssTestTool,
    PathTraversalTestTool,
    SstiTestTool,
    DeserializationTestTool,
    UniversalVulnTestTool,
)

# External security tools
from .external_tools import (
    SemgrepTool,
    BanditTool,
    GitleaksTool,
    NpmAuditTool,
    SafetyTool,
    TruffleHogTool,
    OSVScannerTool,
)

#  NEW: Thinking and Reasoning Tools
from .thinking_tool import ThinkTool, ReflectTool

#  New: Vulnerability Reporting Tool
from .reporting_tool import CreateVulnerabilityReportTool

#  New: Scan Completion Tool
from .finish_tool import FinishScanTool

#  New:AgentCollaboration tools
from .agent_tools import (
    CreateSubAgentTool,
    SendMessageTool,
    ViewAgentGraphTool,
    WaitForMessageTool,
    AgentFinishTool,
    RunSubAgentsTool,
    CollectSubAgentResultsTool,
)

#  New: Smart Scan Tool
from .smart_scan_tool import SmartScanTool, QuickAuditTool

#  New:Kunlun-M Static code analysis tools (MIT License)
from .kunlun_tool import KunlunMTool, KunlunRuleListTool, KunlunPluginTool

#  New: Universal code execution tool (LLM driven Fuzzing Harness)
from .run_code import RunCodeTool, ExtractFunctionTool

__all__ = [
    # Basics
    "AgentTool",
    "ToolResult",
    
    # RAG Tools
    "RAGQueryTool",
    "SecurityCodeSearchTool",
    "FunctionContextTool",
    
    # code analysis
    "PatternMatchTool",
    "CodeAnalysisTool",
    "DataFlowAnalysisTool",
    "VulnerabilityValidationTool",
    
    # File operations
    "FileReadTool",
    "FileSearchTool",
    "ListFilesTool",
    
    # sandbox
    "SandboxTool",
    "SandboxHttpTool",
    "VulnerabilityVerifyTool",
    "SandboxManager",

    #  Multilingual code testing tool
    "PhpTestTool",
    "PythonTestTool",
    "JavaScriptTestTool",
    "JavaTestTool",
    "GoTestTool",
    "RubyTestTool",
    "ShellTestTool",
    "UniversalCodeTestTool",

    #  Special tools for vulnerability verification
    "CommandInjectionTestTool",
    "SqlInjectionTestTool",
    "XssTestTool",
    "PathTraversalTestTool",
    "SstiTestTool",
    "DeserializationTestTool",
    "UniversalVulnTestTool",
    
    # External security tools
    "SemgrepTool",
    "BanditTool",
    "GitleaksTool",
    "NpmAuditTool",
    "SafetyTool",
    "TruffleHogTool",
    "OSVScannerTool",
    
    #  Thinking and Reasoning Tools
    "ThinkTool",
    "ReflectTool",
    
    #  Vulnerability reporting tool
    "CreateVulnerabilityReportTool",
    
    #  Scan completion tool
    "FinishScanTool",
    
    #  AgentCollaboration tools
    "CreateSubAgentTool",
    "SendMessageTool",
    "ViewAgentGraphTool",
    "WaitForMessageTool",
    "AgentFinishTool",
    "RunSubAgentsTool",
    "CollectSubAgentResultsTool",
    
    #  Smart Scan Tool
    "SmartScanTool",
    "QuickAuditTool",

    #  Kunlun-M Tools (MIT License - https://github.com/LoRexxar/Kunlun-M)
    "KunlunMTool",
    "KunlunRuleListTool",
    "KunlunPluginTool",

    #  Universal code execution tool (LLM driven Fuzzing Harness)
    "RunCodeTool",
    "ExtractFunctionTool",
]
