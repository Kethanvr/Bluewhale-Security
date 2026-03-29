"""
Special tools for vulnerability verification
Supports sandbox verification testing of various classic vulnerabilities
"""

import asyncio
import json
import logging
import os
import re
import tempfile
from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field
from dataclasses import dataclass
from enum import Enum

from .base import AgentTool, ToolResult
from .sandbox_tool import SandboxManager

logger = logging.getLogger(__name__)


class VulnType(str, Enum):
    """Vulnerability type enum"""
    SQL_INJECTION = "sql_injection"
    COMMAND_INJECTION = "command_injection"
    CODE_INJECTION = "code_injection"
    XSS = "xss"
    PATH_TRAVERSAL = "path_traversal"
    SSRF = "ssrf"
    XXE = "xxe"
    DESERIALIZATION = "deserialization"
    SSTI = "ssti"
    LDAP_INJECTION = "ldap_injection"
    NOSQL_INJECTION = "nosql_injection"
    XPATH_INJECTION = "xpath_injection"


# ============ Command injection testing tool ============

class CommandInjectionTestInput(BaseModel):
    """Command injection test input"""
    target_file: str = Field(..., description="target file path")
    param_name: str = Field(default="cmd", description="Inject parameter name")
    test_command: str = Field(default="id", description="test command: id, whoami, echo test, cat /etc/passwd")
    language: str = Field(default="auto", description="language: auto, php, python, javascript, java, go, ruby, shell")
    injection_point: Optional[str] = Field(default=None, description="Injection point description, such as 'shell_exec($_GET[cmd])'")


class CommandInjectionTestTool(AgentTool):
    """
    Command injection vulnerability testing tool

    Supports multiple languages and frameworks and automatically builds test environments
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
        return """A tool specifically designed to test command injection vulnerabilities.

Supported languages: PHP, Python, JavaScript, Java, Go, Ruby, Shell

input:
- target_file: target file path
- param_name: Inject parameter name (Default 'cmd')
- test_command: test command (Default 'id')
  - 'id' - show usersID
  - 'whoami' - Show username
  - 'cat /etc/passwd' - Read password file
  - 'echo VULN_TEST' - Output test string
- language: language (auto Automatic detection)

Example:
1. PHP: {"target_file": "vuln.php", "param_name": "cmd", "test_command": "whoami"}
2. Python: {"target_file": "app.py", "param_name": "cmd", "language": "python"}
3. Customize: {"target_file": "api.js", "test_command": "echo PWNED"}

Vulnerability confirmation conditions:
- Command output contains expected results (uid=, root, www-data Wait)
- or customize echo content appears in the output"""

    @property
    def args_schema(self):
        return CommandInjectionTestInput

    def _detect_language(self, file_path: str, code: str) -> str:
        """Automatically detect language"""
        ext = os.path.splitext(file_path)[1].lower()
        ext_map = {
            ".php": "php",
            ".py": "python",
            ".js": "javascript",
            ".ts": "javascript",
            ".java": "java",
            ".go": "go",
            ".rb": "ruby",
            ".sh": "shell",
            ".bash": "shell",
        }
        if ext in ext_map:
            return ext_map[ext]

        # Content based detection
        if "<?php" in code or "<?=" in code:
            return "php"
        if "import " in code and ("os." in code or "subprocess" in code):
            return "python"
        if "require(" in code or "import " in code:
            return "javascript"
        if "package main" in code:
            return "go"
        if "class " in code and "public " in code:
            return "java"
        if "#!/bin/bash" in code or "#!/bin/sh" in code:
            return "shell"

        return "shell"  # Default

    async def _execute(
        self,
        target_file: str,
        param_name: str = "cmd",
        test_command: str = "id",
        language: str = "auto",
        injection_point: Optional[str] = None,
        **kwargs
    ) -> ToolResult:
        """Execute command injection testing"""
        try:
            await self.sandbox_manager.initialize()
        except Exception as e:
            logger.warning(f"Sandbox init failed: {e}")

        if not self.sandbox_manager.is_available:
            return ToolResult(success=False, error="Sandbox environment is not available")

        # Read target file
        full_path = os.path.join(self.project_root, target_file)
        if not os.path.exists(full_path):
            return ToolResult(success=False, error=f"File does not exist: {target_file}")

        with open(full_path, 'r', encoding='utf-8', errors='ignore') as f:
            code = f.read()

        # Detect language
        if language == "auto":
            language = self._detect_language(target_file, code)

        # Build tests based on language
        result = await self._test_by_language(language, code, param_name, test_command)

        # Analyze results
        is_vulnerable = False
        evidence = None
        poc = None

        if result["exit_code"] == 0 and result.get("stdout"):
            stdout = result["stdout"].strip()

            # Detect command execution characteristics
            if test_command in ["id", "whoami"]:
                patterns = ["uid=", "root", "www-data", "nobody", "daemon", "sandbox"]
                for pattern in patterns:
                    if pattern in stdout.lower():
                        is_vulnerable = True
                        evidence = f"command '{test_command}' The execution is successful and the output contains '{pattern}'"
                        break
                # If there is any output and contains typical format
                if not is_vulnerable and stdout:
                    is_vulnerable = True
                    evidence = f"command '{test_command}' There is output: {stdout[:100]}"

            elif test_command.startswith("echo "):
                expected = test_command[5:]
                if expected.lower() in stdout.lower():
                    is_vulnerable = True
                    evidence = f"Echo The command is executed successfully and the output contains '{expected}'"

            elif test_command.startswith("cat "):
                if ":" in stdout or "root" in stdout.lower() or "bin" in stdout.lower():
                    is_vulnerable = True
                    evidence = f"File read successfully: {stdout[:100]}"

            else:
                # Universal detection
                if len(stdout) > 0:
                    is_vulnerable = True
                    evidence = f"The command may be executed successfully and the output: {stdout[:200]}"

        if is_vulnerable:
            poc = f"curl 'http://target/{target_file}?{param_name}={test_command.replace(' ', '+')}"

        # Formatted output
        output_parts = [" Command injection test results\n"]
        output_parts.append(f"object file: {target_file}")
        output_parts.append(f"language: {language}")
        output_parts.append(f"Inject parameters: {param_name}")
        output_parts.append(f"test command: {test_command}")

        output_parts.append(f"\nexit code: {result['exit_code']}")

        if result.get("stdout"):
            output_parts.append(f"\ncommand output:\n```\n{result['stdout'][:2000]}\n```")
        if result.get("stderr"):
            output_parts.append(f"\nerror output:\n```\n{result['stderr'][:500]}\n```")

        if is_vulnerable:
            output_parts.append(f"\n\n **Vulnerability confirmed!**")
            output_parts.append(f"evidence: {evidence}")
            if poc:
                output_parts.append(f"\nPoC: `{poc}`")
        else:
            output_parts.append(f"\n\n Unable to confirm vulnerability")

        return ToolResult(
            success=True,
            data="\n".join(output_parts),
            metadata={
                "vulnerability_type": "command_injection",
                "is_vulnerable": is_vulnerable,
                "evidence": evidence,
                "poc": poc,
                "language": language,
            }
        )

    async def _test_by_language(self, language: str, code: str, param_name: str, test_command: str) -> Dict:
        """Execute tests based on language"""
        if language == "php":
            return await self._test_php(code, param_name, test_command)
        elif language == "python":
            return await self._test_python(code, param_name, test_command)
        elif language in ["javascript", "js", "node"]:
            return await self._test_javascript(code, param_name, test_command)
        elif language == "java":
            return await self._test_java(code, param_name, test_command)
        elif language in ["go", "golang"]:
            return await self._test_go(code, param_name, test_command)
        elif language in ["ruby", "rb"]:
            return await self._test_ruby(code, param_name, test_command)
        else:
            return await self._test_shell(code, param_name, test_command)

    async def _test_php(self, code: str, param_name: str, test_command: str) -> Dict:
        """test PHP command injection

        Note: php -r No need <?php tag, directly execute pure PHP code
        """
        # Simulate superglobal variables (not required <?php label)
        wrapper = f"""$_GET['{param_name}'] = '{test_command}';
$_POST['{param_name}'] = '{test_command}';
$_REQUEST['{param_name}'] = '{test_command}';
"""
        # Clean up the original code PHP label
        clean_code = code.strip()
        if clean_code.startswith("<?php"):
            clean_code = clean_code[5:]
        elif clean_code.startswith("<?"):
            clean_code = clean_code[2:]
        if clean_code.endswith("?>"):
            clean_code = clean_code[:-2]

        full_code = wrapper + clean_code.strip()
        escaped = full_code.replace("'", "'\"'\"'")
        return await self.sandbox_manager.execute_command(f"php -r '{escaped}'", timeout=30)

    async def _test_python(self, code: str, param_name: str, test_command: str) -> Dict:
        """test Python command injection"""
        wrapper = f"""
import sys, os

class MockArgs:
    def get(self, key, default=None):
        if key == '{param_name}':
            return '{test_command}'
        return default

class MockRequest:
    args = MockArgs()
    form = MockArgs()
    values = MockArgs()

request = MockRequest()
sys.argv = ['script.py', '{test_command}']
os.environ['{param_name.upper()}'] = '{test_command}'

"""
        full_code = wrapper + code
        escaped = full_code.replace("'", "'\"'\"'")
        return await self.sandbox_manager.execute_command(f"python3 -c '{escaped}'", timeout=30)

    async def _test_javascript(self, code: str, param_name: str, test_command: str) -> Dict:
        """test JavaScript command injection"""
        wrapper = f"""
const req = {{
    query: {{ '{param_name}': '{test_command}' }},
    body: {{ '{param_name}': '{test_command}' }},
    params: {{ '{param_name}': '{test_command}' }},
}};
process.argv = ['node', 'script.js', '{test_command}'];
process.env['{param_name.upper()}'] = '{test_command}';

"""
        full_code = wrapper + code
        escaped = full_code.replace("'", "'\"'\"'")
        return await self.sandbox_manager.execute_command(f"node -e '{escaped}'", timeout=30)

    async def _test_java(self, code: str, param_name: str, test_command: str) -> Dict:
        """test Java command injection"""
        # Simplified processing - Java Requires complete class structure
        wrapper = f"""
import java.io.*;
import java.util.*;

public class Test {{
    public static void main(String[] args) throws Exception {{
        Map<String, String> params = new HashMap<>();
        params.put("{param_name}", "{test_command}");
        String[] argv = new String[]{{"{test_command}"}};

        {code}
    }}
}}
"""
        escaped = wrapper.replace("'", "'\"'\"'").replace("\\", "\\\\")
        return await self.sandbox_manager.execute_command(
            f"echo '{escaped}' > /tmp/Test.java && javac /tmp/Test.java 2>&1 && java -cp /tmp Test 2>&1",
            timeout=60
        )

    async def _test_go(self, code: str, param_name: str, test_command: str) -> Dict:
        """test Go command injection"""
        if "package main" not in code:
            code = f"""package main

import (
    "fmt"
    "os"
    "os/exec"
)

func main() {{
    os.Args = []string{{"program", "{test_command}"}}
    os.Setenv("{param_name.upper()}", "{test_command}")
    params := map[string]string{{"{param_name}": "{test_command}"}}
    _ = params

    {code}
}}
"""
        escaped = code.replace("'", "'\"'\"'").replace("\\", "\\\\")
        return await self.sandbox_manager.execute_command(
            f"echo '{escaped}' > /tmp/main.go && go run /tmp/main.go 2>&1",
            timeout=60
        )

    async def _test_ruby(self, code: str, param_name: str, test_command: str) -> Dict:
        """test Ruby command injection"""
        wrapper = f"""
ARGV[0] = "{test_command}"
ENV["{param_name.upper()}"] = "{test_command}"

def params
  @params ||= {{ "{param_name}" => "{test_command}" }}
end

"""
        full_code = wrapper + code
        escaped = full_code.replace("'", "'\"'\"'")
        return await self.sandbox_manager.execute_command(f"ruby -e '{escaped}'", timeout=30)

    async def _test_shell(self, code: str, param_name: str, test_command: str) -> Dict:
        """test Shell command injection"""
        wrapper = f"""#!/bin/bash
export {param_name.upper()}="{test_command}"
set -- "{test_command}"

"""
        full_code = wrapper + code
        escaped = full_code.replace("'", "'\"'\"'")
        return await self.sandbox_manager.execute_command(f"bash -c '{escaped}'", timeout=30)


# ============ SQL Injection testing tools ============

class SqlInjectionTestInput(BaseModel):
    """SQL Inject test input"""
    target_file: str = Field(..., description="target file path")
    param_name: str = Field(default="id", description="Inject parameter name")
    payload: str = Field(default="1' OR '1'='1", description="SQL Inject payload")
    language: str = Field(default="auto", description="language: auto, php, python, javascript, java, go, ruby")
    db_type: str = Field(default="mysql", description="Database type: mysql, postgresql, sqlite, oracle, mssql")


class SqlInjectionTestTool(AgentTool):
    """SQL Injection vulnerability testing tools"""

    # SQL error characteristics
    SQL_ERROR_PATTERNS = {
        "mysql": [
            r"SQL syntax.*MySQL",
            r"Warning.*mysql_",
            r"MySQLSyntaxErrorException",
            r"valid MySQL result",
            r"check the manual that corresponds to your MySQL",
            r"mysql_fetch",
            r"mysqli_",
        ],
        "postgresql": [
            r"PostgreSQL.*ERROR",
            r"Warning.*pg_",
            r"valid PostgreSQL result",
            r"Npgsql\.",
            r"PSQLException",
        ],
        "sqlite": [
            r"SQLite.*error",
            r"sqlite3\.OperationalError",
            r"SQLITE_ERROR",
            r"SQLite3::SQLException",
        ],
        "oracle": [
            r"ORA-\d{5}",
            r"Oracle error",
            r"Oracle.*Driver",
            r"Warning.*oci_",
        ],
        "mssql": [
            r"ODBC Driver.*SQL Server",
            r"SqlException",
            r"Unclosed quotation mark",
            r"SQL Server.*Error",
        ],
        "generic": [
            r"SQL syntax",
            r"unclosed quotation",
            r"quoted string not properly terminated",
            r"sql error",
            r"database error",
            r"query failed",
        ],
    }

    def __init__(self, sandbox_manager: Optional[SandboxManager] = None, project_root: str = "."):
        super().__init__()
        self.sandbox_manager = sandbox_manager or SandboxManager()
        self.project_root = project_root

    @property
    def name(self) -> str:
        return "test_sql_injection"

    @property
    def description(self) -> str:
        return """special test SQL Tools for injecting vulnerabilities.

Support database: MySQL, PostgreSQL, SQLite, Oracle, MSSQL

input:
- target_file: target file path
- param_name: Inject parameter name (Default 'id')
- payload: SQL Inject payload (Default "1' OR '1'='1")
- language: language (auto Automatic detection)
- db_type: Database type (Default mysql)

Commonly used Payload:
- boolean blind: "1' AND '1'='1"
- Union query: "1' UNION SELECT 1,2,3--"
- Error injection: "1' AND extractvalue(1,concat(0x7e,version()))--"
- time blind: "1' AND SLEEP(5)--"

Example:
{"target_file": "login.php", "param_name": "username", "payload": "admin'--"}"""

    @property
    def args_schema(self):
        return SqlInjectionTestInput

    def _detect_sql_error(self, output: str, db_type: str = "mysql") -> Optional[str]:
        """Detection SQL error characteristics"""
        output_lower = output.lower()

        # Detect specific database first
        patterns = self.SQL_ERROR_PATTERNS.get(db_type, [])
        for pattern in patterns:
            if re.search(pattern, output, re.IGNORECASE):
                return f"detected {db_type.upper()} Error: {pattern}"

        # Universal detection
        for pattern in self.SQL_ERROR_PATTERNS["generic"]:
            if re.search(pattern, output, re.IGNORECASE):
                return f"detected SQL Error: {pattern}"

        return None

    async def _execute(
        self,
        target_file: str,
        param_name: str = "id",
        payload: str = "1' OR '1'='1",
        language: str = "auto",
        db_type: str = "mysql",
        **kwargs
    ) -> ToolResult:
        """execute SQL Injection test"""
        try:
            await self.sandbox_manager.initialize()
        except Exception as e:
            logger.warning(f"Sandbox init failed: {e}")

        if not self.sandbox_manager.is_available:
            return ToolResult(success=False, error="Sandbox environment is not available")

        # Read target file
        full_path = os.path.join(self.project_root, target_file)
        if not os.path.exists(full_path):
            return ToolResult(success=False, error=f"File does not exist: {target_file}")

        with open(full_path, 'r', encoding='utf-8', errors='ignore') as f:
            code = f.read()

        # Detect language
        if language == "auto":
            ext = os.path.splitext(target_file)[1].lower()
            language = {".php": "php", ".py": "python", ".js": "javascript"}.get(ext, "php")

        # Execute tests
        result = await self._test_sql_injection(language, code, param_name, payload)

        # Analyze results
        is_vulnerable = False
        evidence = None

        if result.get("stdout") or result.get("stderr"):
            output = (result.get("stdout", "") + result.get("stderr", ""))
            error_detected = self._detect_sql_error(output, db_type)
            if error_detected:
                is_vulnerable = True
                evidence = error_detected

            # Detect data breaches
            if not is_vulnerable:
                leak_patterns = [
                    r"\d+\s*\|\s*\d+",  # Table output
                    r"admin|root|user",  # Username leaked
                    r"password|passwd|pwd",  # Password related
                ]
                for pattern in leak_patterns:
                    if re.search(pattern, output, re.IGNORECASE):
                        is_vulnerable = True
                        evidence = f"There may be a data breach: {pattern}"
                        break

        # build PoC
        poc = None
        if is_vulnerable:
            encoded_payload = payload.replace("'", "%27").replace(" ", "+")
            poc = f"curl 'http://target/{target_file}?{param_name}={encoded_payload}'"

        # Formatted output
        output_parts = [" SQL Inject test results\n"]
        output_parts.append(f"object file: {target_file}")
        output_parts.append(f"Database type: {db_type}")
        output_parts.append(f"Inject parameters: {param_name}")
        output_parts.append(f"Payload: {payload}")

        output_parts.append(f"\nexit code: {result.get('exit_code', -1)}")

        if result.get("stdout"):
            output_parts.append(f"\noutput:\n```\n{result['stdout'][:2000]}\n```")
        if result.get("stderr"):
            output_parts.append(f"\nError:\n```\n{result['stderr'][:1000]}\n```")

        if is_vulnerable:
            output_parts.append(f"\n\n **SQL Injection vulnerability confirmation!**")
            output_parts.append(f"evidence: {evidence}")
            if poc:
                output_parts.append(f"\nPoC: `{poc}`")
        else:
            output_parts.append(f"\n\n Unable to confirm SQL injection vulnerability")

        return ToolResult(
            success=True,
            data="\n".join(output_parts),
            metadata={
                "vulnerability_type": "sql_injection",
                "is_vulnerable": is_vulnerable,
                "evidence": evidence,
                "poc": poc,
                "db_type": db_type,
            }
        )

    async def _test_sql_injection(self, language: str, code: str, param_name: str, payload: str) -> Dict:
        """Based on language test SQL Inject"""
        # safe to use payload escape
        safe_payload = payload.replace("'", "\\'")

        if language == "php":
            # php -r No need <?php label
            wrapper = f"""$_GET['{param_name}'] = '{safe_payload}';
$_POST['{param_name}'] = '{safe_payload}';
$_REQUEST['{param_name}'] = '{safe_payload}';
error_reporting(E_ALL);
ini_set('display_errors', 1);
"""
            clean_code = code.strip()
            if clean_code.startswith("<?php"):
                clean_code = clean_code[5:]
            elif clean_code.startswith("<?"):
                clean_code = clean_code[2:]
            if clean_code.endswith("?>"):
                clean_code = clean_code[:-2]

            full_code = wrapper + clean_code.strip()
            escaped = full_code.replace("'", "'\"'\"'")
            return await self.sandbox_manager.execute_command(f"php -r '{escaped}'", timeout=30)

        elif language == "python":
            wrapper = f"""
import sys
class MockArgs:
    def get(self, key, default=None):
        if key == '{param_name}':
            return '''{safe_payload}'''
        return default

class MockRequest:
    args = MockArgs()
    form = MockArgs()

request = MockRequest()
"""
            full_code = wrapper + code
            escaped = full_code.replace("'", "'\"'\"'")
            return await self.sandbox_manager.execute_command(f"python3 -c '{escaped}'", timeout=30)

        else:
            return {"exit_code": -1, "stdout": "", "stderr": f"Unsupported language: {language}"}


# ============ XSS testing tools ============

class XssTestInput(BaseModel):
    """XSS test input"""
    target_file: str = Field(..., description="target file path")
    param_name: str = Field(default="input", description="Inject parameter name")
    payload: str = Field(default="<script>alert('XSS')</script>", description="XSS payload")
    xss_type: str = Field(default="reflected", description="XSS Type: reflected, stored, dom")
    language: str = Field(default="auto", description="language: auto, php, python, javascript")


class XssTestTool(AgentTool):
    """XSS Vulnerability testing tools"""

    XSS_PAYLOADS = [
        "<script>alert('XSS')</script>",
        "<img src=x onerror=alert('XSS')>",
        "<svg onload=alert('XSS')>",
        "javascript:alert('XSS')",
        "'><script>alert('XSS')</script>",
        "\"><script>alert('XSS')</script>",
        "<body onload=alert('XSS')>",
    ]

    def __init__(self, sandbox_manager: Optional[SandboxManager] = None, project_root: str = "."):
        super().__init__()
        self.sandbox_manager = sandbox_manager or SandboxManager()
        self.project_root = project_root

    @property
    def name(self) -> str:
        return "test_xss"

    @property
    def description(self) -> str:
        return """special test XSS (cross-site scripting) Vulnerability tools.

Support type: Reflected XSS, Stored XSS, DOM XSS

input:
- target_file: target file path
- param_name: Inject parameter name (Default 'input')
- payload: XSS payload (Default "<script>alert('XSS')</script>")
- xss_type: XSS Type (reflected, stored, dom)

Commonly used Payload:
- Script label: <script>alert('XSS')</script>
- event handling: <img src=x onerror=alert('XSS')>
- SVG: <svg onload=alert('XSS')>

Example:
{"target_file": "search.php", "param_name": "q", "payload": "<script>alert(1)</script>"}"""

    @property
    def args_schema(self):
        return XssTestInput

    async def _execute(
        self,
        target_file: str,
        param_name: str = "input",
        payload: str = "<script>alert('XSS')</script>",
        xss_type: str = "reflected",
        language: str = "auto",
        **kwargs
    ) -> ToolResult:
        """execute XSS test"""
        try:
            await self.sandbox_manager.initialize()
        except Exception as e:
            logger.warning(f"Sandbox init failed: {e}")

        if not self.sandbox_manager.is_available:
            return ToolResult(success=False, error="Sandbox environment is not available")

        # Read target file
        full_path = os.path.join(self.project_root, target_file)
        if not os.path.exists(full_path):
            return ToolResult(success=False, error=f"File does not exist: {target_file}")

        with open(full_path, 'r', encoding='utf-8', errors='ignore') as f:
            code = f.read()

        # Detect language
        if language == "auto":
            ext = os.path.splitext(target_file)[1].lower()
            language = {".php": "php", ".py": "python", ".js": "javascript"}.get(ext, "php")

        # Execute tests
        result = await self._test_xss(language, code, param_name, payload)

        # Analyze results - Check payload Whether it is reflected
        is_vulnerable = False
        evidence = None

        if result.get("stdout"):
            output = result["stdout"]

            # Check payload Whether to appear unchanged in the output
            if payload in output:
                is_vulnerable = True
                evidence = "XSS payload is reflected unchanged into the output"

            # Check if key characters are encoded
            elif "<script>" in payload and "<script>" not in output:
                if "&lt;script&gt;" in output:
                    evidence = "Payload Be HTML encoding (partial protection)"
                else:
                    evidence = "Payload does not appear in the output"

            # . support
            elif "onerror=" in payload or "onload=" in payload:
                if "onerror=" in output or "onload=" in output:
                    is_vulnerable = True
                    evidence = "event handler payload be reflected"

        # build PoC
        poc = None
        if is_vulnerable:
            encoded_payload = payload.replace("<", "%3C").replace(">", "%3E").replace("'", "%27")
            poc = f"curl 'http://target/{target_file}?{param_name}={encoded_payload}'"

        # Formatted output
        output_parts = [" XSS Test results\n"]
        output_parts.append(f"object file: {target_file}")
        output_parts.append(f"XSS Type: {xss_type}")
        output_parts.append(f"Inject parameters: {param_name}")
        output_parts.append(f"Payload: {payload}")

        output_parts.append(f"\nexit code: {result.get('exit_code', -1)}")

        if result.get("stdout"):
            output_parts.append(f"\noutput:\n```html\n{result['stdout'][:2000]}\n```")

        if is_vulnerable:
            output_parts.append(f"\n\n **XSS Vulnerability confirmation!**")
            output_parts.append(f"evidence: {evidence}")
            if poc:
                output_parts.append(f"\nPoC: `{poc}`")
        else:
            output_parts.append(f"\n\n Unable to confirm XSS loopholes")
            if evidence:
                output_parts.append(f"Remarks: {evidence}")

        return ToolResult(
            success=True,
            data="\n".join(output_parts),
            metadata={
                "vulnerability_type": "xss",
                "xss_type": xss_type,
                "is_vulnerable": is_vulnerable,
                "evidence": evidence,
                "poc": poc,
            }
        )

    async def _test_xss(self, language: str, code: str, param_name: str, payload: str) -> Dict:
        """test XSS"""
        # escape payload special characters in
        safe_payload = payload.replace("'", "\\'").replace('"', '\\"')

        if language == "php":
            # php -r No need <?php label
            wrapper = f"""$_GET['{param_name}'] = '{safe_payload}';
$_POST['{param_name}'] = '{safe_payload}';
$_REQUEST['{param_name}'] = '{safe_payload}';
"""
            clean_code = code.strip()
            if clean_code.startswith("<?php"):
                clean_code = clean_code[5:]
            elif clean_code.startswith("<?"):
                clean_code = clean_code[2:]
            if clean_code.endswith("?>"):
                clean_code = clean_code[:-2]

            full_code = wrapper + clean_code.strip()
            escaped = full_code.replace("'", "'\"'\"'")
            return await self.sandbox_manager.execute_command(f"php -r '{escaped}'", timeout=30)

        elif language == "python":
            wrapper = f"""
class MockArgs:
    def get(self, key, default=None):
        if key == '{param_name}':
            return '''{safe_payload}'''
        return default

class MockRequest:
    args = MockArgs()
    form = MockArgs()

request = MockRequest()
"""
            full_code = wrapper + code
            escaped = full_code.replace("'", "'\"'\"'")
            return await self.sandbox_manager.execute_command(f"python3 -c '{escaped}'", timeout=30)

        else:
            return {"exit_code": -1, "stdout": "", "stderr": f"Unsupported language: {language}"}


# ============ Path traversal testing tool ============

class PathTraversalTestInput(BaseModel):
    """Path traversal test input"""
    target_file: str = Field(..., description="target file path")
    param_name: str = Field(default="file", description="File parameter name")
    payload: str = Field(default="../../../etc/passwd", description="path traversal payload")
    language: str = Field(default="auto", description="language")


class PathTraversalTestTool(AgentTool):
    """Path traversal vulnerability testing tool"""

    TRAVERSAL_PAYLOADS = [
        "../../../etc/passwd",
        "....//....//....//etc/passwd",
        "..%2f..%2f..%2fetc/passwd",
        "..%252f..%252f..%252fetc/passwd",
        "/etc/passwd",
        "....\\....\\....\\windows\\win.ini",
        "..\\..\\..\\windows\\win.ini",
    ]

    SENSITIVE_FILES = {
        "unix": [
            "/etc/passwd",
            "/etc/shadow",
            "/etc/hosts",
            "/proc/self/environ",
            "/var/log/apache2/access.log",
        ],
        "windows": [
            "C:\\Windows\\win.ini",
            "C:\\Windows\\System32\\drivers\\etc\\hosts",
            "C:\\boot.ini",
        ]
    }

    def __init__(self, sandbox_manager: Optional[SandboxManager] = None, project_root: str = "."):
        super().__init__()
        self.sandbox_manager = sandbox_manager or SandboxManager()
        self.project_root = project_root

    @property
    def name(self) -> str:
        return "test_path_traversal"

    @property
    def description(self) -> str:
        return """Specially test path traversal/LFI/RFI Vulnerability tools.

input:
- target_file: target file path
- param_name: File parameter name (Default 'file')
- payload: path traversal payload (Default "../../../etc/passwd")

Commonly used Payload:
- Unix: ../../../etc/passwd
- encoding bypass: ..%2f..%2f..%2fetc/passwd
- Double write bypass: ....//....//....//etc/passwd
- Windows: ..\\..\\..\\windows\\win.ini

Example:
{"target_file": "download.php", "param_name": "file", "payload": "../../../etc/passwd"}"""

    @property
    def args_schema(self):
        return PathTraversalTestInput

    async def _execute(
        self,
        target_file: str,
        param_name: str = "file",
        payload: str = "../../../etc/passwd",
        language: str = "auto",
        **kwargs
    ) -> ToolResult:
        """Perform path traversal testing"""
        try:
            await self.sandbox_manager.initialize()
        except Exception as e:
            logger.warning(f"Sandbox init failed: {e}")

        if not self.sandbox_manager.is_available:
            return ToolResult(success=False, error="Sandbox environment is not available")

        # Read target file
        full_path = os.path.join(self.project_root, target_file)
        if not os.path.exists(full_path):
            return ToolResult(success=False, error=f"File does not exist: {target_file}")

        with open(full_path, 'r', encoding='utf-8', errors='ignore') as f:
            code = f.read()

        # Detect language
        if language == "auto":
            ext = os.path.splitext(target_file)[1].lower()
            language = {".php": "php", ".py": "python", ".js": "javascript"}.get(ext, "php")

        # Execute tests
        result = await self._test_traversal(language, code, param_name, payload)

        # Analyze results
        is_vulnerable = False
        evidence = None

        if result.get("stdout"):
            output = result["stdout"]

            # Detect sensitive file content characteristics
            passwd_patterns = [
                r"root:.*:0:0:",
                r"daemon:.*:",
                r"nobody:.*:",
                r"www-data:",
            ]

            for pattern in passwd_patterns:
                if re.search(pattern, output):
                    is_vulnerable = True
                    evidence = "Read successfully /etc/passwd File content"
                    break

            # Windows Features
            if not is_vulnerable:
                win_patterns = [
                    r"\[fonts\]",
                    r"\[extensions\]",
                    r"for 16-bit app support",
                ]
                for pattern in win_patterns:
                    if re.search(pattern, output, re.IGNORECASE):
                        is_vulnerable = True
                        evidence = "Read successfully Windows System files"
                        break

        # build PoC
        poc = None
        if is_vulnerable:
            encoded_payload = payload.replace("../", "..%2f")
            poc = f"curl 'http://target/{target_file}?{param_name}={encoded_payload}'"

        # Formatted output
        output_parts = [" Path traversal test results\n"]
        output_parts.append(f"object file: {target_file}")
        output_parts.append(f"Parameter name: {param_name}")
        output_parts.append(f"Payload: {payload}")

        output_parts.append(f"\nexit code: {result.get('exit_code', -1)}")

        if result.get("stdout"):
            output_parts.append(f"\noutput:\n```\n{result['stdout'][:2000]}\n```")

        if is_vulnerable:
            output_parts.append(f"\n\n **Path traversal vulnerability confirmation!**")
            output_parts.append(f"evidence: {evidence}")
            if poc:
                output_parts.append(f"\nPoC: `{poc}`")
        else:
            output_parts.append(f"\n\n Unable to identify path traversal vulnerability")

        return ToolResult(
            success=True,
            data="\n".join(output_parts),
            metadata={
                "vulnerability_type": "path_traversal",
                "is_vulnerable": is_vulnerable,
                "evidence": evidence,
                "poc": poc,
            }
        )

    async def _test_traversal(self, language: str, code: str, param_name: str, payload: str) -> Dict:
        """Test path traversal"""
        if language == "php":
            # php -r No need <?php label
            wrapper = f"""$_GET['{param_name}'] = '{payload}';
$_POST['{param_name}'] = '{payload}';
$_REQUEST['{param_name}'] = '{payload}';
"""
            clean_code = code.strip()
            if clean_code.startswith("<?php"):
                clean_code = clean_code[5:]
            elif clean_code.startswith("<?"):
                clean_code = clean_code[2:]
            if clean_code.endswith("?>"):
                clean_code = clean_code[:-2]

            full_code = wrapper + clean_code.strip()
            escaped = full_code.replace("'", "'\"'\"'")
            return await self.sandbox_manager.execute_command(f"php -r '{escaped}'", timeout=30)

        elif language == "python":
            wrapper = f"""
class MockArgs:
    def get(self, key, default=None):
        if key == '{param_name}':
            return '{payload}'
        return default

class MockRequest:
    args = MockArgs()

request = MockRequest()
"""
            full_code = wrapper + code
            escaped = full_code.replace("'", "'\"'\"'")
            return await self.sandbox_manager.execute_command(f"python3 -c '{escaped}'", timeout=30)

        else:
            return {"exit_code": -1, "stdout": "", "stderr": f"Unsupported language: {language}"}


# ============ SSTI (Server-side template injection) testing tools ============

class SstiTestInput(BaseModel):
    """SSTI test input"""
    target_file: str = Field(..., description="target file path")
    param_name: str = Field(default="name", description="Inject parameter name")
    payload: str = Field(default="{{7*7}}", description="SSTI payload")
    template_engine: str = Field(default="auto", description="template engine: auto, jinja2, twig, freemarker, velocity, smarty")


class SstiTestTool(AgentTool):
    """SSTI (Server-side template injection) Vulnerability testing tools"""

    SSTI_PAYLOADS = {
        "jinja2": [
            "{{7*7}}",
            "{{config}}",
            "{{''.__class__.__mro__[2].__subclasses__()}}",
        ],
        "twig": [
            "{{7*7}}",
            "{{_self.env.getFilter('id')}}",
        ],
        "freemarker": [
            "${7*7}",
            "<#assign ex=\"freemarker.template.utility.Execute\"?new()>${ex(\"id\")}",
        ],
        "velocity": [
            "#set($x=7*7)$x",
            "#set($str=$class.inspect(\"java.lang.Runtime\").type.getRuntime().exec(\"id\"))",
        ],
        "smarty": [
            "{7*7}",
            "{php}echo `id`;{/php}",
        ],
    }

    def __init__(self, sandbox_manager: Optional[SandboxManager] = None, project_root: str = "."):
        super().__init__()
        self.sandbox_manager = sandbox_manager or SandboxManager()
        self.project_root = project_root

    @property
    def name(self) -> str:
        return "test_ssti"

    @property
    def description(self) -> str:
        return """special test SSTI (Server-side template injection) Vulnerability tools.

Support template engine: Jinja2, Twig, Freemarker, Velocity, Smarty

input:
- target_file: target file path
- param_name: Inject parameter name
- payload: SSTI payload (Default "{{7*7}}")
- template_engine: Template engine type

Commonly used Payload:
- Jinja2/Twig: {{7*7}}, {{config}}
- Freemarker: ${7*7}
- Velocity: #set($x=7*7)$x
- Smarty: {7*7}

Example:
{"target_file": "render.py", "param_name": "name", "payload": "{{7*7}}", "template_engine": "jinja2"}"""

    @property
    def args_schema(self):
        return SstiTestInput

    async def _execute(
        self,
        target_file: str,
        param_name: str = "name",
        payload: str = "{{7*7}}",
        template_engine: str = "auto",
        **kwargs
    ) -> ToolResult:
        """execute SSTI test"""
        try:
            await self.sandbox_manager.initialize()
        except Exception as e:
            logger.warning(f"Sandbox init failed: {e}")

        if not self.sandbox_manager.is_available:
            return ToolResult(success=False, error="Sandbox environment is not available")

        # Read target file
        full_path = os.path.join(self.project_root, target_file)
        if not os.path.exists(full_path):
            return ToolResult(success=False, error=f"File does not exist: {target_file}")

        with open(full_path, 'r', encoding='utf-8', errors='ignore') as f:
            code = f.read()

        # Detect languages and template engines
        ext = os.path.splitext(target_file)[1].lower()
        language = {".php": "php", ".py": "python", ".js": "javascript", ".java": "java"}.get(ext, "python")

        if template_engine == "auto":
            if "jinja" in code.lower() or "render_template" in code:
                template_engine = "jinja2"
            elif "twig" in code.lower():
                template_engine = "twig"
            elif "freemarker" in code.lower():
                template_engine = "freemarker"
            else:
                template_engine = "jinja2"

        # Execute tests
        result = await self._test_ssti(language, code, param_name, payload)

        # Analyze results
        is_vulnerable = False
        evidence = None

        if result.get("stdout"):
            output = result["stdout"]

            # Check the results of mathematical expression calculations
            if "{{7*7}}" in payload or "${7*7}" in payload or "{7*7}" in payload:
                if "49" in output:
                    is_vulnerable = True
                    evidence = "template expression 7*7 is calculated as 49"

            # Detect configuration leaks
            if "{{config}}" in payload:
                if "secret" in output.lower() or "debug" in output.lower():
                    is_vulnerable = True
                    evidence = "Templates have access to configuration objects"

            # Detect command execution
            if "id" in payload or "whoami" in payload:
                if "uid=" in output or "root" in output.lower():
                    is_vulnerable = True
                    evidence = "SSTI Lead to remote code execution"

        # build PoC
        poc = None
        if is_vulnerable:
            encoded_payload = payload.replace("{", "%7B").replace("}", "%7D")
            poc = f"curl 'http://target/{target_file}?{param_name}={encoded_payload}'"

        # Formatted output
        output_parts = [" SSTI Test results\n"]
        output_parts.append(f"object file: {target_file}")
        output_parts.append(f"template engine: {template_engine}")
        output_parts.append(f"Parameter name: {param_name}")
        output_parts.append(f"Payload: {payload}")

        output_parts.append(f"\nexit code: {result.get('exit_code', -1)}")

        if result.get("stdout"):
            output_parts.append(f"\noutput:\n```\n{result['stdout'][:2000]}\n```")

        if is_vulnerable:
            output_parts.append(f"\n\n **SSTI Vulnerability confirmation!**")
            output_parts.append(f"evidence: {evidence}")
            if poc:
                output_parts.append(f"\nPoC: `{poc}`")
        else:
            output_parts.append(f"\n\n Unable to confirm SSTI loopholes")

        return ToolResult(
            success=True,
            data="\n".join(output_parts),
            metadata={
                "vulnerability_type": "ssti",
                "template_engine": template_engine,
                "is_vulnerable": is_vulnerable,
                "evidence": evidence,
                "poc": poc,
            }
        )

    async def _test_ssti(self, language: str, code: str, param_name: str, payload: str) -> Dict:
        """test SSTI"""
        safe_payload = payload.replace("'", "\\'")

        if language == "python":
            wrapper = f"""
class MockArgs:
    def get(self, key, default=None):
        if key == '{param_name}':
            return '''{safe_payload}'''
        return default

class MockRequest:
    args = MockArgs()
    form = MockArgs()

request = MockRequest()
"""
            full_code = wrapper + code
            escaped = full_code.replace("'", "'\"'\"'")
            return await self.sandbox_manager.execute_command(f"python3 -c '{escaped}'", timeout=30)

        elif language == "php":
            # php -r No need <?php label
            wrapper = f"""$_GET['{param_name}'] = '{safe_payload}';
$_POST['{param_name}'] = '{safe_payload}';
"""
            clean_code = code.strip()
            if clean_code.startswith("<?php"):
                clean_code = clean_code[5:]
            elif clean_code.startswith("<?"):
                clean_code = clean_code[2:]
            if clean_code.endswith("?>"):
                clean_code = clean_code[:-2]

            full_code = wrapper + clean_code.strip()
            escaped = full_code.replace("'", "'\"'\"'")
            return await self.sandbox_manager.execute_command(f"php -r '{escaped}'", timeout=30)

        else:
            return {"exit_code": -1, "stdout": "", "stderr": f"Unsupported language: {language}"}


# ============ Deserialization testing tool ============

class DeserializationTestInput(BaseModel):
    """Deserialize test input"""
    target_file: str = Field(..., description="target file path")
    language: str = Field(default="auto", description="language: auto, php, python, java, ruby")
    payload_type: str = Field(default="detect", description="payload Type: detect, pickle, yaml, php_serialize")


class DeserializationTestTool(AgentTool):
    """Deserialization vulnerability testing tool"""

    def __init__(self, sandbox_manager: Optional[SandboxManager] = None, project_root: str = "."):
        super().__init__()
        self.sandbox_manager = sandbox_manager or SandboxManager()
        self.project_root = project_root

    @property
    def name(self) -> str:
        return "test_deserialization"

    @property
    def description(self) -> str:
        return """Tools for testing insecure deserialization vulnerabilities.

Supported languages: PHP (unserialize), Python (pickle, yaml), Java, Ruby (Marshal)

input:
- target_file: target file path
- language: language
- payload_type: payload Type (detect Automatic detection)

detection mode:
- Analyze your code for dangerous deserialization calls
- Detect whether user-controllable data enters the deserialization function

hazard function:
- PHP: unserialize()
- Python: pickle.loads(), yaml.load(), eval()
- Java: ObjectInputStream.readObject()
- Ruby: Marshal.load()

Example:
{"target_file": "api.py", "language": "python"}"""

    @property
    def args_schema(self):
        return DeserializationTestInput

    async def _execute(
        self,
        target_file: str,
        language: str = "auto",
        payload_type: str = "detect",
        **kwargs
    ) -> ToolResult:
        """Perform deserialization vulnerability detection"""
        # Read target file
        full_path = os.path.join(self.project_root, target_file)
        if not os.path.exists(full_path):
            return ToolResult(success=False, error=f"File does not exist: {target_file}")

        with open(full_path, 'r', encoding='utf-8', errors='ignore') as f:
            code = f.read()

        # Detect language
        if language == "auto":
            ext = os.path.splitext(target_file)[1].lower()
            language = {
                ".php": "php",
                ".py": "python",
                ".java": "java",
                ".rb": "ruby",
            }.get(ext, "unknown")

        # Analyze deserialization calls in code
        is_vulnerable = False
        evidence = None
        dangerous_calls = []

        if language == "php":
            # PHP Deserialization
            patterns = [
                (r"unserialize\s*\(\s*\$_(GET|POST|REQUEST|COOKIE)", "Deserialize user input directly"),
                (r"unserialize\s*\(", "Use unserialize"),
            ]
            for pattern, desc in patterns:
                if re.search(pattern, code, re.IGNORECASE):
                    dangerous_calls.append(desc)
                    if "$_" in pattern:
                        is_vulnerable = True
                        evidence = desc

        elif language == "python":
            # Python Deserialization
            patterns = [
                (r"pickle\.loads?\s*\(", "Use pickle"),
                (r"yaml\.load\s*\([^)]*Loader\s*=\s*None", "yaml.load Unsafe call"),
                (r"yaml\.unsafe_load", "yaml.unsafe_load"),
                (r"marshal\.loads?\s*\(", "Use marshal"),
                (r"shelve\.open", "Use shelve"),
            ]
            for pattern, desc in patterns:
                if re.search(pattern, code):
                    dangerous_calls.append(desc)
                    # Check if user controllable
                    if "request" in code.lower() or "input" in code.lower():
                        is_vulnerable = True
                        evidence = f"{desc} and may accept user input"

        elif language == "java":
            # Java Deserialization
            patterns = [
                (r"ObjectInputStream", "Use ObjectInputStream"),
                (r"readObject\s*\(\s*\)", "call readObject"),
                (r"XMLDecoder", "Use XMLDecoder"),
            ]
            for pattern, desc in patterns:
                if re.search(pattern, code):
                    dangerous_calls.append(desc)

        elif language == "ruby":
            # Ruby Deserialization
            patterns = [
                (r"Marshal\.load", "Use Marshal.load"),
                (r"YAML\.load", "Use YAML.load"),
            ]
            for pattern, desc in patterns:
                if re.search(pattern, code):
                    dangerous_calls.append(desc)

        # Formatted output
        output_parts = [" Deserialization vulnerability detection results\n"]
        output_parts.append(f"object file: {target_file}")
        output_parts.append(f"language: {language}")

        if dangerous_calls:
            output_parts.append(f"\nDangerous calls discovered:")
            for call in dangerous_calls:
                output_parts.append(f"  - {call}")

        if is_vulnerable:
            output_parts.append(f"\n\n **There is a risk of deserialization vulnerability!**")
            output_parts.append(f"evidence: {evidence}")
            output_parts.append(f"\nSuggestions: To avoid deserializing untrusted data, use JSON etc. safe format")
        elif dangerous_calls:
            output_parts.append(f"\n\n There are potential risks")
            output_parts.append(f"Suggestions: Check whether the source of deserialized data is trusted")
        else:
            output_parts.append(f"\n\n No obvious deserialization vulnerability found")

        return ToolResult(
            success=True,
            data="\n".join(output_parts),
            metadata={
                "vulnerability_type": "deserialization",
                "language": language,
                "is_vulnerable": is_vulnerable,
                "evidence": evidence,
                "dangerous_calls": dangerous_calls,
            }
        )


# ============ Universal vulnerability testing tool ============

class UniversalVulnTestInput(BaseModel):
    """Common vulnerability testing input"""
    target_file: str = Field(..., description="target file path")
    vuln_type: str = Field(..., description="Vulnerability type: command_injection, sql_injection, xss, path_traversal, ssti, deserialization")
    param_name: str = Field(default="input", description="Parameter name")
    payload: Optional[str] = Field(default=None, description="Customize payload")
    language: str = Field(default="auto", description="language")


class UniversalVulnTestTool(AgentTool):
    """Universal vulnerability testing tool - Automatically select the appropriate tester"""

    def __init__(self, sandbox_manager: Optional[SandboxManager] = None, project_root: str = "."):
        super().__init__()
        self.sandbox_manager = sandbox_manager or SandboxManager()
        self.project_root = project_root

        # Initialize all vulnerability testers
        self._testers = {
            "command_injection": CommandInjectionTestTool(sandbox_manager, project_root),
            "cmd": CommandInjectionTestTool(sandbox_manager, project_root),
            "rce": CommandInjectionTestTool(sandbox_manager, project_root),
            "sql_injection": SqlInjectionTestTool(sandbox_manager, project_root),
            "sqli": SqlInjectionTestTool(sandbox_manager, project_root),
            "xss": XssTestTool(sandbox_manager, project_root),
            "path_traversal": PathTraversalTestTool(sandbox_manager, project_root),
            "lfi": PathTraversalTestTool(sandbox_manager, project_root),
            "rfi": PathTraversalTestTool(sandbox_manager, project_root),
            "ssti": SstiTestTool(sandbox_manager, project_root),
            "deserialization": DeserializationTestTool(sandbox_manager, project_root),
        }

        # Default payloads
        self._default_payloads = {
            "command_injection": "id",
            "sql_injection": "1' OR '1'='1",
            "xss": "<script>alert('XSS')</script>",
            "path_traversal": "../../../etc/passwd",
            "ssti": "{{7*7}}",
        }

    @property
    def name(self) -> str:
        return "vuln_test"

    @property
    def description(self) -> str:
        return """A universal vulnerability testing tool that supports automated testing of multiple vulnerability types.

Supported vulnerability types:
- command_injection (cmd/rce): command injection
- sql_injection (sqli): SQL Inject
- xss: cross-site scripting
- path_traversal (lfi/rfi): path traversal
- ssti: Server-side template injection
- deserialization: Unsafe deserialization

input:
- target_file: target file path
- vuln_type: Vulnerability type
- param_name: Parameter name
- payload: Customize payload (Optional)
- language: language (auto Automatic detection)

Example:
1. command injection: {"target_file": "api.php", "vuln_type": "command_injection", "param_name": "cmd"}
2. SQL Inject: {"target_file": "login.php", "vuln_type": "sql_injection", "param_name": "username", "payload": "admin'--"}
3. XSS: {"target_file": "search.php", "vuln_type": "xss", "param_name": "q"}"""

    @property
    def args_schema(self):
        return UniversalVulnTestInput

    async def _execute(
        self,
        target_file: str,
        vuln_type: str,
        param_name: str = "input",
        payload: Optional[str] = None,
        language: str = "auto",
        **kwargs
    ) -> ToolResult:
        """Perform common vulnerability testing"""
        vuln_type = vuln_type.lower().strip()

        tester = self._testers.get(vuln_type)
        if not tester:
            return ToolResult(
                success=False,
                error=f"Unsupported vulnerability types: {vuln_type}. support: {list(self._testers.keys())}",
            )

        # Use default payload
        if not payload:
            payload = self._default_payloads.get(vuln_type, "test")

        # Build test parameters
        test_kwargs = {
            "target_file": target_file,
            "param_name": param_name,
            "language": language,
        }

        # Add specific parameters based on vulnerability type
        if vuln_type in ["command_injection", "cmd", "rce"]:
            test_kwargs["test_command"] = payload
        elif vuln_type in ["sql_injection", "sqli"]:
            test_kwargs["payload"] = payload
        elif vuln_type == "xss":
            test_kwargs["payload"] = payload
        elif vuln_type in ["path_traversal", "lfi", "rfi"]:
            test_kwargs["payload"] = payload
        elif vuln_type == "ssti":
            test_kwargs["payload"] = payload

        return await tester._execute(**test_kwargs)
