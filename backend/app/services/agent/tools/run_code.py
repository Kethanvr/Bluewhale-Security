"""
Universal code execution tool - LLM Driver vulnerability verification

Core philosophy:
- LLM It is the brain of verification, and the tool only provides execution capabilities
- Not hardcoded payload, detection rules
- LLM Decide on your own testing strategy, write test code, and analyze results

Usage scenarios:
- LLM write Fuzzing Harness Perform local testing
- LLM structure PoC Authentication vulnerability
- LLM write mock Code isolation test function
"""

import asyncio
import logging
import os
import tempfile
from typing import Optional, Dict, Any
from pydantic import BaseModel, Field

from .base import AgentTool, ToolResult
from .sandbox_tool import SandboxManager, SandboxConfig

logger = logging.getLogger(__name__)


class RunCodeInput(BaseModel):
    """code execution input"""
    code: str = Field(..., description="code to execute")
    language: str = Field(default="python", description="programming language: python, php, javascript, ruby, go, java, bash")
    timeout: int = Field(default=60, description="Timeout (seconds), longer can be set for complex tests")
    description: str = Field(default="", description="Briefly describe the purpose of this code (for logging purposes)")


class RunCodeTool(AgentTool):
    """
    Universal code execution tool

    let LLM Feel free to write test code and execute it in the sandbox.

    LLM Can:
    - write Fuzzing Harness Test a single function in isolation
    - structure mock Object mock dependency
    - Various designs payload test
    - Analyze execution results to determine vulnerabilities

    The tool makes no assumptions and is completely determined by LLM Control test logic.
    """

    def __init__(self, sandbox_manager: Optional[SandboxManager] = None, project_root: str = "."):
        super().__init__()
        # Use a looser sandbox configuration
        config = SandboxConfig(
            timeout=120,
            memory_limit="1g",  # More memory
        )
        self.sandbox_manager = sandbox_manager or SandboxManager(config)
        self.project_root = project_root

    @property
    def name(self) -> str:
        return "run_code"

    @property
    def description(self) -> str:
        return """ Universal code execution tool - Run your test code in a sandbox

This is your core tool for vulnerability verification. You can:
1. write Fuzzing Harness Test a single function in isolation
2. structure mock Object simulation database,HTTP Optional, additional context code
3. Various designs payload Conduct vulnerability testing
4. write a complete PoC Validation script

Input:
- code: Test code you wrote (complete and executable)
- language: python, php, javascript, ruby, go, java, bash
- timeout: Timeout seconds (default60, complex tests can be set longer)
- description: Briefly describe the purpose of the code

Supported languages and execution:
- python: python3 -c 'code'
- php: php -r 'code'  (Note: Not required <?php label)
- javascript: node -e 'code'
- ruby: ruby -e 'code'
- go: go run (Need to be written completely package main)
- java: javac + java (Need to be written completely class)
- bash: bash -c 'code'

Example - command injection Fuzzing Harness:
```python
# Extract the target function and construct the test
import os

# Mock os.system to detect whether it is called
executed_commands = []
original_system = os.system
def mock_system(cmd):
    print(f"[DETECTED] os.system called: {cmd}")
    executed_commands.append(cmd)
    return 0
os.system = mock_system

# Objective function (copied from project code)
def vulnerable_function(user_input):
    os.system(f"echo {user_input}")

# Fuzzing test
payloads = ["; id", "| whoami", "$(cat /etc/passwd)", "`id`"]
for payload in payloads:
    print(f"\\nTesting payload: {payload}")
    executed_commands.clear()
    try:
        vulnerable_function(payload)
        if executed_commands:
            print(f"[VULN] Command injection detected!")
    except Exception as e:
        print(f"Error: {e}")
```

 IMPORTANT NOTE:
- The code is in Docker Executed in a sandbox, isolated from the real environment
- you need yourself mock dependency(database,HTTP, file system, etc.)
- you need to design it yourself payload and detection logic
- You need to analyze the output yourself to determine whether the vulnerability exists"""

    @property
    def args_schema(self):
        return RunCodeInput

    async def _execute(
        self,
        code: str,
        language: str = "python",
        timeout: int = 60,
        description: str = "",
        **kwargs
    ) -> ToolResult:
        """Execute user-written code"""

        # Initialize sandbox
        try:
            await self.sandbox_manager.initialize()
        except Exception as e:
            logger.warning(f"Sandbox init failed: {e}")

        if not self.sandbox_manager.is_available:
            return ToolResult(
                success=False,
                error="Sandbox environment is not available (Docker Not running)",
                data="please make sure Docker Started. If sandboxing is not possible, you can verify the vulnerability by statically analyzing the code."
            )

        # Build execution command
        language = language.lower().strip()
        command = self._build_command(code, language)

        if command is None:
            return ToolResult(
                success=False,
                error=f"Unsupported language: {language}",
                data=f"Supported languages: python, php, javascript, ruby, go, java, bash"
            )

        # Execute in sandbox
        result = await self.sandbox_manager.execute_command(
            command=command,
            timeout=timeout,
        )

        # Formatted output
        output_parts = [f" Code execution results"]
        if description:
            output_parts.append(f"purpose: {description}")
        output_parts.append(f"language: {language}")
        output_parts.append(f"exit code: {result['exit_code']}")

        if result.get("stdout"):
            stdout = result["stdout"]
            if len(stdout) > 5000:
                stdout = stdout[:5000] + f"\n... (Truncated, total {len(result['stdout'])} character)"
            output_parts.append(f"\noutput:\n```\n{stdout}\n```")

        if result.get("stderr"):
            stderr = result["stderr"]
            if len(stderr) > 2000:
                stderr = stderr[:2000] + "\n... (Truncate)"
            output_parts.append(f"\nerror output:\n```\n{stderr}\n```")

        if result.get("error"):
            output_parts.append(f"\nexecution error: {result['error']}")

        # Tips LLM Analyze results
        output_parts.append("\n---")
        output_parts.append("Please analyze whether the vulnerability exists based on the above output.")

        return ToolResult(
            success=result.get("success", False),
            data="\n".join(output_parts),
            error=result.get("error"),
            metadata={
                "language": language,
                "exit_code": result.get("exit_code", -1),
                "stdout_length": len(result.get("stdout", "")),
                "stderr_length": len(result.get("stderr", "")),
            }
        )

    def _build_command(self, code: str, language: str) -> Optional[str]:
        """Build execution commands based on language"""

        # Generic way to escape single quotes
        def escape_for_shell(s: str) -> str:
            return s.replace("'", "'\"'\"'")

        if language == "python":
            escaped = escape_for_shell(code)
            return f"python3 -c '{escaped}'"

        elif language == "php":
            # PHP: php -r No need <?php label
            clean_code = code.strip()
            if clean_code.startswith("<?php"):
                clean_code = clean_code[5:].strip()
            if clean_code.startswith("<?"):
                clean_code = clean_code[2:].strip()
            if clean_code.endswith("?>"):
                clean_code = clean_code[:-2].strip()
            escaped = escape_for_shell(clean_code)
            return f"php -r '{escaped}'"

        elif language in ["javascript", "js", "node"]:
            escaped = escape_for_shell(code)
            return f"node -e '{escaped}'"

        elif language == "ruby":
            escaped = escape_for_shell(code)
            return f"ruby -e '{escaped}'"

        elif language == "bash":
            escaped = escape_for_shell(code)
            return f"bash -c '{escaped}'"

        elif language == "go":
            # Go need complete package main
            escaped = escape_for_shell(code).replace("\\", "\\\\")
            return f"echo '{escaped}' > /tmp/main.go && go run /tmp/main.go"

        elif language == "java":
            # Java need complete class
            escaped = escape_for_shell(code).replace("\\", "\\\\")
            # Extract class name
            import re
            class_match = re.search(r'public\s+class\s+(\w+)', code)
            class_name = class_match.group(1) if class_match else "Test"
            return f"echo '{escaped}' > /tmp/{class_name}.java && javac /tmp/{class_name}.java && java -cp /tmp {class_name}"

        return None


class ExtractFunctionInput(BaseModel):
    """function extract input"""
    file_path: str = Field(..., description="Source file path")
    function_name: str = Field(..., description="function name to extract")
    include_imports: bool = Field(default=True, description="Does it contain import statement")


class ExtractFunctionTool(AgentTool):
    """
    function extraction tool

    Extract the specified function and its dependencies from the source file for building Fuzzing Harness
    """

    def __init__(self, project_root: str = "."):
        super().__init__()
        self.project_root = project_root

    @property
    def name(self) -> str:
        return "extract_function"

    @property
    def description(self) -> str:
        return """Extract the code of the specified function from the source file

used to build Fuzzing Harness Get the target function code.

Input:
- file_path: Source file path
- function_name: function name to extract
- include_imports: Whether to include the beginning of the file import statement (default true)

Return:
- function code
- relevant import statement
- Function parameter list

Example:
{"file_path": "app/api.py", "function_name": "process_command"}"""

    @property
    def args_schema(self):
        return ExtractFunctionInput

    async def _execute(
        self,
        file_path: str,
        function_name: str,
        include_imports: bool = True,
        **kwargs
    ) -> ToolResult:
        """Extract function code"""
        import ast
        import re

        full_path = os.path.join(self.project_root, file_path)
        if not os.path.exists(full_path):
            return ToolResult(success=False, error=f"File does not exist: {file_path}")

        with open(full_path, 'r', encoding='utf-8', errors='ignore') as f:
            code = f.read()

        # Detect language
        ext = os.path.splitext(file_path)[1].lower()

        if ext == ".py":
            result = self._extract_python(code, function_name, include_imports)
        elif ext == ".php":
            result = self._extract_php(code, function_name)
        elif ext in [".js", ".ts"]:
            result = self._extract_javascript(code, function_name)
        else:
            result = self._extract_generic(code, function_name)

        if result["success"]:
            output_parts = [f" Function extraction results\n"]
            output_parts.append(f"File: {file_path}")
            output_parts.append(f"function: {function_name}")

            if result.get("imports"):
                output_parts.append(f"\nRelated imports:\n```\n{result['imports']}\n```")

            if result.get("parameters"):
                output_parts.append(f"\nparameters: {', '.join(result['parameters'])}")

            output_parts.append(f"\nfunction code:\n```\n{result['code']}\n```")

            output_parts.append("\n---")
            output_parts.append("You can now use this code to build Fuzzing Harness")

            return ToolResult(
                success=True,
                data="\n".join(output_parts),
                metadata=result
            )
        else:
            return ToolResult(
                success=False,
                error=result.get("error", "Failed to extract"),
                data=f"Unable to extract function '{function_name}'. you can use read_file The tool reads the file directly and manually locates the function code."
            )

    def _extract_python(self, code: str, function_name: str, include_imports: bool) -> Dict:
        """Extract Python function"""
        import ast

        try:
            tree = ast.parse(code)
        except SyntaxError:
            # Downgrade to regular extraction
            return self._extract_generic(code, function_name)

        # collect imports
        imports = []
        if include_imports:
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    imports.append(ast.unparse(node))
                elif isinstance(node, ast.ImportFrom):
                    imports.append(ast.unparse(node))

        # Find function
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if node.name == function_name:
                    lines = code.split('\n')
                    func_code = '\n'.join(lines[node.lineno - 1:node.end_lineno])
                    params = [arg.arg for arg in node.args.args]

                    return {
                        "success": True,
                        "code": func_code,
                        "imports": '\n'.join(imports) if imports else None,
                        "parameters": params,
                        "line_start": node.lineno,
                        "line_end": node.end_lineno,
                    }

        return {"success": False, "error": f"function not found '{function_name}'"}

    def _extract_php(self, code: str, function_name: str) -> Dict:
        """Extract PHP function"""
        import re

        pattern = rf'function\s+{re.escape(function_name)}\s*\([^)]*\)\s*\{{'
        match = re.search(pattern, code)

        if not match:
            return {"success": False, "error": f"function not found '{function_name}'"}

        start_pos = match.start()
        brace_count = 0
        end_pos = match.end() - 1

        for i, char in enumerate(code[match.end() - 1:], start=match.end() - 1):
            if char == '{':
                brace_count += 1
            elif char == '}':
                brace_count -= 1
                if brace_count == 0:
                    end_pos = i + 1
                    break

        func_code = code[start_pos:end_pos]

        # Extract parameters
        param_match = re.search(r'function\s+\w+\s*\(([^)]*)\)', func_code)
        params = []
        if param_match:
            params_str = param_match.group(1)
            params = [p.strip().split('=')[0].strip().replace('$', '')
                     for p in params_str.split(',') if p.strip()]

        return {
            "success": True,
            "code": func_code,
            "parameters": params,
        }

    def _extract_javascript(self, code: str, function_name: str) -> Dict:
        """Extract JavaScript function"""
        import re

        patterns = [
            rf'function\s+{re.escape(function_name)}\s*\([^)]*\)\s*\{{',
            rf'(?:const|let|var)\s+{re.escape(function_name)}\s*=\s*function\s*\([^)]*\)\s*\{{',
            rf'(?:const|let|var)\s+{re.escape(function_name)}\s*=\s*\([^)]*\)\s*=>\s*\{{',
            rf'async\s+function\s+{re.escape(function_name)}\s*\([^)]*\)\s*\{{',
        ]

        for pattern in patterns:
            match = re.search(pattern, code)
            if match:
                start_pos = match.start()
                brace_count = 0
                end_pos = match.end() - 1

                for i, char in enumerate(code[match.end() - 1:], start=match.end() - 1):
                    if char == '{':
                        brace_count += 1
                    elif char == '}':
                        brace_count -= 1
                        if brace_count == 0:
                            end_pos = i + 1
                            break

                func_code = code[start_pos:end_pos]

                return {
                    "success": True,
                    "code": func_code,
                }

        return {"success": False, "error": f"function not found '{function_name}'"}

    def _extract_generic(self, code: str, function_name: str) -> Dict:
        """Universal function extraction (regular)"""
        import re

        # Try multiple modes
        patterns = [
            rf'def\s+{re.escape(function_name)}\s*\([^)]*\)\s*:',  # Python
            rf'function\s+{re.escape(function_name)}\s*\([^)]*\)',  # PHP/JS
            rf'func\s+{re.escape(function_name)}\s*\([^)]*\)',  # Go
        ]

        for pattern in patterns:
            match = re.search(pattern, code, re.MULTILINE)
            if match:
                start_line = code[:match.start()].count('\n')
                lines = code.split('\n')

                # Try to find function end
                end_line = start_line + 1
                indent = len(lines[start_line]) - len(lines[start_line].lstrip())

                for i in range(start_line + 1, min(start_line + 100, len(lines))):
                    line = lines[i]
                    if line.strip() and not line.startswith(' ' * (indent + 1)):
                        if not line.strip().startswith('#'):
                            end_line = i
                            break
                    end_line = i + 1

                func_code = '\n'.join(lines[start_line:end_line])

                return {
                    "success": True,
                    "code": func_code,
                }

        return {"success": False, "error": f"function not found '{function_name}'"}
