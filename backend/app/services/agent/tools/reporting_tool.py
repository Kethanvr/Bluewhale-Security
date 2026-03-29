"""
Vulnerability reporting tool

The only way to formally record vulnerabilities is to ensure the standardization and completeness of vulnerability reports.
"""

import logging
import os
import uuid
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field

from .base import AgentTool, ToolResult

logger = logging.getLogger(__name__)


class VulnerabilityReportInput(BaseModel):
    """Vulnerability report input parameters"""
    title: str = Field(..., description="Vulnerability title")
    vulnerability_type: str = Field(
        ..., 
        description="Vulnerability type: sql_injection, xss, ssrf, command_injection, path_traversal, idor, auth_bypass, etc."
    )
    severity: str = Field(
        ..., 
        description="Severity: critical, high, medium, low, info"
    )
    description: str = Field(..., description="Detailed description of the vulnerability")
    file_path: str = Field(..., description="The file path where the vulnerability is located")
    line_start: Optional[int] = Field(default=None, description="Starting line number")
    line_end: Optional[int] = Field(default=None, description="end line number")
    code_snippet: Optional[str] = Field(default=None, description="Related code snippets")
    source: Optional[str] = Field(default=None, description="Source of taint (user input point)")
    sink: Optional[str] = Field(default=None, description="Dangerous functions (vulnerability trigger points)")
    poc: Optional[str] = Field(default=None, description="Proof of concept/How to use")
    impact: Optional[str] = Field(default=None, description="impact analysis")
    recommendation: Optional[str] = Field(default=None, description="Repair suggestions")
    confidence: float = Field(default=0.8, description="Confidence 0.0-1.0")
    cwe_id: Optional[str] = Field(default=None, description="CWENo.")
    cvss_score: Optional[float] = Field(default=None, description="CVSSRating")


class CreateVulnerabilityReportTool(AgentTool):
    """
    Create a vulnerability reporting tool

    This is the only way to formally document a vulnerability. Only vulnerabilities created through this tool will be included in the final report.
    This design ensures the standardization and completeness of vulnerability reports.

    Usually only dedicated reportsAgentThe actual output of the toolAgentOnly then will this tool be called.
    Ensure vulnerabilities are fully verified before being officially reported.

     v2.1: Add file path validation, reject reporting of non-existent files
    """

    # Stores all reported vulnerabilities
    _vulnerability_reports: List[Dict[str, Any]] = []

    def __init__(self, project_root: Optional[str] = None):
        super().__init__()
        self._reports: List[Dict[str, Any]] = []
        self.project_root = project_root  #  v2.1: for document verification
    
    @property
    def name(self) -> str:
        return "create_vulnerability_report"
    
    @property
    def description(self) -> str:
        return """Create a formal vulnerability report. This is the only way to document a confirmed vulnerability.

This tool should only be used if:
1. Vulnerabilities have been fully analyzed and verified
2. Use the first
3. The impact of the vulnerability has been assessed

Required parameters:
- title: Vulnerability title
- vulnerability_type: Vulnerability type
- severity: Severity (critical/high/medium/low/info)
- description: Detailed description
- file_path: file path

Optional parameters:
- line_start/line_end: Line number range
- code_snippet: code snippet
- source/sink: data flow information
- poc: Proof of concept
- impact: impact analysis
- recommendation: Repair suggestions
- confidence: Confidence
- cwe_id: CWENo.
- cvss_score: CVSSRating"""
    
    @property
    def args_schema(self):
        return VulnerabilityReportInput
    
    async def _execute(
        self,
        title: str,
        vulnerability_type: str,
        severity: str,
        description: str,
        file_path: str,
        line_start: Optional[int] = None,
        line_end: Optional[int] = None,
        code_snippet: Optional[str] = None,
        source: Optional[str] = None,
        sink: Optional[str] = None,
        poc: Optional[str] = None,
        impact: Optional[str] = None,
        recommendation: Optional[str] = None,
        confidence: float = 0.8,
        cwe_id: Optional[str] = None,
        cvss_score: Optional[float] = None,
        **kwargs
    ) -> ToolResult:
        """Create a vulnerability report"""
        
        # Validate required fields
        if not title or not title.strip():
            return ToolResult(success=False, error="Title cannot be empty")
        
        if not description or not description.strip():
            return ToolResult(success=False, error="Description cannot be empty")
        
        if not file_path or not file_path.strip():
            return ToolResult(success=False, error="File path cannot be empty")

        #  v2.1: Verify file path existence - Prevent hallucinations
        if self.project_root:
            # Clean the path (remove possible line numbers like "app.py:36")
            clean_path = file_path.split(":")[0].strip() if ":" in file_path else file_path.strip()
            full_path = os.path.join(self.project_root, clean_path)

            if not os.path.isfile(full_path):
                # try as absolute path
                if not (os.path.isabs(clean_path) and os.path.isfile(clean_path)):
                    logger.warning(f"[ReportTool]  Deny report: File does not exist '{file_path}'")
                    return ToolResult(
                        success=False,
                        error=f"Unable to create report: file '{file_path}' Does not exist in the project."
                              f"Please use first read_file The tool verifies that the file exists before reporting the vulnerability."
                    )

        # Verify severity
        valid_severities = ["critical", "high", "medium", "low", "info"]
        severity = severity.lower()
        if severity not in valid_severities:
            return ToolResult(
                success=False, 
                error=f"Invalid severity '{severity}', must be: {', '.join(valid_severities)}"
            )
        
        # Verification vulnerability type
        valid_types = [
            "sql_injection", "nosql_injection", "xss", "ssrf", 
            "command_injection", "code_injection", "path_traversal",
            "file_inclusion", "idor", "auth_bypass", "broken_auth",
            "sensitive_data_exposure", "hardcoded_secret", "weak_crypto",
            "xxe", "deserialization", "race_condition", "business_logic",
            "csrf", "open_redirect", "mass_assignment", "other"
        ]
        vulnerability_type = vulnerability_type.lower()
        if vulnerability_type not in valid_types:
            # Allow unknown types, but log warnings
            logger.warning(f"Unknown vulnerability type: {vulnerability_type}")
        
        # Verify confidence
        confidence = max(0.0, min(1.0, confidence))
        
        # Generate reportID
        report_id = f"vuln_{uuid.uuid4().hex[:8]}"
        
        # Build report
        report = {
            "id": report_id,
            "title": title.strip(),
            "vulnerability_type": vulnerability_type,
            "severity": severity,
            "description": description.strip(),
            "file_path": file_path.strip(),
            "line_start": line_start,
            "line_end": line_end,
            "code_snippet": code_snippet,
            "source": source,
            "sink": sink,
            "poc": poc,
            "impact": impact,
            "recommendation": recommendation or self._get_default_recommendation(vulnerability_type),
            "confidence": confidence,
            "cwe_id": cwe_id,
            "cvss_score": cvss_score,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "is_verified": True,  # Everything created through this tool is considered verified
        }
        
        # Store reports
        self._reports.append(report)
        CreateVulnerabilityReportTool._vulnerability_reports.append(report)
        
        logger.info(f"Created vulnerability report: [{severity.upper()}] {title}")
        
        # Return results
        severity_emoji = {
            "critical": "",
            "high": "",
            "medium": "",
            "low": "",
            "info": "",
        }.get(severity, "")
        
        return ToolResult(
            success=True,
            data={
                "message": f"Vulnerability report created: {severity_emoji} [{severity.upper()}] {title}",
                "report_id": report_id,
                "severity": severity,
            },
            metadata=report,
        )
    
    def _get_default_recommendation(self, vuln_type: str) -> str:
        """Get default repair suggestions"""
        recommendations = {
            "sql_injection": "Use parameterized queries orORM, to avoid string concatenation constructionSQLstatement",
            "xss": "Perform on user inputHTMLEntity encoding, usingCSPstrategies to avoidinnerHTML",
            "ssrf": "Verify and limit goalsURL, use a whitelist to prohibit access to intranet addresses",
            "command_injection": "avoid usingshellExecute, pass the command using parameter list, strictly validate the input",
            "path_traversal": "Verify after normalizing paths, use whitelists, restrict access to directories",
            "idor": "Implement fine-grained access control, verify resource ownership, useUUIDSubstitute auto-incrementID",
            "auth_bypass": "Strengthen authentication logic, implement multi-factor authentication, and regularly audit authentication codes",
            "hardcoded_secret": "Use environment variables or a key management service to store sensitive information",
            "weak_crypto": "Use strong encryption algorithms (AES-256, SHA-256+), avoidMD5/SHA1",
            "xxe": "Disable external entity resolution, use safeXMLParser configuration",
            "deserialization": "To avoid deserializing untrusted data, useJSONsubstitutepickle/yaml",
        }
        return recommendations.get(vuln_type, "Please fix this security issue on a case-by-case basis")
    
    def get_reports(self) -> List[Dict[str, Any]]:
        """Get all reports"""
        return self._reports.copy()
    
    @classmethod
    def get_all_reports(cls) -> List[Dict[str, Any]]:
        """Get reports for all instances"""
        return cls._vulnerability_reports.copy()
    
    @classmethod
    def clear_all_reports(cls) -> None:
        """Clear all reports"""
        cls._vulnerability_reports.clear()
