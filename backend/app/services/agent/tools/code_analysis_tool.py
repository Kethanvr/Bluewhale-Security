"""
Code analysis tools
Use LLM In-depth analysis of code security issues
"""

import json
import logging
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field

from .base import AgentTool, ToolResult

logger = logging.getLogger(__name__)


class CodeAnalysisInput(BaseModel):
    """Code analysis input"""
    code: str = Field(description="Code content to analyze")
    file_path: str = Field(default="unknown", description="file path")
    language: str = Field(default="python", description="programming language")
    focus: Optional[str] = Field(
        default=None,
        description="Types of vulnerabilities to focus on, such as sql_injection, xss, command_injection"
    )
    context: Optional[str] = Field(
        default=None,
        description="Additional contextual information, such as other relevant code snippets"
    )


class CodeAnalysisTool(AgentTool):
    """
    Code analysis tools
    Use LLM Perform in-depth security analysis of code
    """
    
    def __init__(self, llm_service):
        """
        Initialize code analysis tools
        
        Args:
            llm_service: LLM Service instance
        """
        super().__init__()
        self.llm_service = llm_service
    
    @property
    def name(self) -> str:
        return "code_analysis"
    
    @property
    def description(self) -> str:
        return """In-depth analysis of code security issues.
Use LLM Conduct a comprehensive security audit of your code to identify potential vulnerabilities.

Usage scenarios:
- Conduct in-depth analysis of suspected problematic code
- Analyze complex business logic vulnerabilities
- Track data flows and taint propagation
- Generate detailed vulnerability reports and remediation recommendations

input:
- code: code to analyze
- file_path: file path
- language: programming language
- focus: Optional, vulnerability types to focus on
- context: Optional, additional context code

This tool will consume more Token, it is recommended to use it after confirming that there is a suspected problem."""
    
    @property
    def args_schema(self):
        return CodeAnalysisInput
    
    async def _execute(
        self,
        code: str,
        file_path: str = "unknown",
        language: str = "python",
        focus: Optional[str] = None,
        context: Optional[str] = None,
        **kwargs
    ) -> ToolResult:
        """Perform code analysis"""
        import asyncio
        
        try:
            # Limit code length to avoid timeouts
            max_code_length = 50000  # approx. 50KB
            if len(code) > max_code_length:
                code = code[:max_code_length] + "\n\n... (Code truncated, only before analysis 50000 character)"
            
            # Add timeout protection (5minutes)
            try:
                analysis = await asyncio.wait_for(
                    self.llm_service.analyze_code(code, language),
                    timeout=300.0  # 5minutes timeout
                )
            except asyncio.TimeoutError:
                return ToolResult(
                    success=False,
                    error="Code analysis timeout (exceeded5minutes). The code may be too long or complex, try analyzing smaller code snippets.",
                )
            
            issues = analysis.get("issues", [])
            
            if not issues:
                return ToolResult(
                    success=True,
                    data="Code analysis was completed and no obvious security issues were found.\n\n"
                         f"quality score: {analysis.get('quality_score', 'N/A')}\n"
                         f"File: {file_path}",
                    metadata={
                        "file_path": file_path,
                        "issues_count": 0,
                        "quality_score": analysis.get("quality_score"),
                    }
                )
            
            # Formatted output
            output_parts = [f" Code analysis results - {file_path}\n"]
            output_parts.append(f"discover {len(issues)} questions:\n")
            
            for i, issue in enumerate(issues):
                severity_icon = {
                    "critical": "",
                    "high": "", 
                    "medium": "",
                    "low": ""
                }.get(issue.get("severity", ""), "")
                
                output_parts.append(f"\n{severity_icon} question {i+1}: {issue.get('title', 'Unknown')}")
                output_parts.append(f"   Type: {issue.get('type', 'unknown')}")
                output_parts.append(f"   Severity: {issue.get('severity', 'unknown')}")
                output_parts.append(f"   Line number: {issue.get('line', 'N/A')}")
                output_parts.append(f"   Description: {issue.get('description', '')}")
                
                if issue.get("code_snippet"):
                    output_parts.append(f"   code snippet:\n   ```\n   {issue.get('code_snippet')}\n   ```")
                
                if issue.get("suggestion"):
                    output_parts.append(f"   Repair suggestions: {issue.get('suggestion')}")
                
                if issue.get("ai_explanation"):
                    output_parts.append(f"   AIexplain: {issue.get('ai_explanation')}")
            
            output_parts.append(f"\nquality score: {analysis.get('quality_score', 'N/A')}/100")
            
            return ToolResult(
                success=True,
                data="\n".join(output_parts),
                metadata={
                    "file_path": file_path,
                    "issues_count": len(issues),
                    "quality_score": analysis.get("quality_score"),
                    "issues": issues,
                }
            )
            
        except Exception as e:
            import traceback
            logger.error(f"Code analysis failed: {e}")
            logger.error(f"LLM Provider: {self.llm_service.config.provider.value if self.llm_service.config else 'N/A'}")
            logger.error(f"LLM Model: {self.llm_service.config.model if self.llm_service.config else 'N/A'}")
            logger.error(f"API Key prefix: {self.llm_service.config.api_key[:10] + '...' if self.llm_service.config and self.llm_service.config.api_key else 'N/A'}")
            logger.error(traceback.format_exc())
            return ToolResult(
                success=False,
                error=f"Code analysis failed: {str(e)}",
            )


class DataFlowAnalysisInput(BaseModel):
    """Data flow analysis input"""
    source_code: str = Field(description="Contains the code for the data source")
    sink_code: Optional[str] = Field(default=None, description="Code containing data sinks (such as dangerous functions)")
    variable_name: str = Field(description="variable name to track")
    file_path: str = Field(default="unknown", description="file path")


class DataFlowAnalysisTool(AgentTool):
    """
    Data flow analysis tools
    Trace the data flow of variables from source to sink
    """
    
    def __init__(self, llm_service):
        super().__init__()
        self.llm_service = llm_service
    
    @property
    def name(self) -> str:
        return "dataflow_analysis"
    
    @property
    def description(self) -> str:
        return """Analyze data flow in code, tracing the path of variables from sources (such as user input) to sinks (such as dangerous functions).

Usage scenarios:
- Trace how user input flows to dangerous functions
- Analyze whether variables have been purified
- Identify taint propagation paths

input:
- source_code: Contains the code for the data source
- sink_code: Contains code for the data sink (optional)
- variable_name: variable name to track
- file_path: file path"""
    
    @property
    def args_schema(self):
        return DataFlowAnalysisInput
    
    async def _execute(
        self,
        source_code: str,
        variable_name: str,
        sink_code: Optional[str] = None,
        file_path: str = "unknown",
        **kwargs
    ) -> ToolResult:
        """Perform data flow analysis - Enhanced version with timeout protection and fallback logic"""
        import asyncio
        import re
        
        #  First try a quick rule-based analysis (without relying on LLM)
        quick_analysis = self._quick_pattern_analysis(source_code, variable_name, sink_code)
        
        try:
            # Build analysis prompt
            analysis_prompt = f"""Analyze the variables in the following code '{variable_name}' data flow.

source code:
```
{source_code}
```
"""
            if sink_code:
                analysis_prompt += f"""
Assembly code (possibly dangerous functions):
```
{sink_code}
```
"""

            analysis_prompt += f"""
Please analyze:
1. variable '{variable_name}' What is the source of ? (User input, configuration, database, etc.)
2. Whether the variable has been purified during the transfer process/Verify?
3. To which dangerous functions do variables end up flowing?
4. Are there security risks?

Please return JSON Analysis results in format, including:
- source_type: Data source type
- sanitized: Whether it has been purified
- sanitization_methods: Purification method used
- dangerous_sinks: List of dangerous functions for flow direction
- risk_level: risk level (high/medium/low/none)
- explanation: Detailed explanation
- recommendation: Suggestions
"""
            
            #  Add timeout protection (2minutes)
            try:
                result = await asyncio.wait_for(
                    self.llm_service.analyze_code_with_custom_prompt(
                        code=source_code,
                        language="text",
                        custom_prompt=analysis_prompt,
                    ),
                    timeout=120.0  # 2minutes timeout
                )
            except asyncio.TimeoutError:
                logger.warning(f"data flow analysis LLM Call timeout, use quick analysis results")
                return self._format_quick_analysis_result(quick_analysis, variable_name, file_path, "LLMCall timeout, use rule analysis")
            
            #  Check if the result is valid
            if not result or (isinstance(result, dict) and not result.get("source_type") and not result.get("risk_level")):
                logger.warning(f"data flow analysis LLM Returns invalid results, use quick analysis results")
                return self._format_quick_analysis_result(quick_analysis, variable_name, file_path, "LLMReturn invalid, use rule analysis")
            
            # Formatted output
            output_parts = [f" Data flow analysis results - variable: {variable_name}\n"]
            
            if isinstance(result, dict):
                if result.get("source_type"):
                    output_parts.append(f"data source: {result.get('source_type')}")
                if result.get("sanitized") is not None:
                    sanitized = " Yes" if result.get("sanitized") else " No"
                    output_parts.append(f"Whether to purify: {sanitized}")
                if result.get("sanitization_methods"):
                    methods = result.get('sanitization_methods', [])
                    if isinstance(methods, list):
                        output_parts.append(f"Purification method: {', '.join(methods)}")
                    else:
                        output_parts.append(f"Purification method: {methods}")
                if result.get("dangerous_sinks"):
                    sinks = result.get('dangerous_sinks', [])
                    if isinstance(sinks, list):
                        output_parts.append(f"hazard function: {', '.join(sinks)}")
                    else:
                        output_parts.append(f"hazard function: {sinks}")
                if result.get("risk_level"):
                    risk_icons = {"high": "", "medium": "", "low": "", "none": ""}
                    icon = risk_icons.get(result.get("risk_level", ""), "")
                    output_parts.append(f"risk level: {icon} {result.get('risk_level', '').upper()}")
                if result.get("explanation"):
                    output_parts.append(f"\nanalysis: {result.get('explanation')}")
                if result.get("recommendation"):
                    output_parts.append(f"\nSuggestions: {result.get('recommendation')}")
            else:
                output_parts.append(str(result))
            
            return ToolResult(
                success=True,
                data="\n".join(output_parts),
                metadata={
                    "variable": variable_name,
                    "file_path": file_path,
                    "analysis": result,
                }
            )
            
        except Exception as e:
            logger.error(f"Data flow analysis failed: {e}")
            #  Fall back to quick analysis
            return self._format_quick_analysis_result(
                quick_analysis, 
                variable_name, 
                file_path, 
                f"LLMcall failed({str(e)[:50]}...), use rule analysis"
            )
    
    def _quick_pattern_analysis(
        self, 
        source_code: str, 
        variable_name: str,
        sink_code: Optional[str] = None
    ) -> Dict[str, Any]:
        """Fast rule-based data flow analysis (does not rely on LLM)"""
        import re
        
        result = {
            "source_type": "unknown",
            "sanitized": False,
            "sanitization_methods": [],
            "dangerous_sinks": [],
            "risk_level": "low",
        }
        
        code_to_analyze = source_code + (sink_code or "")
        
        # Detect data source type
        source_patterns = {
            "user_input_get": r'\$_GET\[',
            "user_input_post": r'\$_POST\[',
            "user_input_request": r'\$_REQUEST\[',
            "user_input_cookie": r'\$_COOKIE\[',
            "request_param": r'request\.(GET|POST|args|form|data)',
            "input_func": r'\binput\s*\(',
        }
        
        for source_name, pattern in source_patterns.items():
            if re.search(pattern, source_code, re.IGNORECASE):
                result["source_type"] = source_name
                break
        
        # Detection and purification methods
        sanitize_patterns = [
            (r'htmlspecialchars\s*\(', "htmlspecialchars"),
            (r'mysqli_real_escape_string\s*\(', "mysqli_escape"),
            (r'addslashes\s*\(', "addslashes"),
            (r'strip_tags\s*\(', "strip_tags"),
            (r'filter_var\s*\(', "filter_var"),
            (r'escape\s*\(', "escape"),
            (r'sanitize', "sanitize"),
            (r'validate', "validate"),
        ]
        
        for pattern, name in sanitize_patterns:
            if re.search(pattern, code_to_analyze, re.IGNORECASE):
                result["sanitized"] = True
                result["sanitization_methods"].append(name)
        
        # Detect hazards sink
        sink_patterns = [
            (r'mysql_query\s*\(', "mysql_query"),
            (r'mysqli_query\s*\(', "mysqli_query"),
            (r'execute\s*\(', "execute"),
            (r'shell_exec\s*\(', "shell_exec"),
            (r'system\s*\(', "system"),
            (r'exec\s*\(', "exec"),
            (r'eval\s*\(', "eval"),
            (r'include\s*\(', "include"),
            (r'require\s*\(', "require"),
            (r'file_get_contents\s*\(', "file_get_contents"),
            (r'echo\s+', "echo"),
            (r'print\s*\(', "print"),
        ]
        
        for pattern, name in sink_patterns:
            if re.search(pattern, code_to_analyze, re.IGNORECASE):
                result["dangerous_sinks"].append(name)
        
        # Calculate risk level
        if result["source_type"].startswith("user_input") and result["dangerous_sinks"]:
            if not result["sanitized"]:
                result["risk_level"] = "high"
            else:
                result["risk_level"] = "medium"
        elif result["dangerous_sinks"]:
            result["risk_level"] = "medium"
        
        return result
    
    def _format_quick_analysis_result(
        self, 
        analysis: Dict[str, Any], 
        variable_name: str,
        file_path: str,
        note: str
    ) -> ToolResult:
        """Format quick analysis results"""
        output_parts = [f" Data flow analysis results - variable: {variable_name}"]
        output_parts.append(f" Note: {note}\n")
        
        output_parts.append(f"data source: {analysis.get('source_type', 'unknown')}")
        output_parts.append(f"Whether to purify: {' Yes' if analysis.get('sanitized') else ' No'}")
        
        if analysis.get("sanitization_methods"):
            output_parts.append(f"Purification method: {', '.join(analysis['sanitization_methods'])}")
        
        if analysis.get("dangerous_sinks"):
            output_parts.append(f"hazard function: {', '.join(analysis['dangerous_sinks'])}")
        
        risk_icons = {"high": "", "medium": "", "low": "", "none": ""}
        risk = analysis.get("risk_level", "low")
        output_parts.append(f"risk level: {risk_icons.get(risk, '')} {risk.upper()}")
        
        return ToolResult(
            success=True,
            data="\n".join(output_parts),
            metadata={
                "variable": variable_name,
                "file_path": file_path,
                "analysis": analysis,
                "fallback_used": True,
            }
        )


class VulnerabilityValidationInput(BaseModel):
    """Vulnerability validation input"""
    code: str = Field(description="Potentially vulnerable code")
    vulnerability_type: str = Field(description="Vulnerability type")
    file_path: str = Field(default="unknown", description="file path")
    line_number: Optional[int] = Field(default=None, description="Line number")
    context: Optional[str] = Field(default=None, description="extra context")


class VulnerabilityValidationTool(AgentTool):
    """
    Vulnerability verification tool
    Verify whether the suspected vulnerability actually exists
    """
    
    def __init__(self, llm_service):
        super().__init__()
        self.llm_service = llm_service
    
    @property
    def name(self) -> str:
        return "vulnerability_validation"
    
    @property
    def description(self) -> str:
        return """Verify whether the suspected vulnerability actually exists.
Conduct in-depth analysis of discovered potential vulnerabilities to determine whether they are real security issues.

input:
- code: Code containing suspected vulnerabilities
- vulnerability_type: Vulnerability type (e.g. sql_injection, xss etc.)
- file_path: file path
- line_number: Optional, line number
- context: Optional, additional context code

output:
- Verification results (confirm/possible/False positive)
- Detailed analysis
- Conditions of use
- PoC Ideas (if a vulnerability is confirmed)"""
    
    @property
    def args_schema(self):
        return VulnerabilityValidationInput
    
    async def _execute(
        self,
        code: str,
        vulnerability_type: str,
        file_path: str = "unknown",
        line_number: Optional[int] = None,
        context: Optional[str] = None,
        **kwargs
    ) -> ToolResult:
        """Perform vulnerability verification"""
        try:
            validation_prompt = f"""You are a professional security researcher, please verify whether the following code really exists {vulnerability_type} loopholes.

code:
```
{code}
```

{f'extra context:' + chr(10) + '```' + chr(10) + context + chr(10) + '```' if context else ''}

Please analyze:
1. Does this code really exist? {vulnerability_type} Loophole?
2. What are the conditions for exploiting the vulnerability?
3. How could an attacker exploit this vulnerability?
4. Could this be a false positive? Why?

Please return JSON Try a smaller scope of operations:
{{
    "is_vulnerable": true/false/null (nullIndicates that it cannot be determined),
    "confidence": 0.0-1.0,
    "verdict": "confirmed/likely/unlikely/false_positive",
    "exploitation_conditions": ["Conditions1", "Conditions2"],
    "attack_vector": "Attack vector description",
    "poc_idea": "PoCIdeas (if there are loopholes)",
    "false_positive_reason": "If it is a false alarm, explain why",
    "detailed_analysis": "Detailed analysis"
}}
"""
            
            result = await self.llm_service.analyze_code_with_custom_prompt(
                code=code,
                language="text",
                custom_prompt=validation_prompt,
            )
            
            # Formatted output
            output_parts = [f" Vulnerability verification results - {vulnerability_type}\n"]
            output_parts.append(f"File: {file_path}")
            if line_number:
                output_parts.append(f"Line number: {line_number}")
            output_parts.append("")
            
            if isinstance(result, dict):
                # Verification results
                verdict_icons = {
                    "confirmed": " Confirm a vulnerability exists",
                    "likely": " There may be vulnerabilities",
                    "unlikely": " Possibly a false alarm",
                    "false_positive": " False positive",
                }
                verdict = result.get("verdict", "unknown")
                output_parts.append(f"Judgment: {verdict_icons.get(verdict, verdict)}")
                
                if result.get("confidence"):
                    output_parts.append(f"Confidence: {result.get('confidence') * 100:.0f}%")
                
                if result.get("exploitation_conditions"):
                    output_parts.append(f"\nConditions of use:")
                    for cond in result.get("exploitation_conditions", []):
                        output_parts.append(f"  - {cond}")
                
                if result.get("attack_vector"):
                    output_parts.append(f"\nattack vector: {result.get('attack_vector')}")
                
                if result.get("poc_idea") and verdict in ["confirmed", "likely"]:
                    output_parts.append(f"\nPoCstatus flag: {result.get('poc_idea')}")
                
                if result.get("false_positive_reason") and verdict in ["unlikely", "false_positive"]:
                    output_parts.append(f"\nCause of false alarm: {result.get('false_positive_reason')}")
                
                if result.get("detailed_analysis"):
                    output_parts.append(f"\nDetailed analysis:\n{result.get('detailed_analysis')}")
            else:
                output_parts.append(str(result))
            
            return ToolResult(
                success=True,
                data="\n".join(output_parts),
                metadata={
                    "vulnerability_type": vulnerability_type,
                    "file_path": file_path,
                    "line_number": line_number,
                    "validation": result,
                }
            )
            
        except Exception as e:
            return ToolResult(
                success=False,
                error=f"Vulnerability verification failed: {str(e)}",
            )

