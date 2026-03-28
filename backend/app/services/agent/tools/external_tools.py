"""
External security tool integration
Integrate Semgrep,Bandit,Gitleaks,TruffleHog,npm audit and other professional security tools
"""

import asyncio
import json
import logging
import os
import tempfile
import shutil
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field
from dataclasses import dataclass

from .base import AgentTool, ToolResult
from .sandbox_tool import SandboxManager

logger = logging.getLogger(__name__)


# ============ public helper function ============

def _smart_resolve_target_path(
    target_path: str, 
    project_root: str, 
    tool_name: str = "Tool"
) -> tuple[str, str, Optional[str]]:
    """
    Intelligent analysis of target paths
    
    Args:
        target_path: User/Agent path
        project_root: Project root directory (absolute path)
        tool_name: Tool name (for logging)
    
    Returns:
        (safe_target_path, host_check_path, error_msg)
        - safe_target_path: The safe path used within the container
        - host_check_path: Check path on host machine
        - error_msg: If there is an error, return an error message, otherwise None
    """
    # Get the project root directory name
    project_dir_name = os.path.basename(project_root.rstrip('/'))
    
    if target_path in (".", "", "./"):
        # Scan the entire project root directory and correspond within the container /workspace
        safe_target_path = "."
        host_check_path = project_root
    elif target_path == project_dir_name or target_path == f"./{project_dir_name}":
        #  Smart repair:Agent Maybe pass the project name as a subdirectory
        logger.info(f"[{tool_name}] Smart path repair: '{target_path}' -> '.' (Project root directory name: {project_dir_name})")
        safe_target_path = "."
        host_check_path = project_root
    else:
        # Relative path, need to verify whether it exists
        safe_target_path = target_path.lstrip("/") if target_path.startswith("/") else target_path
        host_check_path = os.path.join(project_root, safe_target_path)
        
        #  Smart fallback: if the path does not exist, try to scan the entire project
        if not os.path.exists(host_check_path):
            logger.warning(
                f"[{tool_name}] path '{target_path}' Does not exist in the project, automatically falls back to scanning the entire project "
                f"(project_root={project_root}, project_dir_name={project_dir_name})"
            )
            # Fallback to scanning the entire project
            safe_target_path = "."
            host_check_path = project_root
    
    # final inspection
    if not os.path.exists(host_check_path):
        error_msg = f"Target path does not exist: {target_path} (full path: {host_check_path})"
        logger.error(f"[{tool_name}] {error_msg}")
        return safe_target_path, host_check_path, error_msg
    
    return safe_target_path, host_check_path, None


# ============ Semgrep Tools ============

class SemgrepInput(BaseModel):
    """Semgrep Scan input"""
    target_path: str = Field(
        default=".",
        description="The path to scan.  Important: use '.' Scan the entire project (recommended), or use 'src/' and other subdirectories. Do not use project directory names such as 'PHP-Project'!"
    )
    rules: Optional[str] = Field(
        default="p/security-audit",
        description="ruleset: p/security-audit, p/owasp-top-ten, p/r2c-security-audit"
    )
    severity: Optional[str] = Field(
        default=None,
        description="filter severity: ERROR, WARNING, INFO"
    )
    max_results: int = Field(default=50, description="Maximum number of results returned")


class SemgrepTool(AgentTool):
    """
    Semgrep Static analysis tools
    
    Semgrep It is a fast, lightweight static analysis tool that supports multiple programming languages.
    Provides a rich security rule base that can detect various security vulnerabilities.
    
    Official ruleset:
    - p/security-audit: Comprehensive Security Audit
    - p/owasp-top-ten: OWASP Top 10 loopholes
    - p/r2c-security-audit: R2C Security audit rules
    - p/python: Python specific rules
    - p/javascript: JavaScript specific rules
    """
    
    AVAILABLE_RULESETS = [
        "p/security-audit",
        "p/owasp-top-ten",
        "p/r2c-security-audit",
        "p/python",
        "p/javascript",
        "p/typescript",
        "p/java",
        "p/go",
        "p/php",
        "p/ruby",
        "p/secrets",
        "p/sql-injection",
        "p/xss",
        "p/command-injection",
    ]
    
    def __init__(self, project_root: str, sandbox_manager: Optional["SandboxManager"] = None):
        super().__init__()
        #  Convert relative path to absolute path,Docker Requires absolute path
        self.project_root = os.path.abspath(project_root)
        #  Use shared SandboxManager Example to avoid repeated initialization
        self.sandbox_manager = sandbox_manager or SandboxManager()

    @property
    def name(self) -> str:
        return "semgrep_scan"
    
    @property
    def description(self) -> str:
        return """Use Semgrep Perform static security analysis.
Semgrep It is the industry's leading static analysis tool that supports 30+ a programming language.

 Important tips:
- target_path Use '.' Scan the entire project (recommended)
- Or use a subdirectory like 'src/','app/' Wait
- Do not use project directory names (such as 'PHP-Project','MyApp')!

Available rule sets:
- p/security-audit: Comprehensive security audit (recommended)
- p/owasp-top-ten: OWASP Top 10 Vulnerability detection
- p/secrets: Key leak detection
- p/sql-injection: SQL Injection detection

Usage scenarios:
- Fast and comprehensive code security scanning
- Detect common security vulnerability patterns"""
    
    @property
    def args_schema(self):
        return SemgrepInput
    
    async def _execute(
        self,
        target_path: str = ".",
        rules: str = "p/security-audit",
        severity: Optional[str] = None,
        max_results: int = 50,
        **kwargs
    ) -> ToolResult:
        """execute Semgrep Scan"""
        # ensure Docker Available
        await self.sandbox_manager.initialize()
        if not self.sandbox_manager.is_available:
            error_msg = f"Semgrep unavailable: {self.sandbox_manager.get_diagnosis()}"
            return ToolResult(
                success=False,
                data=error_msg,  #  Fix: Settings data field avoidance None
                error=error_msg
            )

        #  Smart path resolution using public functions
        safe_target_path, host_check_path, error_msg = _smart_resolve_target_path(
            target_path, self.project_root, "Semgrep"
        )
        if error_msg:
            return ToolResult(success=False, data=error_msg, error=error_msg)
        
        cmd = ["semgrep", "--json", "--quiet"]
        
        if rules == "auto":
            #  Fallback if user explicitly requests 'auto', but prefer security-audit
            cmd.extend(["--config", "p/security-audit"])
        elif rules.startswith("p/"):
            cmd.extend(["--config", rules])
        else:
            cmd.extend(["--config", rules])
        
        if severity:
            cmd.extend(["--severity", severity])
        
        # Within the container, paths are relative to /workspace
        cmd.append(safe_target_path)
        
        cmd_str = " ".join(cmd)
        
        try:
            result = await self.sandbox_manager.execute_tool_command(
                command=cmd_str,
                host_workdir=self.project_root,
                timeout=300,
                network_mode="bridge"  #  Semgrep Requires internet to download rules
            )

            #  Add debug log
            logger.info(f"[Semgrep] Execution result: success={result['success']}, exit_code={result['exit_code']}, "
                       f"stdout_len={len(result.get('stdout', ''))}, stderr_len={len(result.get('stderr', ''))}")
            if result.get('error'):
                logger.warning(f"[Semgrep] error message: {result['error']}")
            if result.get('stderr'):
                logger.warning(f"[Semgrep] stderr: {result['stderr'][:500]}")

            if not result["success"] and result["exit_code"] != 1:  # 1 means findings were found
                #  Enhancement: priority use stderr, secondly stdout, and finally use error Field
                stdout_preview = result.get('stdout', '')[:500]
                stderr_preview = result.get('stderr', '')[:500]
                error_msg = stderr_preview or stdout_preview or result.get('error') or "unknown error"
                logger.error(f"[Semgrep] Execution failed (exit_code={result['exit_code']}): {error_msg}")
                if stdout_preview:
                    logger.error(f"[Semgrep] stdout: {stdout_preview}")
                return ToolResult(
                    success=False,
                    data=f"Semgrep Execution failed (exit_code={result['exit_code']}): {error_msg}",
                    error=f"Semgrep Execution failed: {error_msg}",
                )

            # Parse results
            stdout = result.get('stdout', '')
            try:
                # try to start from stdout Find JSON
                json_start = stdout.find('{')
                logger.debug(f"[Semgrep] JSON starting position: {json_start}, stdout before200character: {stdout[:200]}")

                if json_start >= 0:
                    json_str = stdout[json_start:]
                    results = json.loads(json_str)
                    logger.info(f"[Semgrep] JSON Parsed successfully, results Quantity: {len(results.get('results', []))}")
                else:
                    logger.warning(f"[Semgrep] not found JSON Starter '{{', stdout: {stdout[:500]}")
                    results = {}
            except json.JSONDecodeError as e:
                error_msg = f"Unable to parse Semgrep output (location {e.pos}): {e.msg}"
                logger.error(f"[Semgrep] JSON Parsing failed: {error_msg}")
                logger.error(f"[Semgrep] before raw output500character: {stdout[:500]}")
                return ToolResult(
                    success=False,
                    data=error_msg,  #  Fix: Settings data field avoidance None
                    error=error_msg,
                )
            
            findings = results.get("results", [])[:max_results]
            
            if not findings:
                return ToolResult(
                    success=True,
                    data=f"Semgrep Scan completed, no security issues found (ruleset: {rules})",
                    metadata={"findings_count": 0, "rules": rules}
                )
            
            # Formatted output
            output_parts = [f" Semgrep Scan results (ruleset: {rules})\n"]
            output_parts.append(f"discover {len(findings)} questions:\n")
            
            severity_icons = {"ERROR": "", "WARNING": "", "INFO": ""}
            
            for i, finding in enumerate(findings[:max_results]):
                sev = finding.get("extra", {}).get("severity", "INFO")
                icon = severity_icons.get(sev, "")
                
                output_parts.append(f"\n{icon} [{sev}] {finding.get('check_id', 'unknown')}")
                output_parts.append(f"   File: {finding.get('path', '')}:{finding.get('start', {}).get('line', 0)}")
                output_parts.append(f"   news: {finding.get('extra', {}).get('message', '')[:200]}")
                
                # code snippet
                lines = finding.get("extra", {}).get("lines", "")
                if lines:
                    output_parts.append(f"   code: {lines[:150]}")
            
            return ToolResult(
                success=True,
                data="\n".join(output_parts),
                metadata={
                    "findings_count": len(findings),
                    "rules": rules,
                    "findings": findings[:10],
                }
            )
            
        except Exception as e:
            error_msg = f"Semgrep execution error: {str(e)}"
            return ToolResult(
                success=False,
                data=error_msg,  #  Fix: Settings data field avoidance None
                error=error_msg
            )


# ============ Bandit Tools (Python) ============

class BanditInput(BaseModel):
    """Bandit Scan input"""
    target_path: str = Field(
        default=".",
        description="The path to scan. Use '.' Scan the entire project (recommended), do not use the project directory name!"
    )
    severity: str = Field(default="medium", description="lowest severity: low, medium, high")
    confidence: str = Field(default="medium", description="lowest confidence level: low, medium, high")
    max_results: int = Field(default=50, description="Maximum number of results returned")


class BanditTool(AgentTool):
    """
    Bandit Python Security scanning tools
    
    Bandit is specifically used for Python Code security analysis tools,
    Can detect common Python Security issues such as:
    - hardcoded password
    - SQL Inject
    - command injection
    - Insecure random number generation
    - Unsafe deserialization
    """
    
    def __init__(self, project_root: str, sandbox_manager: Optional["SandboxManager"] = None):
        super().__init__()
        #  Convert relative path to absolute path,Docker Requires absolute path
        self.project_root = os.path.abspath(project_root)
        #  Use shared SandboxManager Example to avoid repeated initialization
        self.sandbox_manager = sandbox_manager or SandboxManager()

    @property
    def name(self) -> str:
        return "bandit_scan"
    
    @property
    def description(self) -> str:
        return """Use Bandit Scan Python Code security issues.
Bandit Yes Python Dedicated security analysis tools.

 Important tips: target_path Use '.' Scan the entire project, do not use the project directory name!

Test items:
- shell/SQL Inject
- hardcoded password
- Unsafe deserialization
- SSL/TLS question

only applies to Python project."""
    
    @property
    def args_schema(self):
        return BanditInput
    
    async def _execute(
        self,
        target_path: str = ".",
        severity: str = "medium",
        confidence: str = "medium",
        max_results: int = 50,
        **kwargs
    ) -> ToolResult:
        """execute Bandit Scan"""
        # ensure Docker Available
        await self.sandbox_manager.initialize()
        if not self.sandbox_manager.is_available:
            error_msg = f"Bandit unavailable: {self.sandbox_manager.get_diagnosis()}"
            return ToolResult(success=False, data=error_msg, error=error_msg)

        #  Smart path resolution using public functions
        safe_target_path, host_check_path, error_msg = _smart_resolve_target_path(
            target_path, self.project_root, "Bandit"
        )
        if error_msg:
            return ToolResult(success=False, data=error_msg, error=error_msg)

        # Build command
        severity_map = {"low": "l", "medium": "m", "high": "h"}
        confidence_map = {"low": "l", "medium": "m", "high": "h"}
        
        cmd = [
            "bandit", "-r", "-f", "json",
            "-ll" if severity == "low" else f"-l{severity_map.get(severity, 'm')}",
            f"-i{confidence_map.get(confidence, 'm')}",
            safe_target_path
        ]
        
        cmd_str = " ".join(cmd)
        
        try:
            result = await self.sandbox_manager.execute_tool_command(
                command=cmd_str,
                host_workdir=self.project_root,
                timeout=120
            )
            
            try:
                # find json in output
                json_start = result['stdout'].find('{')
                if json_start >= 0:
                    results = json.loads(result['stdout'][json_start:])
                else:
                    results = {}
            except json.JSONDecodeError:
                error_msg = f"Unable to parse Bandit output: {result['stdout'][:200]}"
                return ToolResult(success=False, data=error_msg, error=error_msg)
            
            findings = results.get("results", [])[:max_results]
            
            if not findings:
                return ToolResult(
                    success=True,
                    data="Bandit Scan completed, nothing found Python security issues",
                    metadata={"findings_count": 0}
                )
            
            output_parts = [" Bandit Python Security scan results\n"]
            output_parts.append(f"discover {len(findings)} questions:\n")
            
            severity_icons = {"HIGH": "", "MEDIUM": "", "LOW": ""}
            
            for finding in findings:
                sev = finding.get("issue_severity", "LOW")
                icon = severity_icons.get(sev, "")
                
                output_parts.append(f"\n{icon} [{sev}] {finding.get('test_id', '')}: {finding.get('test_name', '')}")
                output_parts.append(f"   File: {finding.get('filename', '')}:{finding.get('line_number', 0)}")
                output_parts.append(f"   news: {finding.get('issue_text', '')[:200]}")
                output_parts.append(f"   code: {finding.get('code', '')[:100]}")
            
            return ToolResult(
                success=True,
                data="\n".join(output_parts),
                metadata={"findings_count": len(findings), "findings": findings[:10]}
            )
            
        except Exception as e:
            error_msg = f"Bandit execution error: {str(e)}"
            return ToolResult(success=False, data=error_msg, error=error_msg)


# ============ Gitleaks Tools ============

class GitleaksInput(BaseModel):
    """Gitleaks Scan input"""
    target_path: str = Field(
        default=".",
        description="The path to scan. Use '.' Scan the entire project (recommended), do not use the project directory name!"
    )
    no_git: bool = Field(default=True, description="Not used git history, scan files only")
    max_results: int = Field(default=50, description="Maximum number of results returned")


class GitleaksTool(AgentTool):
    """
    Gitleaks Key leakage detection tool
    
    Gitleaks is a tool specifically designed to detect hardcoded keys in code.
    Can detect:
    - API Keys (AWS, GCP, Azure, GitHub, etc.)
    - private key (RSA, SSH, PGP)
    - Database credentials
    - OAuth tokens
    - JWT secrets
    """
    
    def __init__(self, project_root: str, sandbox_manager: Optional["SandboxManager"] = None):
        super().__init__()
        #  Convert relative path to absolute path,Docker Requires absolute path
        self.project_root = os.path.abspath(project_root)
        #  Use shared SandboxManager Example to avoid repeated initialization
        self.sandbox_manager = sandbox_manager or SandboxManager()

    @property
    def name(self) -> str:
        return "gitleaks_scan"
    
    @property
    def description(self) -> str:
        return """Use Gitleaks Detect key leaks in code.
Gitleaks It is a professional key detection tool that supports 150+ key type.

 Important tips: target_path Use '.' Scan the entire project, do not use the project directory name!

Detection type:
- AWS/GCP/Azure Credentials
- GitHub/GitLab Tokens
- private key (RSA, SSH, PGP)
- Database connection string
- JWT Secrets

It is recommended to use this tool in the early stages of code auditing."""
    
    @property
    def args_schema(self):
        return GitleaksInput
    
    async def _execute(
        self,
        target_path: str = ".",
        no_git: bool = True,
        max_results: int = 50,
        **kwargs
    ) -> ToolResult:
        """execute Gitleaks Scan"""
        # ensure Docker Available
        await self.sandbox_manager.initialize()
        if not self.sandbox_manager.is_available:
            error_msg = f"Gitleaks unavailable: {self.sandbox_manager.get_diagnosis()}"
            return ToolResult(success=False, data=error_msg, error=error_msg)

        #  Smart path resolution using public functions
        safe_target_path, host_check_path, error_msg = _smart_resolve_target_path(
            target_path, self.project_root, "Gitleaks"
        )
        if error_msg:
            return ToolResult(success=False, data=error_msg, error=error_msg)

        #  Fix: new version gitleaks Need to use --report-path output to file
        # Use /tmp Directory (tmpfs writable)
        cmd = [
            "gitleaks", "detect",
            "--source", safe_target_path,
            "--report-format", "json",
            "--report-path", "/tmp/gitleaks-report.json",
            "--exit-code", "0"  #  Do not return a non-zero exit code due to key discovery
        ]
        if no_git:
            cmd.append("--no-git")

        # execute gitleaks and read the report file
        cmd_str = " ".join(cmd) + " && cat /tmp/gitleaks-report.json"

        try:
            result = await self.sandbox_manager.execute_tool_command(
                command=cmd_str,
                host_workdir=self.project_root,
                timeout=180  #  Increase timeout
            )

            if result['exit_code'] != 0:
                #  Fix: Error message could be in error or stderr in
                error_msg = result.get('error') or result.get('stderr', '')[:300] or 'unknown error'
                return ToolResult(success=False, data=f"Gitleaks Execution failed: {error_msg}", error=f"Gitleaks Execution failed: {error_msg}")

            stdout = result['stdout']
            
            if not stdout.strip():
                return ToolResult(
                    success=True,
                    data=" Gitleaks Scan completed, no key leak found",
                    metadata={"findings_count": 0}
                )
            
            try:
                # Find JSON start
                json_start = stdout.find('[')
                if json_start >= 0:
                     findings = json.loads(stdout[json_start:])
                else:
                     findings = []
            except json.JSONDecodeError:
                findings = []
            
            if not findings:
                 return ToolResult(
                    success=True,
                    data=" Gitleaks Scan completed, no key leak found",
                    metadata={"findings_count": 0}
                )
            
            findings = findings[:max_results]
            
            output_parts = [" Gitleaks Key leak detection results\n"]
            output_parts.append(f" discover {len(findings)} Key leakage!\n")
            
            for i, finding in enumerate(findings):
                output_parts.append(f"\n [{i+1}] {finding.get('RuleID', 'unknown')}")
                output_parts.append(f"   Description: {finding.get('Description', '')}")
                output_parts.append(f"   File: {finding.get('File', '')}:{finding.get('StartLine', 0)}")
                
                # Partially masking the key
                secret = finding.get('Secret', '')
                if len(secret) > 8:
                    masked = secret[:4] + '*' * (len(secret) - 8) + secret[-4:]
                else:
                    masked = '*' * len(secret)
                output_parts.append(f"   key: {masked}")
            
            return ToolResult(
                success=True,
                data="\n".join(output_parts),
                metadata={
                    "findings_count": len(findings),
                    "findings": [
                        {"rule": f.get("RuleID"), "file": f.get("File"), "line": f.get("StartLine")}
                        for f in findings[:10]
                    ]
                }
            )
            
        except Exception as e:
            error_msg = f"Gitleaks execution error: {str(e)}"
            return ToolResult(success=False, data=error_msg, error=error_msg)


# ============ npm audit Tools ============

class NpmAuditInput(BaseModel):
    """npm audit Scan input"""
    target_path: str = Field(default=".", description="contains package.json directory")
    production_only: bool = Field(default=False, description="Scan production dependencies only")


class NpmAuditTool(AgentTool):
    """
    npm audit Dependency vulnerability scanning tools
    
    Scan Node.js Project dependency vulnerabilities, based on npm Official vulnerability database.
    """
    
    def __init__(self, project_root: str, sandbox_manager: Optional["SandboxManager"] = None):
        super().__init__()
        #  Convert relative path to absolute path,Docker Requires absolute path
        self.project_root = os.path.abspath(project_root)
        #  Use shared SandboxManager Example to avoid repeated initialization
        self.sandbox_manager = sandbox_manager or SandboxManager()

    @property
    def name(self) -> str:
        return "npm_audit"
    
    @property
    def description(self) -> str:
        return """Use npm audit Scan Node.js Project dependency vulnerabilities.
Based on npm Official vulnerability database to detect known dependency security issues.

Applicable to:
- contains package.json of Node.js Project
- Front-end project (React, Vue, Angular Wait)

Need to run first npm install Install dependencies."""
    
    @property
    def args_schema(self):
        return NpmAuditInput
    
    async def _execute(
        self,
        target_path: str = ".",
        production_only: bool = False,
        **kwargs
    ) -> ToolResult:
        """execute npm audit"""
        # ensure Docker Available
        await self.sandbox_manager.initialize()
        if not self.sandbox_manager.is_available:
            error_msg = f"npm audit unavailable: {self.sandbox_manager.get_diagnosis()}"
            return ToolResult(success=False, data=error_msg, error=error_msg)

        # Here's target_path is relative to project_root of
        # Prevent empty paths
        safe_target_path = target_path if not target_path.startswith("/") else target_path.lstrip("/")
        if not safe_target_path:
            safe_target_path = "."
            
        full_path = os.path.normpath(os.path.join(self.project_root, target_path))
        
        # Host pre-check
        package_json = os.path.join(full_path, "package.json")
        if not os.path.exists(package_json):
            error_msg = f"not found package.json: {target_path}"
            return ToolResult(
                success=False,
                data=error_msg,
                error=error_msg,
            )
        
        cmd = ["npm", "audit", "--json"]
        if production_only:
            cmd.append("--production")
        
        # Combined commands: cd Go to the target directory and execute
        cmd_str = f"cd {safe_target_path} && {' '.join(cmd)}"
        
        try:
            # The original response information returned by the server
            proxy_env = {
                "HTTPS_PROXY": "",
                "HTTP_PROXY": "",
                "https_proxy": "",
                "http_proxy": ""
            }
            
            result = await self.sandbox_manager.execute_tool_command(
                command=cmd_str,
                host_workdir=self.project_root,
                timeout=120,
                network_mode="bridge",
                env=proxy_env
            )
            
            try:
                # npm audit json starts with {
                json_start = result['stdout'].find('{')
                if json_start >= 0:
                    results = json.loads(result['stdout'][json_start:])
                else:
                    return ToolResult(success=True, data=f"npm audit Output is empty or malformed: {result['stdout'][:100]}")
            except json.JSONDecodeError:
                return ToolResult(success=True, data=f"npm audit Output format error")
            
            vulnerabilities = results.get("vulnerabilities", {})
            
            if not vulnerabilities:
                return ToolResult(
                    success=True,
                    data=" npm audit Completed, no dependency vulnerabilities found",
                    metadata={"findings_count": 0}
                )
            
            output_parts = [" npm audit Dependency vulnerability scan results\n"]
            
            severity_counts = {"critical": 0, "high": 0, "moderate": 0, "low": 0}
            for name, vuln in vulnerabilities.items():
                severity = vuln.get("severity", "low")
                severity_counts[severity] = severity_counts.get(severity, 0) + 1
            
            output_parts.append(f"Vulnerability statistics:  Critical: {severity_counts['critical']},  High: {severity_counts['high']},  Moderate: {severity_counts['moderate']},  Low: {severity_counts['low']}\n")
            
            severity_icons = {"critical": "", "high": "", "moderate": "", "low": ""}
            
            for name, vuln in list(vulnerabilities.items())[:20]:
                sev = vuln.get("severity", "low")
                icon = severity_icons.get(sev, "")
                output_parts.append(f"\n{icon} [{sev.upper()}] {name}")
                output_parts.append(f"   version range: {vuln.get('range', 'unknown')}")
                
                via = vuln.get("via", [])
                if via and isinstance(via[0], dict):
                    output_parts.append(f"   Source: {via[0].get('title', '')[:100]}")
            
            return ToolResult(
                success=True,
                data="\n".join(output_parts),
                metadata={
                    "findings_count": len(vulnerabilities),
                    "severity_counts": severity_counts,
                }
            )
            
        except Exception as e:
            error_msg = f"npm audit Error: {str(e)}"
            return ToolResult(success=False, data=error_msg, error=error_msg)


# ============ Safety Tools (Python Depend on) ============

class SafetyInput(BaseModel):
    """Safety Scan input"""
    requirements_file: str = Field(default="requirements.txt", description="requirements file path")


class SafetyTool(AgentTool):
    """
    Safety Python Dependency vulnerability scanning tools
    
    Check Python Known security vulnerabilities in dependencies.
    """
    
    def __init__(self, project_root: str, sandbox_manager: Optional["SandboxManager"] = None):
        super().__init__()
        #  Convert relative path to absolute path,Docker Requires absolute path
        self.project_root = os.path.abspath(project_root)
        #  Use shared SandboxManager Example to avoid repeated initialization
        self.sandbox_manager = sandbox_manager or SandboxManager()

    @property
    def name(self) -> str:
        return "safety_scan"
    
    @property
    def description(self) -> str:
        return """Use Safety Scan Python Dependent security vulnerabilities.
Based on PyUp.io The vulnerability database detects known dependency security issues.

Applicable to:
- contains requirements.txt of Python Project
- Pipenv Project (Pipfile.lock)
- Poetry Project (poetry.lock)"""
    
    @property
    def args_schema(self):
        return SafetyInput
    
    async def _execute(
        self,
        requirements_file: str = "requirements.txt",
        **kwargs
    ) -> ToolResult:
        """execute Safety Scan"""
        # ensure Docker Available
        await self.sandbox_manager.initialize()
        if not self.sandbox_manager.is_available:
            error_msg = f"Safety unavailable: {self.sandbox_manager.get_diagnosis()}"
            return ToolResult(success=False, data=error_msg, error=error_msg)

        full_path = os.path.join(self.project_root, requirements_file)
        if not os.path.exists(full_path):
            error_msg = f"Dependency files not found: {requirements_file}"
            return ToolResult(success=False, data=error_msg, error=error_msg)
            
        # commands
        # requirements_file relative path inside container is just requirements_file (assuming it's relative to root)
        # If requirements_file is absolute, we need to make it relative.
        # But for security, `requirements_file` should be relative to project_root.
        safe_req_file = requirements_file if not requirements_file.startswith("/") else requirements_file.lstrip("/")

        cmd = ["safety", "check", "-r", safe_req_file, "--json"]
        cmd_str = " ".join(cmd)
        
        try:
            result = await self.sandbox_manager.execute_tool_command(
                command=cmd_str,
                host_workdir=self.project_root,
                timeout=120
            )
            
            stdout = result['stdout']
            try:
                # Safety Output JSON The format may vary between versions
                # find first { or [
                start_idx = -1
                for i, char in enumerate(stdout):
                    if char in ['{', '[']:
                        start_idx = i
                        break
                
                if start_idx >= 0:
                     output_json = stdout[start_idx:]
                     if "No known security" in output_json:
                          return ToolResult(
                            success=True,
                            data=" Safety Scan completed, nothing found Python dependency vulnerability",
                            metadata={"findings_count": 0}
                        )
                     results = json.loads(output_json)
                else:
                     return ToolResult(success=True, data=f"Safety output:\n{stdout[:1000]}")

            except:
                return ToolResult(success=True, data=f"Safety Output parsing failed:\n{stdout[:1000]}")
            
            vulnerabilities = results if isinstance(results, list) else results.get("vulnerabilities", [])
            
            if not vulnerabilities:
                return ToolResult(
                    success=True,
                    data=" Safety Scan completed, nothing found Python dependency vulnerability",
                    metadata={"findings_count": 0}
                )
            
            output_parts = [" Safety Python Dependency vulnerability scan results\n"]
            output_parts.append(f"discover {len(vulnerabilities)} loophole:\n")
            
            for vuln in vulnerabilities[:20]:
                if isinstance(vuln, list) and len(vuln) >= 4:
                    output_parts.append(f"\n {vuln[0]} ({vuln[1]})")
                    output_parts.append(f"   loopholes ID: {vuln[4] if len(vuln) > 4 else 'N/A'}")
                    output_parts.append(f"   Description: {vuln[3][:200] if len(vuln) > 3 else ''}")
            
            return ToolResult(
                success=True,
                data="\n".join(output_parts),
                metadata={"findings_count": len(vulnerabilities)}
            )
            
        except Exception as e:
            error_msg = f"Safety execution error: {str(e)}"
            return ToolResult(success=False, data=error_msg, error=error_msg)


# ============ TruffleHog Tools ============

class TruffleHogInput(BaseModel):
    """TruffleHog Scan input"""
    target_path: str = Field(
        default=".",
        description="The path to scan. Use '.' Scan the entire project (recommended), do not use the project directory name!"
    )
    only_verified: bool = Field(default=False, description="Show only verified keys")


class TruffleHogTool(AgentTool):
    """
    TruffleHog Deep key scanning tool
    
    TruffleHog Can detect code and Git Key leaks in history,
    and can verify that the key is still valid.
    """
    
    def __init__(self, project_root: str, sandbox_manager: Optional["SandboxManager"] = None):
        super().__init__()
        #  Convert relative path to absolute path,Docker Requires absolute path
        self.project_root = os.path.abspath(project_root)
        #  Use shared SandboxManager Example to avoid repeated initialization
        self.sandbox_manager = sandbox_manager or SandboxManager()

    @property
    def name(self) -> str:
        return "trufflehog_scan"
    
    @property
    def description(self) -> str:
        return """Use TruffleHog Perform a deep key scan.

 Important tips: target_path Use '.' Scan the entire project, do not use the project directory name!

Features:
- support 700+ key type
- Can verify that the key is still valid
- High accuracy, low false alarms

Suggestions and Gitleaks used together."""
    
    @property
    def args_schema(self):
        return TruffleHogInput
    
    async def _execute(
        self,
        target_path: str = ".",
        only_verified: bool = False,
        **kwargs
    ) -> ToolResult:
        """execute TruffleHog Scan"""
        # ensure Docker Available
        await self.sandbox_manager.initialize()
        if not self.sandbox_manager.is_available:
            error_msg = f"TruffleHog unavailable: {self.sandbox_manager.get_diagnosis()}"
            return ToolResult(success=False, data=error_msg, error=error_msg)

        #  Smart path resolution using public functions
        safe_target_path, host_check_path, error_msg = _smart_resolve_target_path(
            target_path, self.project_root, "TruffleHog"
        )
        if error_msg:
            return ToolResult(success=False, data=error_msg, error=error_msg)

        cmd = ["trufflehog", "filesystem", safe_target_path, "--json"]
        if only_verified:
            cmd.append("--only-verified")
        
        cmd_str = " ".join(cmd)
        
        try:
            result = await self.sandbox_manager.execute_tool_command(
                command=cmd_str,
                host_workdir=self.project_root,
                timeout=180
            )
            
            stdout = result['stdout']
            
            if not stdout.strip():
                return ToolResult(
                    success=True,
                    data=" TruffleHog Scan completed, no key leak found",
                    metadata={"findings_count": 0}
                )
            
            # TruffleHog Output one per line JSON object
            findings = []
            for line in stdout.strip().split('\n'):
                if line.strip():
                    try:
                        findings.append(json.loads(line))
                    except:
                        pass
            
            if not findings:
                return ToolResult(
                    success=True,
                    data=" TruffleHog Scan completed, no key leak found",
                    metadata={"findings_count": 0}
                )
            
            output_parts = [" TruffleHog Key scan results\n"]
            output_parts.append(f" discover {len(findings)} Key leakage!\n")
            
            for i, finding in enumerate(findings[:20]):
                verified = " Verified valid" if finding.get("Verified") else " Not verified"
                output_parts.append(f"\n [{i+1}] {finding.get('DetectorName', 'unknown')} - {verified}")
                output_parts.append(f"   File: {finding.get('SourceMetadata', {}).get('Data', {}).get('Filesystem', {}).get('file', '')}")
            
            return ToolResult(
                success=True,
                data="\n".join(output_parts),
                metadata={"findings_count": len(findings)}
            )
            
        except Exception as e:
            error_msg = f"TruffleHog execution error: {str(e)}"
            return ToolResult(success=False, data=error_msg, error=error_msg)


# ============ OSV-Scanner Tools ============

class OSVScannerInput(BaseModel):
    """OSV-Scanner Scan input"""
    target_path: str = Field(
        default=".",
        description="The path to scan. Use '.' Scan the entire project (recommended), do not use the project directory name!"
    )


class OSVScannerTool(AgentTool):
    """
    OSV-Scanner Open source vulnerability scanning tool
    
    Google Open source vulnerability scanning tool, use OSV database.
    Supports multiple package managers and lock files.
    """
    
    def __init__(self, project_root: str, sandbox_manager: Optional["SandboxManager"] = None):
        super().__init__()
        #  Convert relative path to absolute path,Docker Requires absolute path
        self.project_root = os.path.abspath(project_root)
        #  Use shared SandboxManager Example to avoid repeated initialization
        self.sandbox_manager = sandbox_manager or SandboxManager()

    @property
    def name(self) -> str:
        return "osv_scan"
    
    @property
    def description(self) -> str:
        return """Use OSV-Scanner Scan for open source dependency vulnerabilities.
Google Open source vulnerability scanning tool.

 Important tips: target_path Use '.' Scan the entire project, do not use the project directory name!

support:
- package.json (npm)
- requirements.txt (Python)
- go.mod (Go)
- Cargo.lock (Rust)
- pom.xml (Maven)
- composer.lock (PHP)"""
    
    @property
    def args_schema(self):
        return OSVScannerInput
    
    async def _execute(
        self,
        target_path: str = ".",
        **kwargs
    ) -> ToolResult:
        """execute OSV-Scanner"""
        # ensure Docker Available
        await self.sandbox_manager.initialize()
        if not self.sandbox_manager.is_available:
            error_msg = f"OSV-Scanner unavailable: {self.sandbox_manager.get_diagnosis()}"
            return ToolResult(success=False, data=error_msg, error=error_msg)

        #  Smart path resolution using public functions
        safe_target_path, host_check_path, error_msg = _smart_resolve_target_path(
            target_path, self.project_root, "OSV-Scanner"
        )
        if error_msg:
            return ToolResult(success=False, data=error_msg, error=error_msg)

        # OSV-Scanner
        cmd = ["osv-scanner", "--json", "-r", safe_target_path]
        cmd_str = " ".join(cmd)
        
        try:
            result = await self.sandbox_manager.execute_tool_command(
                command=cmd_str,
                host_workdir=self.project_root,
                timeout=120
            )
            
            stdout = result['stdout']
            
            try:
                results = json.loads(stdout)
            except:
                if "no package sources found" in stdout.lower():
                    return ToolResult(success=True, data="OSV-Scanner: Scannable package file not found")
                return ToolResult(success=True, data=f"OSV-Scanner output:\n{stdout[:1000]}")
            
            vulns = results.get("results", [])
            
            if not vulns:
                return ToolResult(
                    success=True,
                    data=" OSV-Scanner Scan completed, no dependency vulnerabilities found",
                    metadata={"findings_count": 0}
                )
            
            total_vulns = sum(len(r.get("vulnerabilities", [])) for r in vulns)
            
            output_parts = [" OSV-Scanner Open source vulnerability scan results\n"]
            output_parts.append(f"discover {total_vulns} loophole:\n")
            
            for result in vulns[:10]:
                source = result.get("source", {}).get("path", "unknown")
                for vuln in result.get("vulnerabilities", [])[:5]:
                    vuln_id = vuln.get("id", "")
                    summary = vuln.get("summary", "")[:100]
                    output_parts.append(f"\n {vuln_id}")
                    output_parts.append(f"   Source: {source}")
                    output_parts.append(f"   Description: {summary}")
            
            return ToolResult(
                success=True,
                data="\n".join(output_parts),
                metadata={"findings_count": total_vulns}
            )
            
        except Exception as e:
            error_msg = f"OSV-Scanner execution error: {str(e)}"
            return ToolResult(success=False, data=error_msg, error=error_msg)


# ============ Export all tools ============

__all__ = [
    "SemgrepTool",
    "BanditTool",
    "GitleaksTool",
    "NpmAuditTool",
    "SafetyTool",
    "TruffleHogTool",
    "OSVScannerTool",
]

