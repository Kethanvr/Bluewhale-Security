"""
Multilingual code testing tool
support PHP, Python, JavaScript, Java, Go, Ruby Sandbox testing for other languages
"""

import asyncio
import json
import logging
import os
import tempfile
from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field
from dataclasses import dataclass

from .base import AgentTool, ToolResult
from .sandbox_tool import SandboxManager

logger = logging.getLogger(__name__)


# ============ Common language testing base class ============

class LanguageTestInput(BaseModel):
    """Universal Input for Language Testing"""
    code: Optional[str] = Field(default=None, description="code to execute (with file_path Choose one of the two)")
    file_path: Optional[str] = Field(default=None, description="File path in the project (with code Choose one of the two)")
    params: Optional[Dict[str, str]] = Field(default=None, description="Simulated request parameters")
    env_vars: Optional[Dict[str, str]] = Field(default=None, description="environment variables")
    timeout: int = Field(default=30, description="Timeout (seconds)")


class BaseLanguageTestTool(AgentTool):
    """Language testing tool base class"""

    LANGUAGE_NAME = "unknown"
    LANGUAGE_CMD = "echo"
    FILE_EXTENSION = ".txt"

    def __init__(self, sandbox_manager: Optional[SandboxManager] = None, project_root: str = "."):
        super().__init__()
        self.sandbox_manager = sandbox_manager or SandboxManager()
        self.project_root = project_root

    @property
    def args_schema(self):
        return LanguageTestInput

    def _read_file(self, file_path: str) -> Optional[str]:
        """Read file contents"""
        full_path = os.path.join(self.project_root, file_path)
        if not os.path.exists(full_path):
            return None
        with open(full_path, 'r', encoding='utf-8', errors='ignore') as f:
            return f.read()

    def _build_wrapper_code(self, code: str, params: Optional[Dict[str, str]]) -> str:
        """Build wrapper code - Subclass implementation"""
        raise NotImplementedError

    def _build_command(self, code: str) -> str:
        """Build execution command - Subclass implementation"""
        raise NotImplementedError

    def _analyze_output(self, result: Dict[str, Any], params: Optional[Dict[str, str]]) -> Dict[str, Any]:
        """Analyze output results"""
        is_vulnerable = False
        evidence = None

        if result["exit_code"] == 0 and result.get("stdout"):
            stdout = result["stdout"].strip().lower()

            # General vulnerability signature detection
            vuln_indicators = [
                ("uid=", "Command execution successful (uid)"),
                ("root:", "Command execution successful (passwd)"),
                ("www-data", "Command execution successful (www-data)"),
                ("nobody", "Command execution successful (nobody)"),
                ("daemon", "Command execution successful (daemon)"),
                ("/bin/", "Path leakage"),
                ("/etc/", "Sensitive path access"),
                ("sql syntax", "SQL Error"),
                ("mysql", "Database information leakage"),
                ("postgresql", "Database information leakage"),
                ("sqlite", "Database information leakage"),
                ("syntax error", "code execution error"),
                ("stack trace", "Stack trace leak"),
                ("exception", "Abnormal information leakage"),
            ]

            for indicator, desc in vuln_indicators:
                if indicator in stdout:
                    is_vulnerable = True
                    evidence = f"{desc}: The output contains '{indicator}'"
                    break

            # Check whether the parameters are executed
            if params and not is_vulnerable:
                for key, value in params.items():
                    if value.lower() in stdout:
                        is_vulnerable = True
                        evidence = f"parameters '{key}' The value of appears in the output"
                        break

        return {
            "is_vulnerable": is_vulnerable,
            "evidence": evidence,
        }

    async def _execute(
        self,
        code: Optional[str] = None,
        file_path: Optional[str] = None,
        params: Optional[Dict[str, str]] = None,
        env_vars: Optional[Dict[str, str]] = None,
        timeout: int = 30,
        **kwargs
    ) -> ToolResult:
        """Perform language testing"""
        try:
            await self.sandbox_manager.initialize()
        except Exception as e:
            logger.warning(f"Sandbox init failed: {e}")

        if not self.sandbox_manager.is_available:
            return ToolResult(
                success=False,
                error="Sandbox environment is not available (Docker Unavailable)",
            )

        # Get code
        if file_path:
            code = self._read_file(file_path)
            if code is None:
                return ToolResult(
                    success=False,
                    error=f"File does not exist: {file_path}",
                )

        if not code:
            return ToolResult(
                success=False,
                error="required code or file_path",
            )

        # Build wrapper code
        wrapped_code = self._build_wrapper_code(code, params)

        # Build command
        command = self._build_command(wrapped_code)

        # execute
        result = await self.sandbox_manager.execute_command(
            command=command,
            timeout=timeout,
            env=env_vars,
        )

        # Analyze results
        analysis = self._analyze_output(result, params)

        # Formatted output
        output_parts = [f" {self.LANGUAGE_NAME} Test results\n"]

        if file_path:
            output_parts.append(f"File: {file_path}")
        if params:
            output_parts.append(f"parameters: {json.dumps(params, ensure_ascii=False)}")

        output_parts.append(f"\nexit code: {result['exit_code']}")

        if result["stdout"]:
            stdout = result["stdout"][:3000]
            output_parts.append(f"\noutput:\n```\n{stdout}\n```")

        if result["stderr"]:
            stderr = result["stderr"][:1000]
            output_parts.append(f"\nError:\n```\n{stderr}\n```")

        if analysis["is_vulnerable"]:
            output_parts.append(f"\n **Vulnerability confirmation**: {analysis['evidence']}")
        else:
            output_parts.append(f"\n Unable to confirm vulnerability")

        return ToolResult(
            success=True,
            data="\n".join(output_parts),
            metadata={
                "exit_code": result["exit_code"],
                "is_vulnerable": analysis["is_vulnerable"],
                "evidence": analysis["evidence"],
                "language": self.LANGUAGE_NAME,
            }
        )


# ============ PHP testing tools ============

class PhpTestTool(BaseLanguageTestTool):
    """PHP Code testing tools"""

    LANGUAGE_NAME = "PHP"
    LANGUAGE_CMD = "php"
    FILE_EXTENSION = ".php"

    @property
    def name(self) -> str:
        return "php_test"

    @property
    def description(self) -> str:
        return """Test in sandbox PHP Code, supports simulation $_GET/$_POST/$_REQUEST parameters.

input:
- code: PHP code (with file_path Choose one of the two)
- file_path: in the project PHP file path
- params: Simulation parameters such as {"cmd": "whoami", "id": "1"}
- timeout: Timeout seconds

Example:
1. test file: {"file_path": "vuln.php", "params": {"cmd": "whoami"}}
2. test code: {"code": "<?php echo shell_exec($_GET['cmd']); ?>", "params": {"cmd": "id"}}"""

    def _build_wrapper_code(self, code: str, params: Optional[Dict[str, str]]) -> str:
        """build PHP wrapper code

        Note: php -r No need <?php tag, so what is generated here is pure PHP code
        """
        wrapper_parts = []

        # Simulate superglobal variables
        if params:
            for key, value in params.items():
                escaped_value = value.replace("'", "\\'")
                wrapper_parts.append(f"$_GET['{key}'] = '{escaped_value}';")
                wrapper_parts.append(f"$_POST['{key}'] = '{escaped_value}';")
                wrapper_parts.append(f"$_REQUEST['{key}'] = '{escaped_value}';")

        # Clean up the original code PHP tag (because php -r don't need them)
        clean_code = code.strip()
        if clean_code.startswith("<?php"):
            clean_code = clean_code[5:].strip()
        elif clean_code.startswith("<?"):
            clean_code = clean_code[2:].strip()
        if clean_code.endswith("?>"):
            clean_code = clean_code[:-2].strip()

        wrapper_parts.append(clean_code)

        return "\n".join(wrapper_parts)

    def _build_command(self, code: str) -> str:
        """build PHP execute command"""
        escaped_code = code.replace("'", "'\"'\"'")
        return f"php -r '{escaped_code}'"


# ============ Python testing tools ============

class PythonTestInput(LanguageTestInput):
    """Python test input"""
    flask_mode: bool = Field(default=False, description="Whether to simulate Flask request environment")
    django_mode: bool = Field(default=False, description="Whether to simulate Django request environment")


class PythonTestTool(BaseLanguageTestTool):
    """Python Code testing tools"""

    LANGUAGE_NAME = "Python"
    LANGUAGE_CMD = "python3"
    FILE_EXTENSION = ".py"

    @property
    def name(self) -> str:
        return "python_test"

    @property
    def description(self) -> str:
        return """Test in sandbox Python Code, supports simulation Flask/Django Request parameters.

input:
- code: Python code (with file_path Choose one of the two)
- file_path: in the project Python file path
- params: Simulation parameters such as {"cmd": "whoami", "user_id": "1"}
- flask_mode: Whether to simulate Flask request.args/form
- django_mode: Whether to simulate Django request.GET/POST
- timeout: Timeout seconds

Example:
1. Flask mode: {"file_path": "app.py", "params": {"cmd": "id"}, "flask_mode": true}
2. Command line parameters: {"code": "import os; os.system(input())", "params": {"input": "whoami"}}"""

    @property
    def args_schema(self):
        return PythonTestInput

    def _build_wrapper_code(self, code: str, params: Optional[Dict[str, str]],
                           flask_mode: bool = False, django_mode: bool = False) -> str:
        """build Python wrapper code"""
        wrapper_parts = []

        if params:
            if flask_mode:
                # Simulation Flask request
                wrapper_parts.append("""
class MockMultiDict(dict):
    def get(self, key, default=None, type=None):
        value = super().get(key, default)
        if type and value is not None:
            try:
                return type(value)
            except:
                return default
        return value
    def getlist(self, key):
        value = self.get(key)
        return [value] if value else []

class MockRequest:
    def __init__(self, params):
        self.args = MockMultiDict(params)
        self.form = MockMultiDict(params)
        self.values = MockMultiDict(params)
        self.data = params
        self.json = params
        self.method = 'GET'
        self.path = '/'
        self.headers = {}
    def get_json(self, force=False, silent=False):
        return self.json

import sys
sys.modules['flask'] = type(sys)('flask')
""")
                params_str = json.dumps(params)
                wrapper_parts.append(f"request = MockRequest({params_str})")

            elif django_mode:
                # Simulation Django request
                wrapper_parts.append("""
class MockQueryDict(dict):
    def get(self, key, default=None):
        return super().get(key, default)
    def getlist(self, key):
        value = self.get(key)
        return [value] if value else []

class MockRequest:
    def __init__(self, params):
        self.GET = MockQueryDict(params)
        self.POST = MockQueryDict(params)
        self.method = 'GET'
        self.path = '/'
        self.META = {}
        self.body = b''
""")
                params_str = json.dumps(params)
                wrapper_parts.append(f"request = MockRequest({params_str})")
            else:
                # Normal mode: Set command line parameters and environment variables
                wrapper_parts.append("import sys, os")
                args = ["script.py"] + list(params.values())
                wrapper_parts.append(f"sys.argv = {args}")
                for key, value in params.items():
                    wrapper_parts.append(f"os.environ['{key.upper()}'] = '{value}'")

        wrapper_parts.append(code)
        return "\n".join(wrapper_parts)

    def _build_command(self, code: str) -> str:
        """build Python execute command"""
        escaped_code = code.replace("'", "'\"'\"'")
        return f"python3 -c '{escaped_code}'"

    async def _execute(
        self,
        code: Optional[str] = None,
        file_path: Optional[str] = None,
        params: Optional[Dict[str, str]] = None,
        env_vars: Optional[Dict[str, str]] = None,
        timeout: int = 30,
        flask_mode: bool = False,
        django_mode: bool = False,
        **kwargs
    ) -> ToolResult:
        """execute Python test"""
        try:
            await self.sandbox_manager.initialize()
        except Exception as e:
            logger.warning(f"Sandbox init failed: {e}")

        if not self.sandbox_manager.is_available:
            return ToolResult(success=False, error="Sandbox environment is not available")

        if file_path:
            code = self._read_file(file_path)
            if code is None:
                return ToolResult(success=False, error=f"File does not exist: {file_path}")

        if not code:
            return ToolResult(success=False, error="required code or file_path")

        wrapped_code = self._build_wrapper_code(code, params, flask_mode, django_mode)
        command = self._build_command(wrapped_code)

        result = await self.sandbox_manager.execute_command(
            command=command,
            timeout=timeout,
            env=env_vars,
        )

        analysis = self._analyze_output(result, params)

        output_parts = [f" Python Test results\n"]
        if file_path:
            output_parts.append(f"File: {file_path}")
        if flask_mode:
            output_parts.append("mode: Flask")
        elif django_mode:
            output_parts.append("mode: Django")
        if params:
            output_parts.append(f"parameters: {json.dumps(params, ensure_ascii=False)}")

        output_parts.append(f"\nexit code: {result['exit_code']}")

        if result["stdout"]:
            output_parts.append(f"\noutput:\n```\n{result['stdout'][:3000]}\n```")
        if result["stderr"]:
            output_parts.append(f"\nError:\n```\n{result['stderr'][:1000]}\n```")

        if analysis["is_vulnerable"]:
            output_parts.append(f"\n **Vulnerability confirmation**: {analysis['evidence']}")
        else:
            output_parts.append(f"\n Unable to confirm vulnerability")

        return ToolResult(
            success=True,
            data="\n".join(output_parts),
            metadata={
                "exit_code": result["exit_code"],
                "is_vulnerable": analysis["is_vulnerable"],
                "evidence": analysis["evidence"],
                "language": "Python",
            }
        )


# ============ JavaScript/Node.js testing tools ============

class JavaScriptTestInput(LanguageTestInput):
    """JavaScript test input"""
    express_mode: bool = Field(default=False, description="Whether to simulate Express.js request environment")


class JavaScriptTestTool(BaseLanguageTestTool):
    """JavaScript/Node.js Code testing tools"""

    LANGUAGE_NAME = "JavaScript"
    LANGUAGE_CMD = "node"
    FILE_EXTENSION = ".js"

    @property
    def name(self) -> str:
        return "javascript_test"

    @property
    def description(self) -> str:
        return """Test in sandbox JavaScript/Node.js Code, supports simulation Express.js request.

input:
- code: JavaScript code (with file_path Choose one of the two)
- file_path: in the project JS file path
- params: Simulation parameters such as {"cmd": "whoami", "id": "1"}
- express_mode: Whether to simulate Express req object
- timeout: Timeout seconds

Example:
1. Express mode: {"file_path": "route.js", "params": {"cmd": "id"}, "express_mode": true}
2. Normal mode: {"code": "require('child_process').execSync(process.argv[2])", "params": {"arg": "whoami"}}"""

    @property
    def args_schema(self):
        return JavaScriptTestInput

    def _build_wrapper_code(self, code: str, params: Optional[Dict[str, str]],
                           express_mode: bool = False) -> str:
        """build JavaScript wrapper code"""
        wrapper_parts = []

        if params:
            if express_mode:
                # Simulation Express request object
                params_json = json.dumps(params)
                wrapper_parts.append(f"""
const req = {{
    query: {params_json},
    body: {params_json},
    params: {params_json},
    get: function(header) {{ return this.headers[header]; }},
    headers: {{}},
    method: 'GET',
    path: '/',
    url: '/',
}};
const res = {{
    send: function(data) {{ console.log(data); return this; }},
    json: function(data) {{ console.log(JSON.stringify(data)); return this; }},
    status: function(code) {{ return this; }},
    end: function() {{ return this; }},
}};
""")
            else:
                # Normal mode: Set process parameters
                wrapper_parts.append("const params = " + json.dumps(params) + ";")
                args = ["node", "script.js"] + list(params.values())
                wrapper_parts.append(f"process.argv = {json.dumps(args)};")

        wrapper_parts.append(code)
        return "\n".join(wrapper_parts)

    def _build_command(self, code: str) -> str:
        """build Node.js execute command"""
        escaped_code = code.replace("'", "'\"'\"'")
        return f"node -e '{escaped_code}'"

    async def _execute(
        self,
        code: Optional[str] = None,
        file_path: Optional[str] = None,
        params: Optional[Dict[str, str]] = None,
        env_vars: Optional[Dict[str, str]] = None,
        timeout: int = 30,
        express_mode: bool = False,
        **kwargs
    ) -> ToolResult:
        """execute JavaScript test"""
        try:
            await self.sandbox_manager.initialize()
        except Exception as e:
            logger.warning(f"Sandbox init failed: {e}")

        if not self.sandbox_manager.is_available:
            return ToolResult(success=False, error="Sandbox environment is not available")

        if file_path:
            code = self._read_file(file_path)
            if code is None:
                return ToolResult(success=False, error=f"File does not exist: {file_path}")

        if not code:
            return ToolResult(success=False, error="required code or file_path")

        wrapped_code = self._build_wrapper_code(code, params, express_mode)
        command = self._build_command(wrapped_code)

        result = await self.sandbox_manager.execute_command(
            command=command,
            timeout=timeout,
            env=env_vars,
        )

        analysis = self._analyze_output(result, params)

        output_parts = [f" JavaScript Test results\n"]
        if file_path:
            output_parts.append(f"File: {file_path}")
        if express_mode:
            output_parts.append("mode: Express.js")
        if params:
            output_parts.append(f"parameters: {json.dumps(params, ensure_ascii=False)}")

        output_parts.append(f"\nexit code: {result['exit_code']}")

        if result["stdout"]:
            output_parts.append(f"\noutput:\n```\n{result['stdout'][:3000]}\n```")
        if result["stderr"]:
            output_parts.append(f"\nError:\n```\n{result['stderr'][:1000]}\n```")

        if analysis["is_vulnerable"]:
            output_parts.append(f"\n **Vulnerability confirmation**: {analysis['evidence']}")
        else:
            output_parts.append(f"\n Unable to confirm vulnerability")

        return ToolResult(
            success=True,
            data="\n".join(output_parts),
            metadata={
                "exit_code": result["exit_code"],
                "is_vulnerable": analysis["is_vulnerable"],
                "evidence": analysis["evidence"],
                "language": "JavaScript",
            }
        )


# ============ Java testing tools ============

class JavaTestTool(BaseLanguageTestTool):
    """Java Code testing tools"""

    LANGUAGE_NAME = "Java"
    FILE_EXTENSION = ".java"

    @property
    def name(self) -> str:
        return "java_test"

    @property
    def description(self) -> str:
        return """Test in sandbox Java Code, supports simulation Servlet Request parameters.

input:
- code: Java code (with file_path Choose one of the two)
- file_path: in the project Java file path
- params: Simulation parameters such as {"cmd": "whoami"}
- timeout: Timeout seconds

Example:
{"code": "Runtime.getRuntime().exec(args[0])", "params": {"arg": "whoami"}}

Note: Java The code will be wrapped in main executed in the method."""

    def _build_wrapper_code(self, code: str, params: Optional[Dict[str, str]]) -> str:
        """build Java wrapper code"""
        # Check whether it is a complete class
        if "class " in code and "public static void main" in code:
            return code

        # Build mock request parameters
        param_init = ""
        if params:
            params_entries = ", ".join([f'"{k}", "{v}"' for k, v in params.items()])
            param_init = f"""
        java.util.Map<String, String> request = new java.util.HashMap<>();
        String[][] entries = {{{params_entries.replace(', ', '}, {')}}};
        for (String[] e : entries) {{ request.put(e[0], e[1]); }}
        String[] args = new String[]{{{', '.join([f'"{v}"' for v in params.values()])}}};
"""

        wrapper = f"""
import java.io.*;
import java.util.*;

public class Test {{
    public static void main(String[] argv) throws Exception {{
        {param_init}
        {code}
    }}
}}
"""
        return wrapper

    def _build_command(self, code: str) -> str:
        """build Java execute command"""
        # Java Need to compile first and then execute
        escaped_code = code.replace("'", "'\"'\"'").replace("\\", "\\\\")
        return f"echo '{escaped_code}' > /tmp/Test.java && javac /tmp/Test.java && java -cp /tmp Test"

    async def _execute(
        self,
        code: Optional[str] = None,
        file_path: Optional[str] = None,
        params: Optional[Dict[str, str]] = None,
        env_vars: Optional[Dict[str, str]] = None,
        timeout: int = 60,  # Java Compilation takes longer
        **kwargs
    ) -> ToolResult:
        """execute Java test"""
        try:
            await self.sandbox_manager.initialize()
        except Exception as e:
            logger.warning(f"Sandbox init failed: {e}")

        if not self.sandbox_manager.is_available:
            return ToolResult(success=False, error="Sandbox environment is not available")

        if file_path:
            code = self._read_file(file_path)
            if code is None:
                return ToolResult(success=False, error=f"File does not exist: {file_path}")

        if not code:
            return ToolResult(success=False, error="required code or file_path")

        wrapped_code = self._build_wrapper_code(code, params)
        command = self._build_command(wrapped_code)

        result = await self.sandbox_manager.execute_command(
            command=command,
            timeout=timeout,
            env=env_vars,
        )

        analysis = self._analyze_output(result, params)

        output_parts = [f" Java Test results\n"]
        if file_path:
            output_parts.append(f"File: {file_path}")
        if params:
            output_parts.append(f"parameters: {json.dumps(params, ensure_ascii=False)}")

        output_parts.append(f"\nexit code: {result['exit_code']}")

        if result["stdout"]:
            output_parts.append(f"\noutput:\n```\n{result['stdout'][:3000]}\n```")
        if result["stderr"]:
            output_parts.append(f"\nError:\n```\n{result['stderr'][:1000]}\n```")

        if analysis["is_vulnerable"]:
            output_parts.append(f"\n **Vulnerability confirmation**: {analysis['evidence']}")
        else:
            output_parts.append(f"\n Unable to confirm vulnerability")

        return ToolResult(
            success=True,
            data="\n".join(output_parts),
            metadata={
                "exit_code": result["exit_code"],
                "is_vulnerable": analysis["is_vulnerable"],
                "evidence": analysis["evidence"],
                "language": "Java",
            }
        )


# ============ Go testing tools ============

class GoTestTool(BaseLanguageTestTool):
    """Go Code testing tools"""

    LANGUAGE_NAME = "Go"
    FILE_EXTENSION = ".go"

    @property
    def name(self) -> str:
        return "go_test"

    @property
    def description(self) -> str:
        return """Test in sandbox Go code.

input:
- code: Go code (with file_path Choose one of the two)
- file_path: in the project Go file path
- params: Simulation parameters (as command line arguments or environment variables)
- timeout: Timeout seconds

Example:
{"code": "exec.Command(os.Args[1]).Output()", "params": {"cmd": "whoami"}}"""

    def _build_wrapper_code(self, code: str, params: Optional[Dict[str, str]]) -> str:
        """build Go wrapper code"""
        # Check if it is a complete package
        if "package main" in code and "func main()" in code:
            return code

        imports = ["fmt", "os"]
        if "exec." in code:
            imports.append("os/exec")
        if "http." in code:
            imports.append("net/http")
        if "io" in code:
            imports.append("io")

        imports_str = "\n".join([f'    "{imp}"' for imp in imports])

        # Simulation parameters
        param_code = ""
        if params:
            args = ["program"] + list(params.values())
            args_str = ', '.join([f'"{a}"' for a in args])
            param_code = "    os.Args = []string{{{}}}\n".format(args_str)
            # param_code = f"    os.Args = []string{{{', '.join([f'\"{a}\"' for a in args])}}}\n"
            for key, value in params.items():
                param_code += f'    os.Setenv("{key.upper()}", "{value}")\n'

        wrapper = f"""package main

import (
{imports_str}
)

func main() {{
{param_code}
    {code}
}}
"""
        return wrapper

    def _build_command(self, code: str) -> str:
        """build Go execute command"""
        escaped_code = code.replace("'", "'\"'\"'").replace("\\", "\\\\")
        return f"echo '{escaped_code}' > /tmp/main.go && go run /tmp/main.go"

    async def _execute(
        self,
        code: Optional[str] = None,
        file_path: Optional[str] = None,
        params: Optional[Dict[str, str]] = None,
        env_vars: Optional[Dict[str, str]] = None,
        timeout: int = 60,
        **kwargs
    ) -> ToolResult:
        """execute Go test"""
        try:
            await self.sandbox_manager.initialize()
        except Exception as e:
            logger.warning(f"Sandbox init failed: {e}")

        if not self.sandbox_manager.is_available:
            return ToolResult(success=False, error="Sandbox environment is not available")

        if file_path:
            code = self._read_file(file_path)
            if code is None:
                return ToolResult(success=False, error=f"File does not exist: {file_path}")

        if not code:
            return ToolResult(success=False, error="required code or file_path")

        wrapped_code = self._build_wrapper_code(code, params)
        command = self._build_command(wrapped_code)

        result = await self.sandbox_manager.execute_command(
            command=command,
            timeout=timeout,
            env=env_vars,
        )

        analysis = self._analyze_output(result, params)

        output_parts = [f" Go Test results\n"]
        if file_path:
            output_parts.append(f"File: {file_path}")
        if params:
            output_parts.append(f"parameters: {json.dumps(params, ensure_ascii=False)}")

        output_parts.append(f"\nexit code: {result['exit_code']}")

        if result["stdout"]:
            output_parts.append(f"\noutput:\n```\n{result['stdout'][:3000]}\n```")
        if result["stderr"]:
            output_parts.append(f"\nError:\n```\n{result['stderr'][:1000]}\n```")

        if analysis["is_vulnerable"]:
            output_parts.append(f"\n **Vulnerability confirmation**: {analysis['evidence']}")
        else:
            output_parts.append(f"\n Unable to confirm vulnerability")

        return ToolResult(
            success=True,
            data="\n".join(output_parts),
            metadata={
                "exit_code": result["exit_code"],
                "is_vulnerable": analysis["is_vulnerable"],
                "evidence": analysis["evidence"],
                "language": "Go",
            }
        )


# ============ Ruby testing tools ============

class RubyTestInput(LanguageTestInput):
    """Ruby test input"""
    rails_mode: bool = Field(default=False, description="Whether to simulate Rails request environment")


class RubyTestTool(BaseLanguageTestTool):
    """Ruby Code testing tools"""

    LANGUAGE_NAME = "Ruby"
    LANGUAGE_CMD = "ruby"
    FILE_EXTENSION = ".rb"

    @property
    def name(self) -> str:
        return "ruby_test"

    @property
    def description(self) -> str:
        return """Test in sandbox Ruby Code, supports simulation Rails Request parameters.

input:
- code: Ruby code (with file_path Choose one of the two)
- file_path: in the project Ruby file path
- params: Simulation parameters such as {"cmd": "whoami"}
- rails_mode: Whether to simulate Rails params
- timeout: Timeout seconds

Example:
1. Rails mode: {"file_path": "controller.rb", "params": {"cmd": "id"}, "rails_mode": true}
2. Normal mode: {"code": "system(ARGV[0])", "params": {"cmd": "whoami"}}"""

    @property
    def args_schema(self):
        return RubyTestInput

    def _build_wrapper_code(self, code: str, params: Optional[Dict[str, str]],
                           rails_mode: bool = False) -> str:
        """build Ruby wrapper code"""
        wrapper_parts = []

        if params:
            if rails_mode:
                # Simulation Rails params
                params_ruby = "{ " + ", ".join([f'"{k}" => "{v}"' for k, v in params.items()]) + " }"
                wrapper_parts.append(f"""
class HashWithIndifferentAccess < Hash
  def [](key)
    super(key.to_s) || super(key.to_sym)
  end
end

def params
  @params ||= HashWithIndifferentAccess.new.merge({params_ruby})
end

class Request
  attr_accessor :params, :method, :path
  def initialize(p)
    @params = p
    @method = 'GET'
    @path = '/'
  end
end

request = Request.new(params)
""")
            else:
                # Normal mode
                for i, (key, value) in enumerate(params.items()):
                    wrapper_parts.append(f'ARGV[{i}] = "{value}"')
                    wrapper_parts.append(f'ENV["{key.upper()}"] = "{value}"')

        wrapper_parts.append(code)
        return "\n".join(wrapper_parts)

    def _build_command(self, code: str) -> str:
        """build Ruby execute command"""
        escaped_code = code.replace("'", "'\"'\"'")
        return f"ruby -e '{escaped_code}'"

    async def _execute(
        self,
        code: Optional[str] = None,
        file_path: Optional[str] = None,
        params: Optional[Dict[str, str]] = None,
        env_vars: Optional[Dict[str, str]] = None,
        timeout: int = 30,
        rails_mode: bool = False,
        **kwargs
    ) -> ToolResult:
        """execute Ruby test"""
        try:
            await self.sandbox_manager.initialize()
        except Exception as e:
            logger.warning(f"Sandbox init failed: {e}")

        if not self.sandbox_manager.is_available:
            return ToolResult(success=False, error="Sandbox environment is not available")

        if file_path:
            code = self._read_file(file_path)
            if code is None:
                return ToolResult(success=False, error=f"File does not exist: {file_path}")

        if not code:
            return ToolResult(success=False, error="required code or file_path")

        wrapped_code = self._build_wrapper_code(code, params, rails_mode)
        command = self._build_command(wrapped_code)

        result = await self.sandbox_manager.execute_command(
            command=command,
            timeout=timeout,
            env=env_vars,
        )

        analysis = self._analyze_output(result, params)

        output_parts = [f" Ruby Test results\n"]
        if file_path:
            output_parts.append(f"File: {file_path}")
        if rails_mode:
            output_parts.append("mode: Rails")
        if params:
            output_parts.append(f"parameters: {json.dumps(params, ensure_ascii=False)}")

        output_parts.append(f"\nexit code: {result['exit_code']}")

        if result["stdout"]:
            output_parts.append(f"\noutput:\n```\n{result['stdout'][:3000]}\n```")
        if result["stderr"]:
            output_parts.append(f"\nError:\n```\n{result['stderr'][:1000]}\n```")

        if analysis["is_vulnerable"]:
            output_parts.append(f"\n **Vulnerability confirmation**: {analysis['evidence']}")
        else:
            output_parts.append(f"\n Unable to confirm vulnerability")

        return ToolResult(
            success=True,
            data="\n".join(output_parts),
            metadata={
                "exit_code": result["exit_code"],
                "is_vulnerable": analysis["is_vulnerable"],
                "evidence": analysis["evidence"],
                "language": "Ruby",
            }
        )


# ============ Bash/Shell testing tools ============

class ShellTestTool(BaseLanguageTestTool):
    """Shell/Bash Script testing tool"""

    LANGUAGE_NAME = "Shell"
    LANGUAGE_CMD = "bash"
    FILE_EXTENSION = ".sh"

    @property
    def name(self) -> str:
        return "shell_test"

    @property
    def description(self) -> str:
        return """Test in sandbox Shell/Bash script.

input:
- code: Shell code (with file_path Choose one of the two)
- file_path: in the project Shell script path
- params: simulation parameters (as positional parameters $1, $2... or environment variables)
- timeout: Timeout seconds

Example:
{"code": "eval $1", "params": {"1": "whoami"}}"""

    def _build_wrapper_code(self, code: str, params: Optional[Dict[str, str]]) -> str:
        """build Shell wrapper code"""
        wrapper_parts = ["#!/bin/bash"]

        if params:
            for key, value in params.items():
                # Set positional parameters and environment variables
                if key.isdigit():
                    # Positional parameters require special handling
                    pass
                else:
                    wrapper_parts.append(f'export {key.upper()}="{value}"')

        wrapper_parts.append(code)
        return "\n".join(wrapper_parts)

    def _build_command(self, code: str) -> str:
        """build Shell execute command"""
        escaped_code = code.replace("'", "'\"'\"'")
        return f"bash -c '{escaped_code}'"


# ============ Universal multilingual testing tool ============

class UniversalCodeTestInput(BaseModel):
    """Generic code test input"""
    language: str = Field(..., description="programming language: php, python, javascript, java, go, ruby, shell")
    code: Optional[str] = Field(default=None, description="code to execute")
    file_path: Optional[str] = Field(default=None, description="file path")
    params: Optional[Dict[str, str]] = Field(default=None, description="Simulation parameters")
    framework_mode: Optional[str] = Field(default=None, description="frame pattern: flask, django, express, rails")
    timeout: int = Field(default=30, description="Timeout seconds")


class UniversalCodeTestTool(AgentTool):
    """Universal multi-language code testing tool - Automatically select the appropriate language tester"""

    def __init__(self, sandbox_manager: Optional[SandboxManager] = None, project_root: str = "."):
        super().__init__()
        self.sandbox_manager = sandbox_manager or SandboxManager()
        self.project_root = project_root

        # Initialize all language testers
        self._testers = {
            "php": PhpTestTool(sandbox_manager, project_root),
            "python": PythonTestTool(sandbox_manager, project_root),
            "javascript": JavaScriptTestTool(sandbox_manager, project_root),
            "js": JavaScriptTestTool(sandbox_manager, project_root),
            "node": JavaScriptTestTool(sandbox_manager, project_root),
            "java": JavaTestTool(sandbox_manager, project_root),
            "go": GoTestTool(sandbox_manager, project_root),
            "golang": GoTestTool(sandbox_manager, project_root),
            "ruby": RubyTestTool(sandbox_manager, project_root),
            "rb": RubyTestTool(sandbox_manager, project_root),
            "shell": ShellTestTool(sandbox_manager, project_root),
            "bash": ShellTestTool(sandbox_manager, project_root),
        }

    @property
    def name(self) -> str:
        return "code_test"

    @property
    def description(self) -> str:
        return """Universal multi-language code testing tool, supporting PHP, Python, JavaScript, Java, Go, Ruby, Shell.

Automatically select an appropriate test environment based on the language and support request simulation of various frameworks.

input:
- language: programming language (php, python, javascript, java, go, ruby, shell)
- code: code content (with file_path Choose one of the two)
- file_path: file path
- params: Simulation parameters
- framework_mode: frame pattern (flask, django, express, rails)
- timeout: Timeout seconds

Example:
1. PHP: {"language": "php", "file_path": "vuln.php", "params": {"cmd": "id"}}
2. Python Flask: {"language": "python", "code": "os.system(request.args.get('cmd'))", "params": {"cmd": "whoami"}, "framework_mode": "flask"}
3. Node.js: {"language": "javascript", "code": "require('child_process').execSync(req.query.cmd)", "params": {"cmd": "id"}, "framework_mode": "express"}"""

    @property
    def args_schema(self):
        return UniversalCodeTestInput

    async def _execute(
        self,
        language: str,
        code: Optional[str] = None,
        file_path: Optional[str] = None,
        params: Optional[Dict[str, str]] = None,
        framework_mode: Optional[str] = None,
        timeout: int = 30,
        **kwargs
    ) -> ToolResult:
        """Perform common code testing"""
        language = language.lower().strip()

        tester = self._testers.get(language)
        if not tester:
            return ToolResult(
                success=False,
                error=f"Unsupported language: {language}. support: {list(self._testers.keys())}",
            )

        # Build test parameters
        test_kwargs = {
            "code": code,
            "file_path": file_path,
            "params": params,
            "timeout": timeout,
        }

        # Handle frame pattern
        if framework_mode:
            fm = framework_mode.lower()
            if fm == "flask":
                test_kwargs["flask_mode"] = True
            elif fm == "django":
                test_kwargs["django_mode"] = True
            elif fm == "express":
                test_kwargs["express_mode"] = True
            elif fm == "rails":
                test_kwargs["rails_mode"] = True

        return await tester._execute(**test_kwargs)
