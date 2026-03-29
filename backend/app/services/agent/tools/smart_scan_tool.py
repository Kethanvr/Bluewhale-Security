"""
Smart batch scanning tool
Integrate multiple scanning capabilities to complete multiple security checks at once

Design purpose:
1. reduce LLM The number of tool calls that need to be made
2. Provides a more complete scan overview
3. Automatically select the most suitable scanning strategy
"""

import os
import re
import asyncio
import logging
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field
from dataclasses import dataclass, field

from .base import AgentTool, ToolResult

logger = logging.getLogger(__name__)


class SmartScanInput(BaseModel):
    """Smart scan input"""
    target: str = Field(
        default=".",
        description="Scan target: can be a directory path, file path or file pattern (such as '*.py')"
    )
    scan_types: Optional[List[str]] = Field(
        default=None,
        description="List of scan types. Optional: pattern, secret, dependency, all. Default is all"
    )
    focus_vulnerabilities: Optional[List[str]] = Field(
        default=None,
        description="Types of vulnerabilities to focus on, such as ['sql_injection', 'xss', 'command_injection']"
    )
    max_files: int = Field(default=50, description="Maximum number of scanned files")
    quick_mode: bool = Field(default=False, description="Quick mode: scan only high-risk files")


class SmartScanTool(AgentTool):
    """
    Smart batch scanning tool
    
    Automatically integrate multiple scanning capabilities:
    - Dangerous pattern matching (pattern)
    - Key leak detection (secret)
    - Dependency vulnerability check (dependency)
    
    Features:
    1. Automatically identify project type and technology stack
    2. Intelligent selection of the most suitable scanning strategy
    3. Aggregate results by risk level
    4. Complete multiple checks in one call
    """
    
    # High-risk file patterns
    HIGH_RISK_PATTERNS = [
        r'.*auth.*\.(py|js|ts|tsx|jsx|java|php|swift|m|mm|kt|rs|go)$',
        r'.*login.*\.(py|js|ts|tsx|jsx|java|php|swift|m|mm|kt|rs|go)$',
        r'.*user.*\.(py|js|ts|tsx|jsx|java|php|swift|m|mm|kt|rs|go)$',
        r'.*api.*\.(py|js|ts|tsx|jsx|java|php|swift|m|mm|kt|rs|go)$',
        r'.*view.*\.(py|js|ts|tsx|jsx|java|php|swift|m|mm|kt|rs|go)$',
        r'.*route.*\.(py|js|ts|tsx|jsx|java|php|swift|m|mm|kt|rs|go)$',
        r'.*controller.*\.(py|js|ts|tsx|jsx|java|php|swift|m|mm|kt|rs|go)$',
        r'.*model.*\.(py|js|ts|tsx|jsx|java|php|swift|m|mm|kt|rs|go)$',
        r'.*db.*\.(py|js|ts|tsx|jsx|java|php|swift|m|mm|kt|rs|go)$',
        r'.*sql.*\.(py|js|ts|tsx|jsx|java|php|swift|m|mm|kt|rs|go)$',
        r'.*upload.*\.(py|js|ts|tsx|jsx|java|php|swift|m|mm|kt|rs|go)$',
        r'.*file.*\.(py|js|ts|tsx|jsx|java|php|swift|m|mm|kt|rs|go)$',
        r'.*exec.*\.(py|js|ts|tsx|jsx|java|php|swift|m|mm|kt|rs|go)$',
        r'.*admin.*\.(py|js|ts|tsx|jsx|java|php|swift|m|mm|kt|rs|go)$',
        r'.*config.*\.(py|js|ts|tsx|jsx|json|yaml|yml|xml|properties|plist)$',
        r'.*setting.*\.(py|js|ts|tsx|jsx|json|yaml|yml|xml|properties|plist)$',
        r'.*secret.*\.(py|js|ts|tsx|jsx|json|yaml|yml|xml|properties|plist)$',
        r'.*\.env.*$',
        r'.*Info\.plist$',
        r'.*AndroidManifest\.xml$',
    ]
    
    # Dangerous Pattern Library (lite version for fast scanning)
    QUICK_PATTERNS = {
        "sql_injection": [
            (r'execute\s*\([^)]*%', "SQLFormat"),
            (r'execute\s*\([^)]*\+', "SQLSplicing"),
            (r'execute\s*\(.*f["\']', "SQL f-string"),
            (r'\.query\s*\([^)]*\+', "QuerySplicing"),
            (r'raw\s*\([^)]*%', "Raw SQL"),
            (r'sqlite3_exec\s*\(', "SQLite3 Exec"),
            (r'NSPredicate\(format:', "NSPredicate Format"),
        ],
        "command_injection": [
            (r'os\.system\s*\(', "os.system"),
            (r'subprocess.*shell\s*=\s*True', "shell=True"),
            (r'eval\s*\(', "eval()"),
            (r'exec\s*\(', "exec()"),
            (r'Process\s*\(\s*launchPath:', "Swift Process"),
            (r'NSTask\s*\.launch', "NSTask Launch"),
        ],
        "xss": [
            (r'innerHTML\s*=', "innerHTML"),
            (r'v-html\s*=', "v-html"),
            (r'dangerouslySetInnerHTML', "dangerouslySetInnerHTML"),
            (r'\|\s*safe\b', "safe filter"),
            (r'mark_safe\s*\(', "mark_safe"),
            (r'loadHTMLString', "WebView Load HTML"),
            (r'evaluateJavaScript', "WebView JS Exec"),
        ],
        "path_traversal": [
            (r'open\s*\([^)]*\+', "openSplicing"),
            (r'send_file\s*\([^)]*request', "send_file"),
            (r'include\s*\(\s*\$', "includevariable"),
        ],
        "hardcoded_secret": [
            (r'password\s*=\s*["\'][^"\']{4,}["\']', "hardcoded password"),
            (r'api_?key\s*=\s*["\'][^"\']{8,}["\']', "hardcodedAPI Key"),
            (r'secret\s*=\s*["\'][^"\']{8,}["\']', "hardcodedSecret"),
            (r'-----BEGIN.*PRIVATE KEY-----', "private key"),
        ],
        "ssrf": [
            (r'requests\.(get|post)\s*\([^)]*request\.', "requestsUserURL"),
            (r'fetch\s*\([^)]*req\.', "fetchUserURL"),
        ],
    }
    
    def __init__(self, project_root: str):
        super().__init__()
        self.project_root = project_root
    
    @property
    def name(self) -> str:
        return "smart_scan"
    
    @property
    def description(self) -> str:
        return """ Smart batch security scanning tool - Complete multiple checks in one call

This is Analysis Agent The tool of choice! Use this tool as a priority to get a project security overview at the beginning of your analysis.

Function:
- Automatically identify high-risk files
- Detect multiple vulnerability modes in batches
- Summarize results by severity
- Supports quick mode and full mode

Usage example:
- Quick full scan: {"target": ".", "quick_mode": true}
- Scan specific directories: {"target": "src/api", "scan_types": ["pattern"]}
- Focus on specific vulnerabilities: {"target": ".", "focus_vulnerabilities": ["sql_injection", "xss"]}

Scan type:
- pattern: Dangerous code pattern matching
- secret: Key leak detection
- all: All types (default)

Output: A summary of findings categorized by risk level that can be used directly to develop strategies for further analysis."""
    
    @property
    def args_schema(self):
        return SmartScanInput
    
    async def _execute(
        self,
        target: str = ".",
        scan_types: Optional[List[str]] = None,
        focus_vulnerabilities: Optional[List[str]] = None,
        max_files: int = 50,
        quick_mode: bool = False,
        **kwargs
    ) -> ToolResult:
        """Perform a smart scan"""
        scan_types = scan_types or ["all"]
        
        # Collect files to scan
        files_to_scan = await self._collect_files(target, max_files, quick_mode)
        
        if not files_to_scan:
            return ToolResult(
                success=True,
                data=f"in target '{target}' No scannable files found in",
                metadata={"files_scanned": 0}
            )
        
        # perform scan
        all_findings = []
        files_with_issues = set()
        
        for file_path in files_to_scan:
            file_findings = await self._scan_file(file_path, focus_vulnerabilities)
            if file_findings:
                all_findings.extend(file_findings)
                files_with_issues.add(file_path)
        
        # Generate report
        return self._generate_report(
            files_to_scan, 
            files_with_issues, 
            all_findings,
            quick_mode
        )
    
    async def _collect_files(
        self, 
        target: str, 
        max_files: int, 
        quick_mode: bool
    ) -> List[str]:
        """Collect files to scan"""
        full_path = os.path.normpath(os.path.join(self.project_root, target))
        
        # security check
        if not full_path.startswith(os.path.normpath(self.project_root)):
            return []
        
        files = []
        
        # exclude directory
        exclude_dirs = {
            'node_modules', '__pycache__', '.git', 'venv', '.venv',
            'build', 'dist', 'target', '.idea', '.vscode', 'vendor',
            'coverage', '.pytest_cache', '.mypy_cache',
        }
        
        # Supported code file extensions
        code_extensions = {
            '.py', '.js', '.ts', '.jsx', '.tsx', '.java', '.php',
            '.go', '.rb', '.cs', '.c', '.cpp', '.h', '.hpp',
            '.swift', '.m', '.mm', '.kt', '.rs', '.sh', '.bat',
            '.vue', '.html', '.htm', '.xml', '.gradle', '.properties'
        }
        
        # Configuration file extension
        config_extensions = {'.json', '.yaml', '.yml', '.env', '.ini', '.cfg', '.plist', '.conf'}
        
        all_extensions = code_extensions | config_extensions
        
        if os.path.isfile(full_path):
            return [os.path.relpath(full_path, self.project_root)]
        
        for root, dirs, filenames in os.walk(full_path):
            # Filter to exclude directories
            dirs[:] = [d for d in dirs if d not in exclude_dirs]
            
            for filename in filenames:
                ext = os.path.splitext(filename)[1].lower()
                if ext not in all_extensions:
                    continue
                
                file_path = os.path.join(root, filename)
                rel_path = os.path.relpath(file_path, self.project_root)
                
                # Quick mode: scan only high-risk files
                if quick_mode:
                    is_high_risk = any(
                        re.search(pattern, rel_path, re.IGNORECASE)
                        for pattern in self.HIGH_RISK_PATTERNS
                    )
                    if not is_high_risk:
                        continue
                
                files.append(rel_path)
                
                if len(files) >= max_files:
                    break
            
            if len(files) >= max_files:
                break
        
        return files
    
    async def _scan_file(
        self, 
        file_path: str,
        focus_vulnerabilities: Optional[List[str]] = None
    ) -> List[Dict[str, Any]]:
        """Scan a single file"""
        full_path = os.path.join(self.project_root, file_path)
        
        try:
            with open(full_path, 'r', encoding='utf-8', errors='ignore') as f:
                content = f.read()
        except Exception as e:
            logger.warning(f"Unable to read file {file_path}: {e}")
            return []
        
        lines = content.split('\n')
        findings = []
        
        # Determine the type of vulnerability to check for
        vuln_types = focus_vulnerabilities or list(self.QUICK_PATTERNS.keys())
        
        for vuln_type in vuln_types:
            patterns = self.QUICK_PATTERNS.get(vuln_type, [])
            
            for pattern, pattern_name in patterns:
                try:
                    for i, line in enumerate(lines):
                        if re.search(pattern, line, re.IGNORECASE):
                            # Get context
                            start = max(0, i - 1)
                            end = min(len(lines), i + 2)
                            context = '\n'.join(lines[start:end])
                            
                            findings.append({
                                "vulnerability_type": vuln_type,
                                "pattern_name": pattern_name,
                                "file_path": file_path,
                                "line_number": i + 1,
                                "matched_line": line.strip()[:150],
                                "context": context[:300],
                                "severity": self._get_severity(vuln_type),
                            })
                except re.error:
                    continue
        
        return findings
    
    def _get_severity(self, vuln_type: str) -> str:
        """Get vulnerability severity"""
        severity_map = {
            "sql_injection": "high",
            "command_injection": "critical",
            "xss": "high",
            "path_traversal": "high",
            "ssrf": "high",
            "hardcoded_secret": "medium",
        }
        return severity_map.get(vuln_type, "medium")
    
    def _generate_report(
        self,
        files_scanned: List[str],
        files_with_issues: set,
        findings: List[Dict],
        quick_mode: bool
    ) -> ToolResult:
        """Generate scan report"""
        
        # Group by severity
        by_severity = {"critical": [], "high": [], "medium": [], "low": []}
        for f in findings:
            sev = f.get("severity", "medium")
            by_severity[sev].append(f)
        
        # Group by vulnerability type
        by_type = {}
        for f in findings:
            vtype = f.get("vulnerability_type", "unknown")
            if vtype not in by_type:
                by_type[vtype] = []
            by_type[vtype].append(f)
        
        # Build report
        output_parts = [
            f" Intelligent security scan reporting",
            f"{'(Quick mode)' if quick_mode else '(full mode)'}",
            "",
            f" Scan overview:",
            f"- Number of scanned files: {len(files_scanned)}",
            f"- There is a problem file: {len(files_with_issues)}",
            f"- Total discoveries: {len(findings)}",
            "",
        ]
        
        # Severity Statistics
        severity_icons = {"critical": "", "high": "", "medium": "", "low": ""}
        output_parts.append(" Distribution by severity:")
        for sev in ["critical", "high", "medium", "low"]:
            count = len(by_severity[sev])
            if count > 0:
                output_parts.append(f"  {severity_icons[sev]} {sev.upper()}: {count}")
        
        output_parts.append("")
        
        # Vulnerability type statistics
        if by_type:
            output_parts.append(" Distribution by vulnerability type:")
            for vtype, vfindings in sorted(by_type.items(), key=lambda x: -len(x[1])):
                output_parts.append(f"  - {vtype}: {len(vfindings)}")
        
        output_parts.append("")
        
        # Detailed findings (sorted by severity, showing most15)
        if findings:
            output_parts.append(" Key findings (Sort by severity):")
            shown = 0
            for sev in ["critical", "high", "medium", "low"]:
                for f in by_severity[sev][:5]:  # Maximum per level5a
                    if shown >= 15:
                        break
                    icon = severity_icons[f["severity"]]
                    output_parts.append(f"\n{icon} [{f['severity'].upper()}] {f['vulnerability_type']}")
                    output_parts.append(f"    {f['file_path']}:{f['line_number']}")
                    output_parts.append(f"    mode: {f['pattern_name']}")
                    output_parts.append(f"    code: {f['matched_line'][:80]}")
                    shown += 1
                if shown >= 15:
                    break
            
            if len(findings) > 15:
                output_parts.append(f"\n... Also {len(findings) - 15} discovery")
        
        # Suggested next steps
        output_parts.append("")
        output_parts.append(" Suggested next steps:")
        
        if by_severity["critical"]:
            output_parts.append("  1.  Prioritize processing CRITICAL Level issue - Use read_file in-depth analysis")
        if by_severity["high"]:
            output_parts.append("  2.  analysis HIGH Context and data flow for level issues")
        if files_with_issues:
            top_files = list(files_with_issues)[:3]
            output_parts.append(f"  3.  Focus on reviewing these documents: {', '.join(top_files)}")
        
        return ToolResult(
            success=True,
            data="\n".join(output_parts),
            metadata={
                "files_scanned": len(files_scanned),
                "files_with_issues": len(files_with_issues),
                "total_findings": len(findings),
                "by_severity": {k: len(v) for k, v in by_severity.items()},
                "by_type": {k: len(v) for k, v in by_type.items()},
                "findings": findings[:20],
                "high_risk_files": list(files_with_issues)[:10],
            }
        )


class QuickAuditInput(BaseModel):
    """Fast audit entry"""
    file_path: str = Field(description="File path to audit")
    deep_analysis: bool = Field(
        default=True,
        description="Whether to perform in-depth analysis (including contextual and data flow analysis)"
    )


class QuickAuditTool(AgentTool):
    """
    Quick file audit tool
    
    Conduct a comprehensive security audit of individual files, including:
    - pattern matching
    - contextual analysis
    - risk assessment
    - Repair suggestions
    """
    
    def __init__(self, project_root: str):
        super().__init__()
        self.project_root = project_root
    
    @property
    def name(self) -> str:
        return "quick_audit"
    
    @property
    def description(self) -> str:
        return """ Quick file audit tool - Comprehensive security analysis of individual files

When smart_scan After discovering high-risk files, use this tool to conduct an in-depth audit.

Function:
- Comprehensive pattern matching
- Code structure analysis
- Risk assessment and prioritization
- Specific fix suggestions

Usage example:
- {"file_path": "app/views.py", "deep_analysis": true}

Applicable scenarios:
- smart_scan High risk files discovered
- Suspicious code that requires detailed analysis
- Generate specific repair recommendations"""
    
    @property
    def args_schema(self):
        return QuickAuditInput
    
    async def _execute(
        self,
        file_path: str,
        deep_analysis: bool = True,
        **kwargs
    ) -> ToolResult:
        """Perform a quick audit"""
        full_path = os.path.join(self.project_root, file_path)
        
        # security check
        if not os.path.normpath(full_path).startswith(os.path.normpath(self.project_root)):
            return ToolResult(success=False, error="Security error: Path out of bounds")
        
        if not os.path.exists(full_path):
            return ToolResult(success=False, error=f"File does not exist: {file_path}")
        
        try:
            with open(full_path, 'r', encoding='utf-8', errors='ignore') as f:
                content = f.read()
        except Exception as e:
            return ToolResult(success=False, error=f"Failed to read file: {str(e)}")
        
        lines = content.split('\n')
        
        # Analyze results
        audit_result = {
            "file_path": file_path,
            "total_lines": len(lines),
            "findings": [],
            "code_metrics": {},
            "recommendations": [],
        }
        
        # code metrics
        audit_result["code_metrics"] = {
            "total_lines": len(lines),
            "non_empty_lines": len([l for l in lines if l.strip()]),
            "comment_lines": len([l for l in lines if l.strip().startswith(('#', '//', '/*', '*'))]),
        }
        
        # Perform pattern matching
        from .pattern_tool import PatternMatchTool
        pattern_tool = PatternMatchTool(self.project_root)
        
        # Scan using a complete pattern library
        for vuln_type, config in pattern_tool.PATTERNS.items():
            patterns_dict = config.get("patterns", {})
            
            # Detect language
            ext = os.path.splitext(file_path)[1].lower()
            lang_map = {".py": "python", ".js": "javascript", ".ts": "javascript", 
                       ".php": "php", ".java": "java", ".go": "go"}
            language = lang_map.get(ext)
            
            patterns_to_check = patterns_dict.get(language, [])
            patterns_to_check.extend(patterns_dict.get("_common", []))
            
            for pattern, pattern_name in patterns_to_check:
                try:
                    for i, line in enumerate(lines):
                        if re.search(pattern, line, re.IGNORECASE):
                            start = max(0, i - 2)
                            end = min(len(lines), i + 3)
                            context = '\n'.join(f"{start+j+1}: {lines[start+j]}" for j in range(end-start))
                            
                            finding = {
                                "vulnerability_type": vuln_type,
                                "pattern_name": pattern_name,
                                "severity": config.get("severity", "medium"),
                                "line_number": i + 1,
                                "matched_line": line.strip()[:150],
                                "context": context,
                                "description": config.get("description", ""),
                                "cwe_id": config.get("cwe_id", ""),
                            }
                            
                            # Deep analysis: Add fix suggestions
                            if deep_analysis:
                                finding["recommendation"] = self._get_recommendation(vuln_type)
                            
                            audit_result["findings"].append(finding)
                except re.error:
                    continue
        
        # Generate report
        return self._format_audit_report(audit_result)
    
    def _get_recommendation(self, vuln_type: str) -> str:
        """Get fix suggestions"""
        recommendations = {
            "sql_injection": "Use parameterized queries or ORM. For example: cursor.execute('SELECT * FROM users WHERE id = ?', (user_id,))",
            "command_injection": "avoid using shell=True, passing the command using a parameter list. Validate and sanitize all user input.",
            "xss": "Perform on all user input HTML Entity encoding. Use the template escaping function that comes with the framework.",
            "path_traversal": "Use whitelist to verify file paths. Make sure the path does not contain .. sequence. Use os.path.basename() Extract the file name.",
            "ssrf": "Verify URL Whitelist. No access to internal IP address and reserved address.",
            "hardcoded_secret": "Use environment variables or a key management service to store sensitive information.",
            "deserialization": "Avoid deserializing untrusted data. Use a safe serialization format such as JSON.",
            "weak_crypto": "Use SHA-256 or a stronger hashing algorithm. Use AES-256-GCM Encrypt.",
        }
        return recommendations.get(vuln_type, "Please manually review this snippet for security.")
    
    def _format_audit_report(self, audit_result: Dict) -> ToolResult:
        """Additional data"""
        findings = audit_result["findings"]
        
        output_parts = [
            f" Document audit report: {audit_result['file_path']}",
            "",
            f" Code statistics:",
            f"  - Total number of rows: {audit_result['code_metrics']['total_lines']}",
            f"  - valid code: {audit_result['code_metrics']['non_empty_lines']}",
            "",
        ]
        
        if not findings:
            output_parts.append(" No known security issues found")
        else:
            # Group by severity
            by_severity = {"critical": [], "high": [], "medium": [], "low": []}
            for f in findings:
                by_severity[f["severity"]].append(f)
            
            severity_icons = {"critical": "", "high": "", "medium": "", "low": ""}
            
            output_parts.append(f" discover {len(findings)} potential problem:")
            output_parts.append("")
            
            for sev in ["critical", "high", "medium", "low"]:
                for f in by_severity[sev]:
                    icon = severity_icons[sev]
                    output_parts.append(f"{icon} [{sev.upper()}] {f['vulnerability_type']}")
                    output_parts.append(f"    No. {f['line_number']} OK: {f['pattern_name']}")
                    output_parts.append(f"    code: {f['matched_line'][:80]}")
                    if f.get("cwe_id"):
                        output_parts.append(f"    CWE: {f['cwe_id']}")
                    if f.get("recommendation"):
                        output_parts.append(f"    Suggestions: {f['recommendation'][:100]}")
                    output_parts.append("")
        
        return ToolResult(
            success=True,
            data="\n".join(output_parts),
            metadata={
                "file_path": audit_result["file_path"],
                "findings_count": len(findings),
                "findings": findings,
                "code_metrics": audit_result["code_metrics"],
            }
        )
