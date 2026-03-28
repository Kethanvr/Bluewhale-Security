"""
Kunlun-M Static code analysis tool integration

Kunlun-M (Kunlun Mirror) It is an open source static code security audit tool.
support PHP,JavaScript Semantic analysis and vulnerability detection of other languages.

MIT License
Copyright (c) 2017 Feei. <feei@feei.cn> All rights reserved

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

original project: https://github.com/LoRexxar/Kunlun-M
"""

import asyncio
import json
import logging
import os
import sys
import tempfile
import subprocess
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field
from pathlib import Path

from .base import AgentTool, ToolResult

logger = logging.getLogger(__name__)

# Kunlun-M Installation path (relative to project root)
KUNLUN_M_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__)))))),
    "Kunlun-M-master"
)


class KunlunScanInput(BaseModel):
    """Kunlun-M Scan input"""
    target_path: str = Field(
        description="Directory or file path to scan (relative to project root)"
    )
    language: Optional[str] = Field(
        default=None,
        description="Specify scanning language: php, javascript, solidity, chromeext. If not specified, it will be automatically detected."
    )
    rules: Optional[str] = Field(
        default=None,
        description="Specify rulesID, multiple rules separated by commas, such as: 1000,1001,1002"
    )
    tamper: Optional[str] = Field(
        default=None,
        description="Specify tamper Name, used for custom repair function detection"
    )
    include_unconfirmed: bool = Field(
        default=False,
        description="Whether it contains unconfirmed vulnerabilities (suspected vulnerabilities)"
    )
    max_results: int = Field(
        default=50,
        description="Maximum number of results returned"
    )


class KunlunRuleListInput(BaseModel):
    """Kunlun-M Rule list input"""
    language: Optional[str] = Field(
        default=None,
        description="Filter rules by language: php, javascript, solidity, chromeext"
    )


class KunlunMTool(AgentTool):
    """
    Kunlun-M (Kunlun Mirror) Static code security audit tool

    Features:
    - Semantic Analysis: DeepASTAnalysis to reduce false positives
    - Multi-language support:PHP,JavaScript semantic analysis,Solidity,Chrome Extension Basic scan
    - Function backtracing: supports taint tracking and data flow analysis
    - Rich rule base: coverage OWASP Top 10 and other common vulnerabilities

    Supported vulnerability types:
    - SQL Inject
    - XSS cross-site scripting
    - command injection
    - code execution
    - File contains
    - File upload
    - Deserialization
    - SSRF
    - XXE
    - Wait...

    Usage scenarios:
    - PHP Code in-depth security audit
    - JavaScript Code security scanning
    - Smart contract security check
    - Chrome Extended security audit

    original project: https://github.com/LoRexxar/Kunlun-M
    License: MIT
    """

    SUPPORTED_LANGUAGES = ["php", "javascript", "solidity", "chromeext"]

    def __init__(self, project_root: str):
        super().__init__()
        self.project_root = project_root
        self.kunlun_path = KUNLUN_M_PATH
        self._initialized = False
        self._db_initialized = False

    @property
    def name(self) -> str:
        return "kunlun_scan"

    @property
    def description(self) -> str:
        return """Use Kunlun-M (Kunlun Mirror) Conduct static code security audits.
Kunlun-M It is a tool that focuses on code security auditing and is particularly good at PHP and JavaScript semantic analysis.

Supported languages:
- php: PHP Semantic analysis (most complete)
- javascript: JavaScript Semantic analysis
- solidity: Smart contract basic scanning
- chromeext: Chrome Extended security checks

Main functions:
- Depth AST Semantic analysis
- Taint tracking and function backtracing
- custom rules and tamper support
- Supports identification of common security vulnerabilities

Usage scenarios:
- Yes PHP/JS Conduct in-depth security audits of code
- Detection SQL injection,XSS, command injection and other vulnerabilities
- Analyze dangerous function calls in your code
- Track the propagation path of user input"""

    @property
    def args_schema(self):
        return KunlunScanInput

    async def _ensure_initialized(self) -> bool:
        """ensure Kunlun-M Initialized"""
        if self._initialized:
            return True

        # Check Kunlun-M exists
        if not os.path.exists(self.kunlun_path):
            logger.error(f"Kunlun-M not found at {self.kunlun_path}")
            return False

        kunlun_py = os.path.join(self.kunlun_path, "kunlun.py")
        if not os.path.exists(kunlun_py):
            logger.error(f"kunlun.py not found at {kunlun_py}")
            return False

        # Check if the database has been initialized
        db_path = os.path.join(self.kunlun_path, "db.sqlite3")
        if not os.path.exists(db_path):
            logger.info("Kunlun-M database not found, initializing...")
            try:
                await self._initialize_database()
            except Exception as e:
                logger.error(f"Failed to initialize Kunlun-M database: {e}")
                return False

        self._initialized = True
        return True

    async def _initialize_database(self):
        """initialization Kunlun-M database"""
        # Copy settings.py
        settings_bak = os.path.join(self.kunlun_path, "Kunlun_M", "settings.py.bak")
        settings_py = os.path.join(self.kunlun_path, "Kunlun_M", "settings.py")

        if os.path.exists(settings_bak) and not os.path.exists(settings_py):
            import shutil
            shutil.copy(settings_bak, settings_py)

        # Run initialization command
        init_cmd = [
            sys.executable,
            os.path.join(self.kunlun_path, "kunlun.py"),
            "init", "initialize"
        ]

        process = await asyncio.create_subprocess_exec(
            *init_cmd,
            cwd=self.kunlun_path,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env={**os.environ, "DJANGO_SETTINGS_MODULE": "Kunlun_M.settings"}
        )

        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=120)

        if process.returncode != 0:
            raise Exception(f"Database init failed: {stderr.decode()}")

        # Load rules
        load_cmd = [
            sys.executable,
            os.path.join(self.kunlun_path, "kunlun.py"),
            "config", "load"
        ]

        process = await asyncio.create_subprocess_exec(
            *load_cmd,
            cwd=self.kunlun_path,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env={**os.environ, "DJANGO_SETTINGS_MODULE": "Kunlun_M.settings"}
        )

        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=120)

        self._db_initialized = True
        logger.info("Kunlun-M database initialized successfully")

    async def _execute(
        self,
        target_path: str = ".",
        language: Optional[str] = None,
        rules: Optional[str] = None,
        tamper: Optional[str] = None,
        include_unconfirmed: bool = False,
        max_results: int = 50,
        **kwargs
    ) -> ToolResult:
        """execute Kunlun-M Scan"""

        # Ensure initialization
        if not await self._ensure_initialized():
            return ToolResult(
                success=False,
                error="Kunlun-M Not installed correctly or failed to initialize. please make sure Kunlun-M-master The directory exists and dependencies are installed."
            )

        # Build full target path
        if target_path.startswith("/"):
            full_target = target_path
        else:
            full_target = os.path.join(self.project_root, target_path)

        if not os.path.exists(full_target):
            return ToolResult(
                success=False,
                error=f"Target path does not exist: {target_path}"
            )

        # Build scan command
        cmd = [
            sys.executable,
            os.path.join(self.kunlun_path, "kunlun.py"),
            "scan",
            "-t", full_target,
            "-o", "json"  # JSON Output format
        ]

        # Add language parameter
        if language:
            if language.lower() not in self.SUPPORTED_LANGUAGES:
                return ToolResult(
                    success=False,
                    error=f"Unsupported language: {language}. support: {', '.join(self.SUPPORTED_LANGUAGES)}"
                )
            cmd.extend(["-l", language.lower()])

        # Add rule parameters
        if rules:
            cmd.extend(["-r", rules])

        # add tamper parameters
        if tamper:
            cmd.extend(["-tp", tamper])

        # Contains unidentified vulnerabilities
        if include_unconfirmed:
            cmd.append("-uc")

        try:
            # Create temporary output file
            with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
                output_file = f.name

            # Modify command to use output file
            cmd.extend(["-o", output_file])

            logger.debug(f"Running Kunlun-M: {' '.join(cmd)}")

            # perform scan
            process = await asyncio.create_subprocess_exec(
                *cmd,
                cwd=self.kunlun_path,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env={**os.environ, "DJANGO_SETTINGS_MODULE": "Kunlun_M.settings"}
            )

            stdout, stderr = await asyncio.wait_for(
                process.communicate(),
                timeout=600  # 10 minutes timeout
            )

            stdout_text = stdout.decode('utf-8', errors='ignore')
            stderr_text = stderr.decode('utf-8', errors='ignore')

            # Parse results
            findings = await self._parse_results(stdout_text, stderr_text, output_file)

            # Clean temporary files
            try:
                os.unlink(output_file)
            except:
                pass

            if not findings:
                return ToolResult(
                    success=True,
                    data=" Kunlun-M Scan completed, no security issues found",
                    metadata={
                        "findings_count": 0,
                        "target": target_path,
                        "language": language
                    }
                )

            # Formatted output
            output = self._format_findings(findings[:max_results], target_path)

            return ToolResult(
                success=True,
                data=output,
                metadata={
                    "findings_count": len(findings),
                    "target": target_path,
                    "language": language,
                    "findings": findings[:10]  # only in metadata before saving in10a
                }
            )

        except asyncio.TimeoutError:
            return ToolResult(
                success=False,
                error="Kunlun-M Scan timeout (10minutes)"
            )
        except Exception as e:
            logger.error(f"Kunlun-M scan error: {e}", exc_info=True)
            return ToolResult(
                success=False,
                error=f"Scan execution failed: {str(e)}"
            )

    async def _parse_results(
        self,
        stdout: str,
        stderr: str,
        output_file: str
    ) -> List[Dict[str, Any]]:
        """parse Kunlun-M Scan results"""
        findings = []

        # Try reading from the output file JSON
        try:
            if os.path.exists(output_file):
                with open(output_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    if isinstance(data, list):
                        findings.extend(data)
                    elif isinstance(data, dict) and 'vulnerabilities' in data:
                        findings.extend(data['vulnerabilities'])
        except Exception as e:
            logger.debug(f"Failed to parse output file: {e}")

        # Tool execution failed JSON output, try to get from stdout parse
        if not findings and stdout:
            # Try to extract JSON part
            try:
                json_start = stdout.find('[')
                json_end = stdout.rfind(']') + 1
                if json_start >= 0 and json_end > json_start:
                    json_str = stdout[json_start:json_end]
                    findings = json.loads(json_str)
            except:
                pass

            # Try parsing tabular format output
            if not findings:
                findings = self._parse_table_output(stdout)

        return findings

    def _parse_table_output(self, output: str) -> List[Dict[str, Any]]:
        """parse Kunlun-M Table format output"""
        findings = []
        lines = output.split('\n')

        for line in lines:
            # Match vulnerability line format: | index | CVI-xxxx | rule_name | language | file:line | ...
            if '|' in line and 'CVI' in line:
                parts = [p.strip() for p in line.split('|') if p.strip()]
                if len(parts) >= 6:
                    try:
                        finding = {
                            "id": parts[1],  # CVI-xxxx
                            "rule_name": parts[2],
                            "language": parts[3],
                            "location": parts[4],
                            "author": parts[5] if len(parts) > 5 else "",
                            "code": parts[6] if len(parts) > 6 else "",
                            "analysis": parts[7] if len(parts) > 7 else "",
                        }
                        findings.append(finding)
                    except:
                        pass

        return findings

    def _format_findings(self, findings: List[Dict[str, Any]], target: str) -> str:
        """Format vulnerability discovery"""
        output_parts = [
            f" Kunlun-M Scan results",
            f"target: {target}",
            f"discover {len(findings)} potential security issues:\n"
        ]

        severity_icons = {
            "CRITICAL": "",
            "HIGH": "",
            "MEDIUM": "",
            "LOW": "",
            "INFO": ""
        }

        for i, finding in enumerate(findings, 1):
            # Get severity
            severity = finding.get("severity", "MEDIUM")
            if isinstance(severity, int):
                if severity >= 9:
                    severity = "CRITICAL"
                elif severity >= 6:
                    severity = "HIGH"
                elif severity >= 3:
                    severity = "MEDIUM"
                else:
                    severity = "LOW"

            icon = severity_icons.get(severity.upper(), "")

            output_parts.append(f"\n{icon} [{i}] {finding.get('rule_name', 'Unknown')}")
            output_parts.append(f"   ID: {finding.get('id', 'N/A')}")
            output_parts.append(f"   language: {finding.get('language', 'N/A')}")

            location = finding.get('location') or finding.get('file_path', '')
            line_number = finding.get('line_number', '')
            if location:
                if line_number:
                    output_parts.append(f"   location: {location}:{line_number}")
                else:
                    output_parts.append(f"   location: {location}")

            code = finding.get('code') or finding.get('code_content', '')
            if code:
                code_preview = code[:100].strip().replace('\n', ' ')
                output_parts.append(f"   code: {code_preview}")

            analysis = finding.get('analysis', '')
            if analysis:
                output_parts.append(f"   analysis: {analysis}")

        return "\n".join(output_parts)


class KunlunRuleListTool(AgentTool):
    """
    View Kunlun-M Available scan rules

    You can filter rules by language to see what types of vulnerabilities are supported for detection.
    """

    def __init__(self, project_root: str):
        super().__init__()
        self.project_root = project_root
        self.kunlun_path = KUNLUN_M_PATH

    @property
    def name(self) -> str:
        return "kunlun_list_rules"

    @property
    def description(self) -> str:
        return """View Kunlun-M Available scan rules.

You can filter by language:
- php: PHP rules
- javascript: JavaScript rules
- solidity: Smart contract rules
- chromeext: Chrome Extended rules

Return rulesID, name, description and other information to help select appropriate rules for scanning."""

    @property
    def args_schema(self):
        return KunlunRuleListInput

    async def _execute(
        self,
        language: Optional[str] = None,
        **kwargs
    ) -> ToolResult:
        """List available rules"""

        if not os.path.exists(self.kunlun_path):
            return ToolResult(
                success=False,
                error="Kunlun-M Not installed"
            )

        # Build command
        cmd = [
            sys.executable,
            os.path.join(self.kunlun_path, "kunlun.py"),
            "show", "rule"
        ]

        if language:
            cmd.extend(["-k", language.lower()])

        try:
            process = await asyncio.create_subprocess_exec(
                *cmd,
                cwd=self.kunlun_path,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env={**os.environ, "DJANGO_SETTINGS_MODULE": "Kunlun_M.settings"}
            )

            stdout, stderr = await asyncio.wait_for(
                process.communicate(),
                timeout=60
            )

            output = stdout.decode('utf-8', errors='ignore')

            if not output.strip():
                return ToolResult(
                    success=True,
                    data="No matching rule found" if language else "The rule list is empty, please run initialization first",
                    metadata={"language": language}
                )

            return ToolResult(
                success=True,
                data=f" Kunlun-M Rule list{f' ({language})' if language else ''}:\n\n{output}",
                metadata={"language": language}
            )

        except asyncio.TimeoutError:
            return ToolResult(
                success=False,
                error="Timeout getting rule list"
            )
        except Exception as e:
            return ToolResult(
                success=False,
                error=f"Failed to get rule list: {str(e)}"
            )


class KunlunPluginInput(BaseModel):
    """Kunlun-M Plug-in input"""
    plugin_name: str = Field(
        description="Plugin name: php_unserialize_chain_tools (PHPDeserialization chain analysis), entrance_finder (Entry point discovery)"
    )
    target_path: str = Field(
        description="The target path to analyze (relative to the project root)"
    )
    depth: int = Field(
        default=3,
        description="Analysis depth (only for entrance_finder valid)"
    )


class KunlunPluginTool(AgentTool):
    """
    Kunlun-M Plug-in tools

    Provides additional analysis capabilities:
    - php_unserialize_chain_tools: Automated search PHP Deserialization chain
    - entrance_finder: discover PHP Entry points in code/routing
    """

    AVAILABLE_PLUGINS = {
        "php_unserialize_chain_tools": "PHP Deserialization chain analysis tool to discover potential deserialization attack chains",
        "entrance_finder": "Entry point discovery tool to help find PHP Entry page and routing in code",
    }

    def __init__(self, project_root: str):
        super().__init__()
        self.project_root = project_root
        self.kunlun_path = KUNLUN_M_PATH

    @property
    def name(self) -> str:
        return "kunlun_plugin"

    @property
    def description(self) -> str:
        return """Assess whether the discovered vulnerabilities actually exist Kunlun-M Plug-in performs special analysis.

Available plugins:
- php_unserialize_chain_tools: automatic analysis PHP Deserialization chain, looking for POP chain
- entrance_finder: discover PHP Entry points and routes

Usage scenarios:
- analysis PHP The frameworks deserialization exploit chain
- Quickly locate large PHP Project entry file"""

    @property
    def args_schema(self):
        return KunlunPluginInput

    async def _execute(
        self,
        plugin_name: str,
        target_path: str = ".",
        depth: int = 3,
        **kwargs
    ) -> ToolResult:
        """Execute plugin"""

        if plugin_name not in self.AVAILABLE_PLUGINS:
            return ToolResult(
                success=False,
                error=f"Unknown plugin: {plugin_name}. Available plugins: {', '.join(self.AVAILABLE_PLUGINS.keys())}"
            )

        if not os.path.exists(self.kunlun_path):
            return ToolResult(
                success=False,
                error="Kunlun-M Not installed"
            )

        # Build full target path
        if target_path.startswith("/"):
            full_target = target_path
        else:
            full_target = os.path.join(self.project_root, target_path)

        if not os.path.exists(full_target):
            return ToolResult(
                success=False,
                error=f"Target path does not exist: {target_path}"
            )

        # Build command
        cmd = [
            sys.executable,
            os.path.join(self.kunlun_path, "kunlun.py"),
            "plugin", plugin_name,
            "-t", full_target
        ]

        if plugin_name == "entrance_finder":
            cmd.extend(["-l", str(depth)])

        try:
            process = await asyncio.create_subprocess_exec(
                *cmd,
                cwd=self.kunlun_path,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env={**os.environ, "DJANGO_SETTINGS_MODULE": "Kunlun_M.settings"}
            )

            stdout, stderr = await asyncio.wait_for(
                process.communicate(),
                timeout=300  # 5 minutes timeout
            )

            output = stdout.decode('utf-8', errors='ignore')

            if not output.strip():
                return ToolResult(
                    success=True,
                    data=f"plug-in {plugin_name} Execution completed, no results found",
                    metadata={"plugin": plugin_name, "target": target_path}
                )

            return ToolResult(
                success=True,
                data=f" Kunlun-M plug-in [{plugin_name}] Analyze results:\n\n{output}",
                metadata={"plugin": plugin_name, "target": target_path}
            )

        except asyncio.TimeoutError:
            return ToolResult(
                success=False,
                error=f"plug-in {plugin_name} Execution timeout"
            )
        except Exception as e:
            return ToolResult(
                success=False,
                error=f"Plugin execution failed: {str(e)}"
            )
