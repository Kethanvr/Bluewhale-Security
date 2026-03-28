"""
pattern matching tools
Quickly scan your code for dangerous patterns

Optimized version:
- Supports scanning files directly (without reading them first)
- Supports incoming code content scanning
- Enhanced vulnerability pattern library (OWASP Top 10 2025)
- Better output formatting
"""

import os
import re
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field
from dataclasses import dataclass

from .base import AgentTool, ToolResult


@dataclass
class PatternMatch:
    """Pattern matching results"""
    pattern_name: str
    pattern_type: str
    file_path: str
    line_number: int
    matched_text: str
    context: str
    severity: str
    description: str
    cwe_id: str = ""  #  add CWE ID Quote


class PatternMatchInput(BaseModel):
    """Pattern matching input - Support two modes"""
    #  mode1: Pass in code content
    code: Optional[str] = Field(
        default=None, 
        description="The content of the code to scan (with scan_file Choose one of the two)"
    )
    #  mode2: Scan files directly
    scan_file: Optional[str] = Field(
        default=None,
        description="The file path to scan (relative to the project root, with code Choose one of the two)"
    )
    file_path: str = Field(default="unknown", description="File path (for context)")
    pattern_types: Optional[List[str]] = Field(
        default=None,
        description="A list of vulnerability types to detect, such as ['sql_injection', 'xss']. If empty, all types are detected"
    )
    language: Optional[str] = Field(default=None, description="Programming language for selecting specific modes")


class PatternMatchTool(AgentTool):
    """
    pattern matching tools
    Use regular expressions to quickly scan your code for dangerous patterns
    """
    
    def __init__(self, project_root: str = None):
        """
        Initialize the pattern matching tool
        
        Args:
            project_root: Project root (optional, for context)
        """
        super().__init__()
        self.project_root = project_root
    
    # Danger mode definition
    PATTERNS: Dict[str, Dict[str, Any]] = {
        # SQL injection mode
        "sql_injection": {
            "patterns": {
                "python": [
                    (r'cursor\.execute\s*\(\s*["\'].*%[sd].*["\'].*%', "Format string constructionSQL"),
                    (r'cursor\.execute\s*\(\s*f["\']', "f-stringstructureSQL"),
                    (r'cursor\.execute\s*\([^,)]+\+', "String concatenation constructionSQL"),
                    (r'\.execute\s*\(\s*["\'][^"\']*\{', "format()structureSQL"),
                    (r'text\s*\(\s*["\'].*\+.*["\']', "SQLAlchemy text()Splicing"),
                ],
                "javascript": [
                    (r'\.query\s*\(\s*[`"\'].*\$\{', "Template string constructionSQL"),
                    (r'\.query\s*\(\s*["\'].*\+', "String concatenation constructionSQL"),
                    (r'mysql\.query\s*\([^,)]+\+', "MySQLQuery splicing"),
                ],
                "java": [
                    (r'Statement.*execute.*\+', "StatementString concatenation"),
                    (r'createQuery\s*\([^,)]+\+', "JPAQuery splicing"),
                    (r'\.executeQuery\s*\([^,)]+\+', "executeQuerySplicing"),
                ],
                "php": [
                    (r'mysql_query\s*\(\s*["\'].*\.\s*\$', "mysql_querySplicing"),
                    (r'mysqli_query\s*\([^,]+,\s*["\'].*\.\s*\$', "mysqli_querySplicing"),
                    (r'\$pdo->query\s*\(\s*["\'].*\.\s*\$', "PDO querySplicing"),
                ],
                "go": [
                    (r'\.Query\s*\([^,)]+\+', "QueryString concatenation"),
                    (r'\.Exec\s*\([^,)]+\+', "ExecString concatenation"),
                    (r'fmt\.Sprintf\s*\([^)]+\)\s*\)', "SprintfstructureSQL"),
                ],
            },
            "severity": "high",
            "description": "SQLInjection vulnerability: user input is spliced directly intoSQLin the sentence",
        },
        
        # XSS mode
        "xss": {
            "patterns": {
                "javascript": [
                    (r'innerHTML\s*=\s*[^;]+', "innerHTMLAssignment"),
                    (r'outerHTML\s*=\s*[^;]+', "outerHTMLAssignment"),
                    (r'document\.write\s*\(', "document.write"),
                    (r'\.html\s*\([^)]+\)', "jQuery html()"),
                    (r'dangerouslySetInnerHTML', "React dangerouslySetInnerHTML"),
                ],
                "python": [
                    (r'\|\s*safe\b', "Django safefilter"),
                    (r'Markup\s*\(', "Flask Markup"),
                    (r'mark_safe\s*\(', "Django mark_safe"),
                ],
                "php": [
                    (r'echo\s+\$_(?:GET|POST|REQUEST)', "Directly output user input"),
                    (r'print\s+\$_(?:GET|POST|REQUEST)', "Print user input"),
                ],
                "java": [
                    (r'out\.print(?:ln)?\s*\([^)]*request\.getParameter', "Directly output request parameters"),
                ],
            },
            "severity": "high",
            "description": "XSSCross-site scripting vulnerability: Unescaped user input is rendered into the page",
        },
        
        # Command injection mode
        "command_injection": {
            "patterns": {
                "python": [
                    (r'os\.system\s*\([^)]*\+', "os.systemSplicing"),
                    (r'os\.system\s*\([^)]*%', "os.systemFormat"),
                    (r'os\.system\s*\(\s*f["\']', "os.system f-string"),
                    (r'subprocess\.(?:call|run|Popen)\s*\([^)]*shell\s*=\s*True', "shell=True"),
                    (r'subprocess\.(?:call|run|Popen)\s*\(\s*["\'][^"\']+%', "subprocessFormat"),
                    (r'eval\s*\(', "eval()"),
                    (r'exec\s*\(', "exec()"),
                ],
                "javascript": [
                    (r'exec\s*\([^)]+\+', "execSplicing"),
                    (r'spawn\s*\([^)]+,\s*\{[^}]*shell:\s*true', "spawn shell"),
                    (r'eval\s*\(', "eval()"),
                    (r'Function\s*\(', "FunctionConstructor"),
                ],
                "php": [
                    (r'exec\s*\(\s*\$', "execvariable"),
                    (r'system\s*\(\s*\$', "systemvariable"),
                    (r'passthru\s*\(\s*\$', "passthruvariable"),
                    (r'shell_exec\s*\(\s*\$', "shell_execvariable"),
                    (r'`[^`]*\$[^`]*`', "Backtick command execution"),
                ],
                "java": [
                    (r'Runtime\.getRuntime\(\)\.exec\s*\([^)]+\+', "Runtime.execSplicing"),
                    (r'ProcessBuilder[^;]+\+', "ProcessBuilderSplicing"),
                ],
                "go": [
                    (r'exec\.Command\s*\([^)]+\+', "exec.CommandSplicing"),
                ],
            },
            "severity": "critical",
            "description": "Command injection vulnerability: user input is used to execute system commands",
        },
        
        # path traversal mode
        "path_traversal": {
            "patterns": {
                "python": [
                    (r'open\s*\([^)]*\+', "open()Splicing"),
                    (r'open\s*\([^)]*%', "open()Format"),
                    (r'os\.path\.join\s*\([^)]*request', "joinuser input"),
                    (r'send_file\s*\([^)]*request', "send_fileuser input"),
                ],
                "javascript": [
                    (r'fs\.read(?:File|FileSync)\s*\([^)]+\+', "readFileSplicing"),
                    (r'path\.join\s*\([^)]*req\.', "path.joinuser input"),
                    (r'res\.sendFile\s*\([^)]+\+', "sendFileSplicing"),
                ],
                "php": [
                    (r'include\s*\(\s*\$', "includevariable"),
                    (r'require\s*\(\s*\$', "requirevariable"),
                    (r'file_get_contents\s*\(\s*\$', "file_get_contentsvariable"),
                    (r'fopen\s*\(\s*\$', "fopenvariable"),
                ],
                "java": [
                    (r'new\s+File\s*\([^)]+request\.getParameter', "FileConstruct user input"),
                    (r'new\s+FileInputStream\s*\([^)]+\+', "FileInputStreamSplicing"),
                ],
            },
            "severity": "high",
            "description": "Path traversal vulnerability: user can access arbitrary files",
        },
        
        # SSRF mode
        "ssrf": {
            "patterns": {
                "python": [
                    (r'requests\.(?:get|post|put|delete)\s*\([^)]*request\.', "requestsUserURL"),
                    (r'urllib\.request\.urlopen\s*\([^)]*request\.', "urlopenUserURL"),
                    (r'httpx\.(?:get|post)\s*\([^)]*request\.', "httpxUserURL"),
                ],
                "javascript": [
                    (r'fetch\s*\([^)]*req\.', "fetchUserURL"),
                    (r'axios\.(?:get|post)\s*\([^)]*req\.', "axiosUserURL"),
                    (r'http\.request\s*\([^)]*req\.', "http.requestUserURL"),
                ],
                "java": [
                    (r'new\s+URL\s*\([^)]*request\.getParameter', "URLConstruct user input"),
                    (r'HttpClient[^;]+request\.getParameter', "HttpClientUserURL"),
                ],
                "php": [
                    (r'curl_setopt[^;]+CURLOPT_URL[^;]+\$', "curlUserURL"),
                    (r'file_get_contents\s*\(\s*\$_', "file_get_contentsUserURL"),
                ],
            },
            "severity": "high",
            "description": "SSRFVulnerability: The server requests user controlURL",
        },
        
        # Unsafe deserialization
        "deserialization": {
            "patterns": {
                "python": [
                    (r'pickle\.loads?\s*\(', "pickleDeserialization"),
                    (r'yaml\.load\s*\([^)]*(?!Loader)', "yaml.loadNo securityLoader"),
                    (r'yaml\.unsafe_load\s*\(', "yaml.unsafe_load"),
                    (r'marshal\.loads?\s*\(', "marshalDeserialization"),
                ],
                "javascript": [
                    (r'serialize\s*\(', "serialize"),
                    (r'unserialize\s*\(', "unserialize"),
                ],
                "java": [
                    (r'ObjectInputStream\s*\(', "ObjectInputStream"),
                    (r'XMLDecoder\s*\(', "XMLDecoder"),
                    (r'readObject\s*\(', "readObject"),
                ],
                "php": [
                    (r'unserialize\s*\(\s*\$', "unserializeuser input"),
                ],
            },
            "severity": "critical",
            "description": "Unsafe deserialization: could lead to remote code execution",
        },
        
        # hardcoded key
        "hardcoded_secret": {
            "patterns": {
                "_common": [
                    (r'(?:password|passwd|pwd)\s*=\s*["\'][^"\']{4,}["\']', "hardcoded password"),
                    (r'(?:secret|api_?key|apikey|token|auth)\s*=\s*["\'][^"\']{8,}["\']', "hardcoded key"),
                    (r'(?:private_?key|priv_?key)\s*=\s*["\'][^"\']+["\']', "Hardcoded private key"),
                    (r'-----BEGIN\s+(?:RSA\s+)?PRIVATE\s+KEY-----', "private key"),
                    (r'(?:aws_?access_?key|aws_?secret)\s*=\s*["\'][^"\']+["\']', "AWSkey"),
                    (r'(?:ghp_|gho_|github_pat_)[a-zA-Z0-9]{36,}', "GitHub Token"),
                    (r'sk-[a-zA-Z0-9]{48}', "OpenAI API Key"),
                    (r'(?:bearer|authorization)\s*[=:]\s*["\'][^"\']{20,}["\']', "Bearer Token"),
                ],
            },
            "severity": "medium",
            "description": "Hardcoded keys: Sensitive information should not be hardcoded in the code",
        },
        
        # weak encryption
        "weak_crypto": {
            "patterns": {
                "python": [
                    (r'hashlib\.md5\s*\(', "MD5Hash"),
                    (r'hashlib\.sha1\s*\(', "SHA1Hash"),
                    (r'DES\s*\(', "DESEncryption"),
                    (r'random\.random\s*\(', "Unsafe random number"),
                ],
                "javascript": [
                    (r'crypto\.createHash\s*\(\s*["\']md5["\']', "MD5Hash"),
                    (r'crypto\.createHash\s*\(\s*["\']sha1["\']', "SHA1Hash"),
                    (r'Math\.random\s*\(', "Math.random"),
                ],
                "java": [
                    (r'MessageDigest\.getInstance\s*\(\s*["\']MD5["\']', "MD5Hash"),
                    (r'MessageDigest\.getInstance\s*\(\s*["\']SHA-?1["\']', "SHA1Hash"),
                    (r'DESKeySpec', "DESkey"),
                ],
                "php": [
                    (r'md5\s*\(', "MD5Hash"),
                    (r'sha1\s*\(', "SHA1Hash"),
                    (r'mcrypt_', "mcryptDeprecated"),
                ],
            },
            "severity": "low",
            "description": "Weak encryption algorithm: An insecure encryption or hashing algorithm is used",
            "cwe_id": "CWE-327",
        },
    }
    
    @property
    def name(self) -> str:
        return "pattern_match"
    
    @property
    def description(self) -> str:
        vuln_types = ", ".join(self.PATTERNS.keys())
        return f""" Quickly scan your code for dangerous patterns and common vulnerabilities.

Supports two usage methods:
1.  Recommendation: Scan the file directly - Use scan_file Parameter specifies file path
2. Pass in code content - Use code The parameters are passed into the code that has been read

Supported vulnerability types: {vuln_types}

Usage example:
- way1(recommended): {{"scan_file": "app/views.py", "pattern_types": ["sql_injection", "xss"]}}
- way2: {{"code": "...", "file_path": "app/views.py"}}

input parameters:
- scan_file (Recommended): File path to scan (relative to project root)
- code: The content of the code to scan (with scan_file Choose one of the two)
- file_path: File path (for context if using code mode)
- pattern_types: List of vulnerability types to detect
- language: Specify the programming language (usually automatically detected)

This is a quick scan tool, and the problems found require further analysis and confirmation."""
    
    @property
    def args_schema(self):
        return PatternMatchInput
    
    async def _execute(
        self,
        code: Optional[str] = None,
        scan_file: Optional[str] = None,
        file_path: str = "unknown",
        pattern_types: Optional[List[str]] = None,
        language: Optional[str] = None,
        **kwargs
    ) -> ToolResult:
        """Perform pattern matching - Supports direct file scanning or code content scanning"""
        
        #  mode1: Scan files directly
        if scan_file:
            if not self.project_root:
                return ToolResult(
                    success=False,
                    error="Unable to scan file: Project root is not configured"
                )
            
            full_path = os.path.normpath(os.path.join(self.project_root, scan_file))
            
            # Security check: prevent path traversal
            if not full_path.startswith(os.path.normpath(self.project_root)):
                return ToolResult(
                    success=False,
                    error="Security error: Access to files outside the project directory is not allowed"
                )
            
            if not os.path.exists(full_path):
                return ToolResult(
                    success=False,
                    error=f"File does not exist: {scan_file}"
                )
            
            try:
                with open(full_path, 'r', encoding='utf-8', errors='ignore') as f:
                    code = f.read()
                file_path = scan_file
            except Exception as e:
                return ToolResult(
                    success=False,
                    error=f"Failed to read file: {str(e)}"
                )
        
        #  Check if there is a code to scan
        if not code:
            return ToolResult(
                success=False,
                error="required scan_file(file path) or code(code content) one of"
            )
        
        matches: List[PatternMatch] = []
        lines = code.split('\n')
        
        # Determine the type of vulnerability to check for
        types_to_check = pattern_types or list(self.PATTERNS.keys())
        
        # Automatically detect language
        if not language:
            language = self._detect_language(file_path)
        
        for vuln_type in types_to_check:
            if vuln_type not in self.PATTERNS:
                continue
            
            pattern_config = self.PATTERNS[vuln_type]
            patterns_dict = pattern_config["patterns"]
            
            # Get language-specific and generic patterns
            patterns_to_use = []
            if language and language in patterns_dict:
                patterns_to_use.extend(patterns_dict[language])
            if "_common" in patterns_dict:
                patterns_to_use.extend(patterns_dict["_common"])
            
            # If there is no language-specific mode, try using all modes
            if not patterns_to_use:
                for lang, pats in patterns_dict.items():
                    if lang != "_common":
                        patterns_to_use.extend(pats)
            
            # perform matching
            for pattern, pattern_name in patterns_to_use:
                try:
                    for i, line in enumerate(lines):
                        if re.search(pattern, line, re.IGNORECASE):
                            # Get context
                            start = max(0, i - 2)
                            end = min(len(lines), i + 3)
                            context = '\n'.join(f"{j+1}: {lines[j]}" for j in range(start, end))
                            
                            matches.append(PatternMatch(
                                pattern_name=pattern_name,
                                pattern_type=vuln_type,
                                file_path=file_path,
                                line_number=i + 1,
                                matched_text=line.strip()[:200],
                                context=context,
                                severity=pattern_config["severity"],
                                description=pattern_config["description"],
                            ))
                except re.error:
                    continue
        
        if not matches:
            return ToolResult(
                success=True,
                data="No known dangerous patterns detected",
                metadata={"patterns_checked": len(types_to_check), "matches": 0}
            )
        
        # Formatted output
        output_parts = [f" detected {len(matches)} potential problem:\n"]
        
        # Sort by severity
        severity_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
        matches.sort(key=lambda x: severity_order.get(x.severity, 4))
        
        for match in matches:
            severity_icon = {"critical": "", "high": "", "medium": "", "low": ""}.get(match.severity, "")
            output_parts.append(f"\n{severity_icon} [{match.severity.upper()}] {match.pattern_type}")
            output_parts.append(f"   location: {match.file_path}:{match.line_number}")
            output_parts.append(f"   mode: {match.pattern_name}")
            output_parts.append(f"   Description: {match.description}")
            output_parts.append(f"   match: {match.matched_text}")
            output_parts.append(f"   context:\n{match.context}")
        
        return ToolResult(
            success=True,
            data="\n".join(output_parts),
            metadata={
                "matches": len(matches),
                "by_severity": {
                    s: len([m for m in matches if m.severity == s])
                    for s in ["critical", "high", "medium", "low"]
                },
                "details": [
                    {
                        "type": m.pattern_type,
                        "severity": m.severity,
                        "line": m.line_number,
                        "pattern": m.pattern_name,
                    }
                    for m in matches
                ]
            }
        )
    
    def _detect_language(self, file_path: str) -> Optional[str]:
        """Detect language based on file extension"""
        ext_map = {
            ".py": "python",
            ".js": "javascript",
            ".jsx": "javascript",
            ".ts": "javascript",
            ".tsx": "javascript",
            ".java": "java",
            ".php": "php",
            ".go": "go",
            ".rb": "ruby",
        }
        
        for ext, lang in ext_map.items():
            if file_path.lower().endswith(ext):
                return lang
        
        return None

