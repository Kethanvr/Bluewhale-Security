"""
Sandbox execution tool
in Docker Execute code and commands in the sandbox for vulnerability verification
"""

import asyncio
import json
import logging
import tempfile
import os
import shutil
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field
from dataclasses import dataclass

from .base import AgentTool, ToolResult
from app.core.config import settings

logger = logging.getLogger(__name__)


@dataclass
class SandboxConfig:
    """Sandbox configuration"""
    image: str = None  # Default from settings.SANDBOX_IMAGE read
    memory_limit: str = "512m"
    cpu_limit: float = 1.0
    timeout: int = 60
    network_mode: str = "none"  # none, bridge, host
    read_only: bool = True
    user: str = "1000:1000"
    cap_drop: list = None  # discarded Linux Ability list
    no_new_privileges: bool = True  # No elevation of privileges

    def __post_init__(self):
        if self.image is None:
            self.image = settings.SANDBOX_IMAGE
        if self.cap_drop is None:
            cap_drop_str = getattr(settings, 'SANDBOX_CAP_DROP', 'ALL')
            if cap_drop_str.upper() == 'NONE':
                self.cap_drop = []
            else:
                self.cap_drop = [c.strip() for c in cap_drop_str.split(',') if c.strip()]
        self.no_new_privileges = getattr(settings, 'SANDBOX_NO_NEW_PRIVILEGES', True)


class SandboxManager:
    """
    sandbox manager
    management Docker Container creation, execution and cleanup
    """
    
    def __init__(self, config: Optional[SandboxConfig] = None):
        self.config = config or SandboxConfig()
        self._docker_client = None
        self._initialized = False
        self._init_error = None
    
    async def initialize(self):
        """initialization Docker client"""
        if self._initialized:
            logger.info(" SandboxManager already initialized")
            return

        try:
            import docker
            logger.info(f" Attempting to connect to Docker... (lib: {docker.__file__})")
            self._docker_client = docker.from_env()
            # test connection
            self._docker_client.ping()
            self._initialized = True
            self._init_error = None
            logger.info(" Docker sandbox manager initialized successfully")
        except ImportError as e:
            logger.error(f" Docker library not installed: {e}")
            self._docker_client = None
            self._init_error = f"ImportError: {e}"
        except Exception as e:
            logger.warning(f" Docker not available: {e}")
            import traceback
            logger.warning(f"Docker connection traceback: {traceback.format_exc()}")
            self._docker_client = None
            self._init_error = f"{type(e).__name__}: {str(e)}"
    
    @property
    def is_available(self) -> bool:
        """Check Docker Is it available"""
        return self._docker_client is not None
        
    def get_diagnosis(self) -> str:
        """Get diagnostic information"""
        if self.is_available:
            return "Docker Service Available"
        return f"Docker Service Unavailable. Error: {self._init_error or 'Not initialized'}"
    
    async def execute_command(
        self,
        command: str,
        working_dir: Optional[str] = None,
        env: Optional[Dict[str, str]] = None,
        timeout: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Execute commands in the sandbox
        
        Args:
            command: command to execute
            working_dir: working directory
            env: environment variables
            timeout: Timeout (seconds)
            
        Returns:
            Execution result
        """
        if not self.is_available:
            return {
                "success": False,
                "error": "Docker Not available",
                "stdout": "",
                "stderr": "",
                "exit_code": -1,
            }
        
        timeout = timeout or self.config.timeout

        # Disable proxy environment variables to prevent Docker Auto-injected proxy interferes with container network
        no_proxy_env = {
            "HTTP_PROXY": "",
            "HTTPS_PROXY": "",
            "http_proxy": "",
            "https_proxy": "",
            "NO_PROXY": "*",
            "no_proxy": "*",
        }
        # Merge environment variables passed in by users (user variables take precedence)
        container_env = {**no_proxy_env, **(env or {})}

        try:
            # Create temporary directory
            with tempfile.TemporaryDirectory() as temp_dir:
                # Prepare container configuration
                container_config = {
                    "image": self.config.image,
                    "command": ["sh", "-c", command],
                    "detach": True,
                    "mem_limit": self.config.memory_limit,
                    "cpu_period": 100000,
                    "cpu_quota": int(100000 * self.config.cpu_limit),
                    "network_mode": self.config.network_mode,
                    "user": self.config.user,
                    "read_only": self.config.read_only,
                    "volumes": {
                        temp_dir: {"bind": "/workspace", "mode": "rw"},
                    },
                    "tmpfs": {
                            "/home/sandbox": "rw,size=100m,mode=1777",
                            "/tmp": "rw,size=100m,mode=1777"
                        },
                    "working_dir": working_dir or "/workspace",
                    "environment": container_env,
                }

                # Security configuration: adjustable through environment variables
                if self.config.cap_drop:
                    container_config["cap_drop"] = self.config.cap_drop
                if self.config.no_new_privileges:
                    container_config["security_opt"] = ["no-new-privileges:true"]
                
                # Create and start the container
                container = await asyncio.to_thread(
                    self._docker_client.containers.run,
                    **container_config
                )
                
                try:
                    # Wait for execution to complete
                    result = await asyncio.wait_for(
                        asyncio.to_thread(container.wait),
                        timeout=timeout
                    )
                    
                    # Get log
                    stdout = await asyncio.to_thread(
                        container.logs, stdout=True, stderr=False
                    )
                    stderr = await asyncio.to_thread(
                        container.logs, stdout=False, stderr=True
                    )
                    
                    return {
                        "success": result["StatusCode"] == 0,
                        "stdout": stdout.decode('utf-8', errors='ignore')[:10000],
                        "stderr": stderr.decode('utf-8', errors='ignore')[:2000],
                        "exit_code": result["StatusCode"],
                        "error": None,
                    }
                    
                except asyncio.TimeoutError:
                    await asyncio.to_thread(container.kill)
                    return {
                        "success": False,
                        "error": f"Execution timeout ({timeout}seconds)",
                        "stdout": "",
                        "stderr": "",
                        "exit_code": -1,
                    }
                    
                finally:
                    # clean container
                    await asyncio.to_thread(container.remove, force=True)
                    
        except Exception as e:
            logger.error(f"Sandbox execution error: {e}")
            return {
                "success": False,
                "error": str(e),
                "stdout": "",
                "stderr": "",
                "exit_code": -1,
            }
    
    async def execute_tool_command(
        self,
        command: str,
        host_workdir: str,
        timeout: Optional[int] = None,
        env: Optional[Dict[str, str]] = None,
        network_mode: str = "none",
    ) -> Dict[str, Any]:
        """
        Execute tool commands on the specified directory in the sandbox
        
        Args:
            command: command to execute
            host_workdir: The working directory on the host machine (will be mounted to /workspace)
            timeout: timeout
            env: environment variables
            network_mode: network mode (none, bridge, host)
            
        Returns:
            Execution result
        """
        if not self.is_available:
            return {
                "success": False,
                "error": "Docker Not available",
                "stdout": "",
                "stderr": "",
                "exit_code": -1,
            }
        
        timeout = timeout or self.config.timeout

        # Disable proxy environment variables to prevent Docker Auto-injected proxy interferes with container network
        no_proxy_env = {
            "HTTP_PROXY": "",
            "HTTPS_PROXY": "",
            "http_proxy": "",
            "https_proxy": "",
            "NO_PROXY": "*",
            "no_proxy": "*",
        }
        # Merge environment variables passed in by users (user variables take precedence)
        container_env = {**no_proxy_env, **(env or {})}

        try:
            # Clear proxy environment variables: add before the command unset(double insurance)
            unset_proxy_prefix = "unset HTTP_PROXY HTTPS_PROXY http_proxy https_proxy ALL_PROXY all_proxy 2>/dev/null; "
            wrapped_command = unset_proxy_prefix + command

            # Prepare container configuration
            container_config = {
                "image": self.config.image,
                "command": ["sh", "-c", wrapped_command],
                "detach": True,
                "mem_limit": self.config.memory_limit,
                "cpu_period": 100000,
                "cpu_quota": int(100000 * self.config.cpu_limit),
                "network_mode": network_mode,
                "user": self.config.user,
                "read_only": self.config.read_only,
                "volumes": {
                    host_workdir: {"bind": "/workspace", "mode": "ro"}, # Read-only mount project code
                },
                "tmpfs": {
                    "/home/sandbox": "rw,size=100m,mode=1777",
                    "/tmp": "rw,size=100m,mode=1777"  # add /tmp Directory for tools to write temporary files to
                },
                "working_dir": "/workspace",
                "environment": container_env,
            }

            # Security configuration: adjustable through environment variables
            if self.config.cap_drop:
                container_config["cap_drop"] = self.config.cap_drop
            if self.config.no_new_privileges:
                container_config["security_opt"] = ["no-new-privileges:true"]
            
            # Create and start the container
            container = await asyncio.to_thread(
                self._docker_client.containers.run,
                **container_config
            )
            
            try:
                # Wait for execution to complete
                result = await asyncio.wait_for(
                    asyncio.to_thread(container.wait),
                    timeout=timeout
                )
                
                # Get log
                stdout = await asyncio.to_thread(
                    container.logs, stdout=True, stderr=False
                )
                stderr = await asyncio.to_thread(
                    container.logs, stdout=False, stderr=True
                )
                
                return {
                    "success": result["StatusCode"] == 0,
                    "stdout": stdout.decode('utf-8', errors='ignore')[:50000], # Increase log limit
                    "stderr": stderr.decode('utf-8', errors='ignore')[:5000],
                    "exit_code": result["StatusCode"],
                    "error": None,
                }
                
            except asyncio.TimeoutError:
                await asyncio.to_thread(container.kill)
                return {
                    "success": False,
                    "error": f"Execution timeout ({timeout}seconds)",
                    "stdout": "",
                    "stderr": "",
                    "exit_code": -1,
                }
                
            finally:
                # clean container
                await asyncio.to_thread(container.remove, force=True)
                
        except Exception as e:
            logger.error(f"Tool execution error: {e}")
            return {
                "success": False,
                "error": str(e),
                "stdout": "",
                "stderr": "",
                "exit_code": -1,
            }
    async def execute_python(
        self,
        code: str,
        timeout: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Execute in sandbox Python code
        
        Args:
            code: Python code
            timeout: timeout
            
        Returns:
            Execution result
        """
        # Escape single quotes in code
        escaped_code = code.replace("'", "'\\''")
        command = f"python3 -c '{escaped_code}'"
        return await self.execute_command(command, timeout=timeout)
    
    async def execute_http_request(
        self,
        method: str,
        url: str,
        headers: Optional[Dict[str, str]] = None,
        data: Optional[str] = None,
        timeout: int = 30,
    ) -> Dict[str, Any]:
        """
        Execute in sandbox HTTP Request
        
        Args:
            method: HTTP method
            url: URL
            headers: Request header
            data: Request body
            timeout: timeout
            
        Returns:
            HTTP response
        """
        # build curl command
        curl_parts = ["curl", "-s", "-S", "-w", "'\\n%{http_code}'", "-X", method]
        
        if headers:
            for key, value in headers.items():
                curl_parts.extend(["-H", f"'{key}: {value}'"])
        
        if data:
            curl_parts.extend(["-d", f"'{data}'"])
        
        curl_parts.append(f"'{url}'")
        
        command = " ".join(curl_parts)
        
        # Use mirroring with network
        original_network = self.config.network_mode
        self.config.network_mode = "bridge"  # Allow network access
        
        try:
            result = await self.execute_command(command, timeout=timeout)
            
            if result["success"] and result["stdout"]:
                lines = result["stdout"].strip().split('\n')
                if lines:
                    status_code = lines[-1].strip()
                    body = '\n'.join(lines[:-1])
                    return {
                        "success": True,
                        "status_code": int(status_code) if status_code.isdigit() else 0,
                        "body": body[:5000],
                        "error": None,
                    }
            
            return {
                "success": False,
                "status_code": 0,
                "body": "",
                "error": result.get("error") or result.get("stderr"),
            }
            
        finally:
            self.config.network_mode = original_network
    
    async def verify_vulnerability(
        self,
        vulnerability_type: str,
        target_url: str,
        payload: str,
        expected_pattern: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Authentication vulnerability
        
        Args:
            vulnerability_type: Vulnerability type
            target_url: target URL
            payload: Attack payload
            expected_pattern: The pattern expected to be matched in the response
            
        Returns:
            Verification results
        """
        verification_result = {
            "vulnerability_type": vulnerability_type,
            "target_url": target_url,
            "payload": payload,
            "is_vulnerable": False,
            "evidence": None,
            "error": None,
        }
        
        try:
            # Send request
            response = await self.execute_http_request(
                method="GET" if "?" in target_url else "POST",
                url=target_url,
                data=payload if "?" not in target_url else None,
            )
            
            if not response["success"]:
                verification_result["error"] = response.get("error")
                return verification_result
            
            body = response.get("body", "")
            status_code = response.get("status_code", 0)
            
            # Check response
            if expected_pattern:
                import re
                if re.search(expected_pattern, body, re.IGNORECASE):
                    verification_result["is_vulnerable"] = True
                    verification_result["evidence"] = f"Response contains expected pattern: {expected_pattern}"
            else:
                # Generic checks based on vulnerability type
                if vulnerability_type == "sql_injection":
                    error_patterns = [
                        r"SQL syntax",
                        r"mysql_fetch",
                        r"ORA-\d+",
                        r"PostgreSQL.*ERROR",
                        r"SQLite.*error",
                        r"ODBC.*Driver",
                    ]
                    for pattern in error_patterns:
                        if re.search(pattern, body, re.IGNORECASE):
                            verification_result["is_vulnerable"] = True
                            verification_result["evidence"] = f"SQLerror message: {pattern}"
                            break
                
                elif vulnerability_type == "xss":
                    if payload in body:
                        verification_result["is_vulnerable"] = True
                        verification_result["evidence"] = "XSS payload is reflected into the response"
                
                elif vulnerability_type == "command_injection":
                    # Check command execution results
                    if "uid=" in body or "root:" in body:
                        verification_result["is_vulnerable"] = True
                        verification_result["evidence"] = "Command execution successful"
            
            verification_result["response_status"] = status_code
            verification_result["response_length"] = len(body)
            
        except Exception as e:
            verification_result["error"] = str(e)
        
        return verification_result


class SandboxCommandInput(BaseModel):
    """Sandbox command input"""
    command: str = Field(description="command to execute")
    timeout: int = Field(default=30, description="Timeout (seconds)")


class SandboxTool(AgentTool):
    """
    Sandbox execution tool
    Execute code and commands in a secure and isolated environment
    """

    # Allowed command prefixes - Relax restrictions to support more flexible testing
    ALLOWED_COMMANDS = [
        # programming language interpreter
        "python", "python3", "node", "php", "ruby", "perl",
        "go", "java", "javac", "bash", "sh",
        # Network tools
        "curl", "wget", "nc", "netcat",
        # File operations
        "cat", "head", "tail", "grep", "find", "ls", "wc",
        "sed", "awk", "cut", "sort", "uniq", "tr", "xargs",
        # System information (used to verify command execution)
        "echo", "printf", "test", "id", "whoami", "uname",
        "env", "printenv", "pwd", "hostname",
        # encoding/Decoding tool
        "base64", "xxd", "od", "hexdump",
        # Other useful tools
        "timeout", "time", "sleep", "true", "false",
        "md5sum", "sha256sum", "strings",
    ]
    
    def __init__(self, sandbox_manager: Optional[SandboxManager] = None):
        super().__init__()
        self.sandbox_manager = sandbox_manager or SandboxManager()
    
    @property
    def name(self) -> str:
        return "sandbox_exec"
    
    @property
    def description(self) -> str:
        return """Execute commands or code in a secure sandbox.
Used to verify vulnerabilities and test PoC or perform security checks.

 security restrictions:
- The command is in Docker Execute in container
- Network isolation by default
- Resources are limited
- Only allow specific commands

allowed commands: python, python3, node, curl, cat, grep, find, ls, echo, id

Usage scenarios:
- Verify command injection vulnerability
- execute PoC code
- test payload Effect"""
    
    @property
    def args_schema(self):
        return SandboxCommandInput
    
    async def _execute(
        self,
        command: str,
        timeout: int = 30,
        **kwargs
    ) -> ToolResult:
        """Execute sandbox commands"""
        # Initialize sandbox
        await self.sandbox_manager.initialize()
        
        if not self.sandbox_manager.is_available:
            return ToolResult(
                success=False,
                error="Sandbox environment is not available (Docker Not installed or not running)",
            )
        
        # Security check: Verify command is allowed
        cmd_parts = command.strip().split()
        if not cmd_parts:
            return ToolResult(success=False, error="Command cannot be empty")
        
        base_cmd = cmd_parts[0]
        if not any(base_cmd.startswith(allowed) for allowed in self.ALLOWED_COMMANDS):
            return ToolResult(
                success=False,
                error=f"command '{base_cmd}' Not in the allowed list. allowed commands: {', '.join(self.ALLOWED_COMMANDS)}",
            )
        
        # execute command
        result = await self.sandbox_manager.execute_command(
            command=command,
            timeout=timeout,
        )
        
        # Formatted output
        output_parts = [" Sandbox execution results\n"]
        output_parts.append(f"command: {command}")
        output_parts.append(f"exit code: {result['exit_code']}")
        
        if result["stdout"]:
            output_parts.append(f"\nstandard output:\n```\n{result['stdout']}\n```")
        
        if result["stderr"]:
            output_parts.append(f"\nstandard error:\n```\n{result['stderr']}\n```")
        
        if result.get("error"):
            output_parts.append(f"\nError: {result['error']}")
        
        return ToolResult(
            success=result["success"],
            data="\n".join(output_parts),
            error=result.get("error"),
            metadata={
                "command": command,
                "exit_code": result["exit_code"],
            }
        )


class HttpRequestInput(BaseModel):
    """HTTP Request input"""
    method: str = Field(default="GET", description="HTTP method (GET, POST, PUT, DELETE)")
    url: str = Field(description="Request URL")
    headers: Optional[Dict[str, str]] = Field(default=None, description="Request header")
    data: Optional[str] = Field(default=None, description="Request body")
    timeout: int = Field(default=30, description="Timeout (seconds)")


class SandboxHttpTool(AgentTool):
    """
    sandbox HTTP Request tool
    Send in sandbox HTTP Request
    """
    
    def __init__(self, sandbox_manager: Optional[SandboxManager] = None):
        super().__init__()
        self.sandbox_manager = sandbox_manager or SandboxManager()
    
    @property
    def name(self) -> str:
        return "sandbox_http"
    
    @property
    def description(self) -> str:
        return """Send in sandbox HTTP request.
for testing Web Vulnerabilities such as SQL injection,XSS,SSRF Wait.

input:
- method: HTTP method
- url: Request URL
- headers: Optional, request header
- data: Optional, request body
- timeout: timeout

Usage scenarios:
- Verify SQL injection vulnerability
- test XSS payload
- Verify SSRF loopholes
- Test authentication bypass"""
    
    @property
    def args_schema(self):
        return HttpRequestInput
    
    async def _execute(
        self,
        url: str,
        method: str = "GET",
        headers: Optional[Dict[str, str]] = None,
        data: Optional[str] = None,
        timeout: int = 30,
        **kwargs
    ) -> ToolResult:
        """execute HTTP Request"""
        try:
            await self.sandbox_manager.initialize()
        except Exception as e:
            logger.warning(f"Sandbox init failed during execution: {e}")
        
        if not self.sandbox_manager.is_available:
            return ToolResult(
                success=False,
                error="Sandbox environment is not available (Docker Unavailable)",
            )
        
        result = await self.sandbox_manager.execute_http_request(
            method=method,
            url=url,
            headers=headers,
            data=data,
            timeout=timeout,
        )
        
        output_parts = [" HTTP Request result\n"]
        output_parts.append(f"Request: {method} {url}")
        
        if headers:
            output_parts.append(f"Request header: {json.dumps(headers, ensure_ascii=False)}")
        
        if data:
            output_parts.append(f"Request body: {data[:500]}")
        
        output_parts.append(f"\nstatus code: {result.get('status_code', 'N/A')}")
        
        if result.get("body"):
            body = result["body"]
            if len(body) > 2000:
                body = body[:2000] + f"\n... (Truncated, total {len(result['body'])} character)"
            output_parts.append(f"\nResponse content:\n```\n{body}\n```")
        
        if result.get("error"):
            output_parts.append(f"\nError: {result['error']}")
        
        return ToolResult(
            success=result["success"],
            data="\n".join(output_parts),
            error=result.get("error"),
            metadata={
                "method": method,
                "url": url,
                "status_code": result.get("status_code"),
                "response_length": len(result.get("body", "")),
            }
        )


class VulnerabilityVerifyInput(BaseModel):
    """Vulnerability validation input"""
    vulnerability_type: str = Field(description="Vulnerability type (sql_injection, xss, command_injection, etc.)")
    target_url: str = Field(description="target URL")
    payload: str = Field(description="Attack payload")
    expected_pattern: Optional[str] = Field(default=None, description="The regular pattern expected to be matched in the response")


class VulnerabilityVerifyTool(AgentTool):
    """
    Vulnerability verification tool
    Verify in the sandbox whether the vulnerability is real
    """
    
    def __init__(self, sandbox_manager: Optional[SandboxManager] = None):
        super().__init__()
        self.sandbox_manager = sandbox_manager or SandboxManager()
    
    @property
    def name(self) -> str:
        return "verify_vulnerability"
    
    @property
    def description(self) -> str:
        return """Verify whether the vulnerability actually exists.
Send a request containing an attack payload and analyze the response to determine whether the vulnerability is exploitable.

input:
- vulnerability_type: Vulnerability type
- target_url: target URL
- payload: Attack payload
- expected_pattern: Optional, the pattern expected to be matched in the response

Supported vulnerability types:
- sql_injection: SQL Inject
- xss: cross-site scripting
- command_injection: command injection
- path_traversal: path traversal
- ssrf: Server request forgery"""
    
    @property
    def args_schema(self):
        return VulnerabilityVerifyInput
    
    async def _execute(
        self,
        vulnerability_type: str,
        target_url: str,
        payload: str,
        expected_pattern: Optional[str] = None,
        **kwargs
    ) -> ToolResult:
        """Perform vulnerability verification"""
        try:
            await self.sandbox_manager.initialize()
        except Exception as e:
            logger.warning(f"Sandbox init failed during execution: {e}")
        
        if not self.sandbox_manager.is_available:
            return ToolResult(
                success=False,
                error="Sandbox environment is not available (Docker Unavailable)",
            )
        
        result = await self.sandbox_manager.verify_vulnerability(
            vulnerability_type=vulnerability_type,
            target_url=target_url,
            payload=payload,
            expected_pattern=expected_pattern,
        )
        
        output_parts = [" Vulnerability verification results\n"]
        output_parts.append(f"Vulnerability type: {vulnerability_type}")
        output_parts.append(f"target: {target_url}")
        output_parts.append(f"Payload: {payload[:200]}")
        
        if result["is_vulnerable"]:
            output_parts.append(f"\n result: Vulnerability confirmed!")
            output_parts.append(f"evidence: {result.get('evidence', 'N/A')}")
        else:
            output_parts.append(f"\n result: Unable to confirm vulnerability")
            if result.get("error"):
                output_parts.append(f"Error: {result['error']}")
        
        if result.get("response_status"):
            output_parts.append(f"\nHTTP status code: {result['response_status']}")
        
        return ToolResult(
            success=True,
            data="\n".join(output_parts),
            metadata={
                "vulnerability_type": vulnerability_type,
                "is_vulnerable": result["is_vulnerable"],
                "evidence": result.get("evidence"),
            }
        )


# ============ PHP testing tools ============

class PhpTestInput(BaseModel):
    """PHP test input"""
    php_code: Optional[str] = Field(default=None, description="to be executed PHP code (optional, with file_path Choose one of the two)")
    file_path: Optional[str] = Field(default=None, description="To be tested PHP File path (optional, with php_code Choose one of the two)")
    get_params: Optional[Dict[str, str]] = Field(default=None, description="simulated GET Parameters such as {'cmd': 'whoami'}")
    post_params: Optional[Dict[str, str]] = Field(default=None, description="simulated POST parameters")
    timeout: int = Field(default=30, description="Timeout (seconds)")


class PhpTestTool(AgentTool):
    """
    PHP Code testing tools
    Execute in sandbox PHP Code, supports simulation GET/POST parameters
    """

    def __init__(self, sandbox_manager: Optional[SandboxManager] = None, project_root: str = "."):
        super().__init__()
        self.sandbox_manager = sandbox_manager or SandboxManager()
        self.project_root = project_root

    @property
    def name(self) -> str:
        return "php_test"

    @property
    def description(self) -> str:
        return """Test in sandbox PHP Code, supports simulation GET/POST parameters.
Dedicated to verification PHP Vulnerabilities (such as command injection,SQL injection, etc.).

input (Choose one):
- php_code: Directly provide the PHP code
- file_path: in the project PHP file path

Simulation parameters:
- get_params: Simulation $_GET Parameters such as {"cmd": "whoami", "id": "1"}
- post_params: Simulation $_POST parameters

Example:
1. Test command injection:
   {"file_path": "vuln.php", "get_params": {"cmd": "whoami"}}

2. Test code directly:
   {"php_code": "<?php echo shell_exec($_GET['cmd']); ?>", "get_params": {"cmd": "id"}}

 Executed in a sandbox without affecting the real environment."""

    @property
    def args_schema(self):
        return PhpTestInput

    async def _execute(
        self,
        php_code: Optional[str] = None,
        file_path: Optional[str] = None,
        get_params: Optional[Dict[str, str]] = None,
        post_params: Optional[Dict[str, str]] = None,
        timeout: int = 30,
        **kwargs
    ) -> ToolResult:
        """execute PHP test"""
        try:
            await self.sandbox_manager.initialize()
        except Exception as e:
            logger.warning(f"Sandbox init failed: {e}")

        if not self.sandbox_manager.is_available:
            return ToolResult(
                success=False,
                error="Sandbox environment is not available (Docker Unavailable)",
            )

        # build PHP code
        if file_path:
            # read from file
            import os
            full_path = os.path.join(self.project_root, file_path)
            if not os.path.exists(full_path):
                return ToolResult(
                    success=False,
                    error=f"File does not exist: {file_path}",
                )
            with open(full_path, 'r', encoding='utf-8', errors='ignore') as f:
                php_code = f.read()

        if not php_code:
            return ToolResult(
                success=False,
                error="required php_code or file_path",
            )

        # Build a simulation $_GET and $_POST packaging code
        wrapper_parts = ["<?php"]

        # Simulation $_GET
        if get_params:
            for key, value in get_params.items():
                # safe escape
                escaped_value = value.replace("'", "\\'")
                wrapper_parts.append(f"$_GET['{key}'] = '{escaped_value}';")

        # Simulation $_POST
        if post_params:
            for key, value in post_params.items():
                escaped_value = value.replace("'", "\\'")
                wrapper_parts.append(f"$_POST['{key}'] = '{escaped_value}';")

        # Remove php_code beginning <?php label
        clean_code = php_code.strip()
        if clean_code.startswith("<?php"):
            clean_code = clean_code[5:].strip()
        if clean_code.startswith("<?"):
            clean_code = clean_code[2:].strip()
        if clean_code.endswith("?>"):
            clean_code = clean_code[:-2].strip()

        wrapper_parts.append(clean_code)
        wrapper_parts.append("?>")

        full_php_code = "\n".join(wrapper_parts)

        # Execute in sandbox
        # Use php -r Execute code directly
        import shlex
        escaped_code = full_php_code.replace("'", "'\"'\"'")
        command = f"php -r '{escaped_code}'"

        result = await self.sandbox_manager.execute_command(
            command=command,
            timeout=timeout,
        )

        # Formatted output
        output_parts = [" PHP Test results\n"]

        if get_params:
            output_parts.append(f"Simulation GET parameters: {get_params}")
        if post_params:
            output_parts.append(f"Simulation POST parameters: {post_params}")

        output_parts.append(f"\nexit code: {result['exit_code']}")

        if result["stdout"]:
            stdout = result["stdout"][:3000]
            output_parts.append(f"\noutput:\n```\n{stdout}\n```")

        if result["stderr"]:
            stderr = result["stderr"][:1000]
            output_parts.append(f"\nError:\n```\n{stderr}\n```")

        # Determine whether the execution is successful
        is_vulnerable = False
        evidence = None

        if result["exit_code"] == 0 and result["stdout"]:
            # Check if there is command execution output
            stdout_lower = result["stdout"].lower()
            if get_params and "cmd" in get_params:
                cmd_value = get_params["cmd"].lower()
                # Check common command output
                if cmd_value in ["whoami", "id"]:
                    if "root" in stdout_lower or "uid=" in stdout_lower or "www-data" in stdout_lower:
                        is_vulnerable = True
                        evidence = f"command '{get_params['cmd']}' The execution is successful and the output: {result['stdout'][:200]}"
                elif cmd_value.startswith("echo "):
                    expected = cmd_value[5:].lower()
                    if expected in stdout_lower:
                        is_vulnerable = True
                        evidence = f"Echo Command execution successful"
                else:
                    # General check: if there is output, it is likely to succeed
                    if len(result["stdout"].strip()) > 0:
                        is_vulnerable = True
                        evidence = f"The command may be executed successfully and the output: {result['stdout'][:200]}"

        if is_vulnerable:
            output_parts.append(f"\n **Vulnerability confirmation**: {evidence}")
        else:
            output_parts.append(f"\n Failed to confirm exploit execution (may need to check output)")

        return ToolResult(
            success=True,
            data="\n".join(output_parts),
            metadata={
                "exit_code": result["exit_code"],
                "is_vulnerable": is_vulnerable,
                "evidence": evidence,
                "stdout": result["stdout"][:500] if result["stdout"] else None,
            }
        )


# ============ Command injection dedicated testing tool ============

class CommandInjectionTestInput(BaseModel):
    """Command injection test input"""
    target_file: str = Field(description="Target file path (e.g. 'vuln.php')")
    param_name: str = Field(default="cmd", description="Inject parameter name (default 'cmd')")
    test_command: str = Field(default="id", description="test command (default 'id')")
    language: str = Field(default="php", description="target language (php, python, node)")


class CommandInjectionTestTool(AgentTool):
    """
    Command injection dedicated testing tool
    Intelligent detection and verification of command injection vulnerabilities
    """

    def __init__(self, sandbox_manager: Optional[SandboxManager] = None, project_root: str = "."):
        super().__init__()
        self.sandbox_manager = sandbox_manager or SandboxManager()
        self.project_root = project_root

    @property
    def name(self) -> str:
        return "test_command_injection"

    @property
    def description(self) -> str:
        return """A tool specifically designed for testing command injection vulnerabilities.

input:
- target_file: target file path
- param_name: Inject parameter name (default 'cmd')
- test_command: test command (default 'id', also available 'whoami', 'echo test')
- language: target language (php, python, node)

Example:
{"target_file": "ttt/t.php", "param_name": "cmd", "test_command": "whoami"}

Automatic execution:
1. Read target file code
2. Build an execution environment containing test commands
3. Execute in sandbox and analyze results
4. Determine whether command injection is successful"""

    @property
    def args_schema(self):
        return CommandInjectionTestInput

    async def _execute(
        self,
        target_file: str,
        param_name: str = "cmd",
        test_command: str = "id",
        language: str = "php",
        **kwargs
    ) -> ToolResult:
        """Execute command injection testing"""
        try:
            await self.sandbox_manager.initialize()
        except Exception as e:
            logger.warning(f"Sandbox init failed: {e}")

        if not self.sandbox_manager.is_available:
            return ToolResult(
                success=False,
                error="Sandbox environment is not available (Docker Unavailable)",
            )

        import os
        full_path = os.path.join(self.project_root, target_file)

        if not os.path.exists(full_path):
            return ToolResult(
                success=False,
                error=f"File does not exist: {target_file}",
            )

        # Read file contents
        with open(full_path, 'r', encoding='utf-8', errors='ignore') as f:
            code_content = f.read()

        output_parts = [" Command injection testing\n"]
        output_parts.append(f"object file: {target_file}")
        output_parts.append(f"Inject parameters: {param_name}")
        output_parts.append(f"test command: {test_command}")
        output_parts.append(f"language: {language}")

        # Build tests based on language
        if language.lower() == "php":
            result = await self._test_php_injection(code_content, param_name, test_command)
        elif language.lower() == "python":
            result = await self._test_python_injection(code_content, param_name, test_command)
        else:
            return ToolResult(
                success=False,
                error=f"Language not supported yet: {language}",
            )

        output_parts.append(f"\nexit code: {result['exit_code']}")

        if result.get("stdout"):
            output_parts.append(f"\ncommand output:\n```\n{result['stdout'][:2000]}\n```")

        if result.get("stderr"):
            output_parts.append(f"\nerror output:\n```\n{result['stderr'][:500]}\n```")

        # Analyze results
        is_vulnerable = False
        evidence = None
        poc = None

        if result["exit_code"] == 0 and result.get("stdout"):
            stdout = result["stdout"].strip()
            # Check command execution characteristics
            if test_command in ["id", "whoami"]:
                if "uid=" in stdout or "root" in stdout or "www-data" in stdout or stdout.strip():
                    is_vulnerable = True
                    evidence = f"command '{test_command}' Successful execution, output: {stdout[:200]}"
                    poc = f"curl 'http://target/{target_file}?{param_name}={test_command}'"
            elif test_command.startswith("echo "):
                expected = test_command[5:]
                if expected in stdout:
                    is_vulnerable = True
                    evidence = f"Echo Test successful"
                    poc = f"curl 'http://target/{target_file}?{param_name}=echo+test'"
            else:
                if len(stdout) > 0:
                    is_vulnerable = True
                    evidence = f"The command may be executed successfully and the output: {stdout[:200]}"
                    poc = f"curl 'http://target/{target_file}?{param_name}={test_command}'"

        if is_vulnerable:
            output_parts.append(f"\n\n **Vulnerability confirmed!**")
            output_parts.append(f"evidence: {evidence}")
            output_parts.append(f"\nPoC: `{poc}`")
        else:
            output_parts.append(f"\n\n Unable to confirm vulnerability")
            if result.get("stderr"):
                output_parts.append(f"Possible reasons: Execution error or parameters not passed correctly")

        return ToolResult(
            success=True,
            data="\n".join(output_parts),
            metadata={
                "is_vulnerable": is_vulnerable,
                "evidence": evidence,
                "poc": poc,
                "exit_code": result["exit_code"],
            }
        )

    async def _test_php_injection(self, code: str, param_name: str, test_command: str) -> Dict[str, Any]:
        """test PHP command injection"""
        # Build a simulation environment
        wrapper = f"""<?php
$_GET['{param_name}'] = '{test_command}';
$_POST['{param_name}'] = '{test_command}';
$_REQUEST['{param_name}'] = '{test_command}';
"""
        # Remove the original code PHP label
        clean_code = code.strip()
        if clean_code.startswith("<?php"):
            clean_code = clean_code[5:]
        elif clean_code.startswith("<?"):
            clean_code = clean_code[2:]
        if clean_code.endswith("?>"):
            clean_code = clean_code[:-2]

        full_code = wrapper + clean_code + "\n?>"

        # escape and execute
        escaped_code = full_code.replace("'", "'\"'\"'")
        command = f"php -r '{escaped_code}'"

        return await self.sandbox_manager.execute_command(command, timeout=30)

    async def _test_python_injection(self, code: str, param_name: str, test_command: str) -> Dict[str, Any]:
        """test Python command injection"""
        # Simulation request.args.get
        wrapper = f"""
import sys
class MockArgs:
    def get(self, key, default=None):
        if key == '{param_name}':
            return '{test_command}'
        return default

class MockRequest:
    args = MockArgs()
    form = MockArgs()

request = MockRequest()
sys.argv = ['script.py', '{test_command}']

"""
        full_code = wrapper + code

        escaped_code = full_code.replace("'", "'\"'\"'")
        command = f"python3 -c '{escaped_code}'"

        return await self.sandbox_manager.execute_command(command, timeout=30)