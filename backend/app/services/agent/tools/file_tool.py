"""
File manipulation tools
Read and search code files
"""

import os
import re
import fnmatch
import asyncio
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field

from .base import AgentTool, ToolResult


class FileReadInput(BaseModel):
    """file reading input"""
    file_path: str = Field(description="File path (relative to project root)")
    start_line: Optional[int] = Field(default=None, description="Starting line number (from1start)")
    end_line: Optional[int] = Field(default=None, description="end line number")
    max_lines: int = Field(default=500, description="Maximum number of rows returned")


class FileReadTool(AgentTool):
    """
    file reading tool
    Read file contents in project
    """
    
    def __init__(
        self, 
        project_root: str,
        exclude_patterns: Optional[List[str]] = None,
        target_files: Optional[List[str]] = None,
    ):
        """
        Initialization file reading tool
        
        Args:
            project_root: Project root directory
            exclude_patterns: exclude pattern list
            target_files: List of target files (if specified, only these files are allowed to be read)
        """
        super().__init__()
        self.project_root = project_root
        self.exclude_patterns = exclude_patterns or []
        self.target_files = set(target_files) if target_files else None

    @staticmethod
    def _read_file_lines_sync(file_path: str, start_idx: int, end_idx: int) -> tuple:
        """Synchronously read the specified line range of the file (used for asyncio.to_thread)"""
        selected_lines = []
        total_lines = 0
        file_size = os.path.getsize(file_path)

        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            for i, line in enumerate(f):
                total_lines = i + 1
                if i >= start_idx and i < end_idx:
                    selected_lines.append(line)
                elif i >= end_idx:
                    if i < end_idx + 1000:
                        continue
                    else:
                        remaining_bytes = file_size - f.tell()
                        avg_line_size = f.tell() / (i + 1)
                        estimated_remaining_lines = int(remaining_bytes / avg_line_size) if avg_line_size > 0 else 0
                        total_lines = i + 1 + estimated_remaining_lines
                        break

        return selected_lines, total_lines

    @staticmethod
    def _read_all_lines_sync(file_path: str) -> List[str]:
        """Read all lines of a file synchronously (used for asyncio.to_thread)"""
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            return f.readlines()

    @property
    def name(self) -> str:
        return "read_file"
    
    @property
    def description(self) -> str:
        return """Read the contents of files in the project.

Usage scenarios:
- View full source code file
- View code for a specific range of lines
- Get configuration file content

input:
- file_path: File path (relative to project root)
- start_line: Optional, starting line number
- end_line: Optional, end line number
- max_lines: Maximum number of rows returned (default500)

Note: To avoid long output, it is recommended to specify a line range or use RAG Search targeting code."""
    
    @property
    def args_schema(self):
        return FileReadInput
    
    def _should_exclude(self, file_path: str) -> bool:
        """Check if the file should be excluded"""
        # If target files are specified, only these files are allowed to be read
        if self.target_files and file_path not in self.target_files:
            return True
        
        # Check exclusion patterns
        for pattern in self.exclude_patterns:
            if fnmatch.fnmatch(file_path, pattern):
                return True
            # Also check the file name
            if fnmatch.fnmatch(os.path.basename(file_path), pattern):
                return True
        
        return False
    
    async def _execute(
        self,
        file_path: str,
        start_line: Optional[int] = None,
        end_line: Optional[int] = None,
        max_lines: int = 500,
        **kwargs
    ) -> ToolResult:
        """Execute file reading"""
        try:
            # Check if excluded
            if self._should_exclude(file_path):
                return ToolResult(
                    success=False,
                    error=f"File is excluded or not in target file list: {file_path}",
                )
            
            # Security check: prevent path traversal
            # Security Fix: Use realpath Resolve soft links to prevent bypassing project root directory checks
            full_path = os.path.realpath(os.path.join(self.project_root, file_path))
            if not full_path.startswith(os.path.realpath(self.project_root)):
                return ToolResult(
                    success=False,
                    error="Security error: Access to files outside the project directory is not allowed",
                )
            
            if not os.path.exists(full_path):
                return ToolResult(
                    success=False,
                    error=f"File does not exist: {file_path}",
                )
            
            if not os.path.isfile(full_path):
                return ToolResult(
                    success=False,
                    error=f"not a file: {file_path}",
                )
            
            # Check file size
            file_size = os.path.getsize(full_path)
            is_large_file = file_size > 1024 * 1024  # 1MB
            
            #  Fix: Allow reading part of large files if line range is specified
            if is_large_file and start_line is None and end_line is None:
                return ToolResult(
                    success=False,
                    error=f"File too large ({file_size / 1024:.1f}KB), please specify start_line and end_line Read part of the content",
                )
            
            #  For large files, use streaming to read a specified line range
            if is_large_file and (start_line is not None or end_line is not None):
                # Calculate actual starting and ending lines
                start_idx = max(0, (start_line or 1) - 1)
                end_idx = end_line if end_line else start_idx + max_lines

                # Read files asynchronously to avoid blocking the event loop
                selected_lines, total_lines = await asyncio.to_thread(
                    self._read_file_lines_sync, full_path, start_idx, end_idx
                )

                # Update the actual ending index
                end_idx = min(end_idx, start_idx + len(selected_lines))
            else:
                # Read small files asynchronously to avoid blocking the event loop
                lines = await asyncio.to_thread(self._read_all_lines_sync, full_path)

                total_lines = len(lines)

                # Process row ranges
                if start_line is not None:
                    start_idx = max(0, start_line - 1)
                else:
                    start_idx = 0

                if end_line is not None:
                    end_idx = min(total_lines, end_line)
                else:
                    end_idx = min(total_lines, start_idx + max_lines)

                # Extract specified line
                selected_lines = lines[start_idx:end_idx]
            
            # Add line number
            numbered_lines = []
            for i, line in enumerate(selected_lines, start=start_idx + 1):
                numbered_lines.append(f"{i:4d}| {line.rstrip()}")
            
            content = '\n'.join(numbered_lines)
            
            # Detect language
            ext = os.path.splitext(file_path)[1].lower()
            language = {
                ".py": "python", ".js": "javascript", ".ts": "typescript",
                ".java": "java", ".go": "go", ".rs": "rust",
                ".cpp": "cpp", ".c": "c", ".cs": "csharp",
                ".php": "php", ".rb": "ruby", ".swift": "swift",
            }.get(ext, "text")
            
            output = f" File: {file_path}\n"
            output += f"Number of lines: {start_idx + 1}-{end_idx} / {total_lines}\n\n"
            output += f"```{language}\n{content}\n```"
            
            if end_idx < total_lines:
                output += f"\n\n... Also {total_lines - end_idx} row not shown"
            
            return ToolResult(
                success=True,
                data=output,
                metadata={
                    "file_path": file_path,
                    "total_lines": total_lines,
                    "start_line": start_idx + 1,
                    "end_line": end_idx,
                    "language": language,
                }
            )
            
        except Exception as e:
            return ToolResult(
                success=False,
                error=f"Failed to read file: {str(e)}",
            )


class FileSearchInput(BaseModel):
    """File search input"""
    keyword: str = Field(description="Search for keywords or regular expressions")
    file_pattern: Optional[str] = Field(default=None, description="File name pattern, such as *.py, *.js")
    directory: Optional[str] = Field(default=None, description="Search directory (relative path)")
    case_sensitive: bool = Field(default=False, description="Is it case sensitive?")
    max_results: int = Field(default=50, description="Maximum number of results")
    is_regex: bool = Field(default=False, description="Whether to use regular expressions")


class FileSearchTool(AgentTool):
    """
    File search tool
    Search your project for code containing specific content
    """
    
    # Excluded directories
    DEFAULT_EXCLUDE_DIRS = {
        "node_modules", "vendor", "dist", "build", ".git",
        "__pycache__", ".pytest_cache", "coverage", ".nyc_output",
        ".vscode", ".idea", ".vs", "target", "venv", "env",
    }
    
    def __init__(
        self, 
        project_root: str,
        exclude_patterns: Optional[List[str]] = None,
        target_files: Optional[List[str]] = None,
    ):
        super().__init__()
        self.project_root = project_root
        self.exclude_patterns = exclude_patterns or []
        self.target_files = set(target_files) if target_files else None

        # from exclude_patterns Extract directory exclusions from
        self.exclude_dirs = set(self.DEFAULT_EXCLUDE_DIRS)
        for pattern in self.exclude_patterns:
            if pattern.endswith("/**"):
                self.exclude_dirs.add(pattern[:-3])
            elif "/" not in pattern and "*" not in pattern:
                self.exclude_dirs.add(pattern)

    @staticmethod
    def _read_file_lines_sync(file_path: str) -> List[str]:
        """Read all lines of a file synchronously (used for asyncio.to_thread)"""
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            return f.readlines()

    @property
    def name(self) -> str:
        return "search_code"
    
    @property
    def description(self) -> str:
        return """Search your project code for keywords or patterns.

Usage scenarios:
- Find all call locations of a specific function
- Search for specific API Use
- Find code containing a specific pattern

input:
- keyword: Search for keywords or regular expressions
- file_pattern: Optional, filename pattern (e.g. *.py)
- directory: Optional, search directory
- case_sensitive: Is it case sensitive?
- is_regex: Whether to use regular expressions

This is a quick search tool with results containing matching lines and context."""
    
    @property
    def args_schema(self):
        return FileSearchInput
    
    async def _execute(
        self,
        keyword: str,
        file_pattern: Optional[str] = None,
        directory: Optional[str] = None,
        case_sensitive: bool = False,
        max_results: int = 50,
        is_regex: bool = False,
        **kwargs
    ) -> ToolResult:
        """Perform a file search"""
        try:
            # Determine search directory
            if directory:
                # Security Fix: Use realpath Resolve soft links to prevent bypassing project root directory checks
                search_dir = os.path.realpath(os.path.join(self.project_root, directory))
                if not search_dir.startswith(os.path.realpath(self.project_root)):
                    return ToolResult(
                        success=False,
                        error="Security error: Searching outside the project directory is not allowed",
                    )
            else:
                search_dir = self.project_root
            
            # Compile search pattern
            flags = 0 if case_sensitive else re.IGNORECASE
            try:
                if is_regex:
                    pattern = re.compile(keyword, flags)
                else:
                    pattern = re.compile(re.escape(keyword), flags)
            except re.error as e:
                return ToolResult(
                    success=False,
                    error=f"Invalid search pattern: {e}",
                )
            
            results = []
            files_searched = 0
            
            # Traverse files
            for root, dirs, files in os.walk(search_dir):
                # exclude directory
                dirs[:] = [d for d in dirs if d not in self.exclude_dirs]
                
                for filename in files:
                    # Check file mode
                    if file_pattern and not fnmatch.fnmatch(filename, file_pattern):
                        continue
                    
                    file_path = os.path.join(root, filename)
                    relative_path = os.path.relpath(file_path, self.project_root)
                    
                    # Check if it is in the target file list
                    if self.target_files and relative_path not in self.target_files:
                        continue
                    
                    # Check exclusion patterns
                    should_skip = False
                    for excl_pattern in self.exclude_patterns:
                        if fnmatch.fnmatch(relative_path, excl_pattern) or fnmatch.fnmatch(filename, excl_pattern):
                            should_skip = True
                            break
                    if should_skip:
                        continue
                    
                    try:
                        # Read files asynchronously to avoid blocking the event loop
                        lines = await asyncio.to_thread(
                            self._read_file_lines_sync, file_path
                        )

                        files_searched += 1

                        for i, line in enumerate(lines):
                            if pattern.search(line):
                                # Get context
                                start = max(0, i - 1)
                                end = min(len(lines), i + 2)
                                context_lines = []
                                for j in range(start, end):
                                    prefix = ">" if j == i else " "
                                    context_lines.append(f"{prefix} {j+1:4d}| {lines[j].rstrip()}")
                                
                                results.append({
                                    "file": relative_path,
                                    "line": i + 1,
                                    "match": line.strip()[:200],
                                    "context": '\n'.join(context_lines),
                                })
                                
                                if len(results) >= max_results:
                                    break
                        
                        if len(results) >= max_results:
                            break
                            
                    except Exception:
                        continue
                
                if len(results) >= max_results:
                    break
            
            if not results:
                return ToolResult(
                    success=True,
                    data=f"No match found '{keyword}' content\nSearched {files_searched} files",
                    metadata={"files_searched": files_searched, "matches": 0}
                )
            
            # Formatted output
            output_parts = [f" Search results: '{keyword}'\n"]
            output_parts.append(f"found {len(results)} matches (searched {files_searched} files)\n")
            
            for result in results:
                output_parts.append(f"\n {result['file']}:{result['line']}")
                output_parts.append(f"```\n{result['context']}\n```")
            
            if len(results) >= max_results:
                output_parts.append(f"\n... Results are truncated (maximum {max_results} Article)")
            
            return ToolResult(
                success=True,
                data="\n".join(output_parts),
                metadata={
                    "keyword": keyword,
                    "files_searched": files_searched,
                    "matches": len(results),
                    "results": results[:10],  # Only keep the former in metadata10a
                }
            )
            
        except Exception as e:
            return ToolResult(
                success=False,
                error=f"Search failed: {str(e)}",
            )


class ListFilesInput(BaseModel):
    """List file input"""
    directory: str = Field(default=".", description="Directory path (relative to project root)")
    pattern: Optional[str] = Field(default=None, description="File name pattern, such as *.py")
    recursive: bool = Field(default=False, description="Whether to list subdirectories recursively")
    max_files: int = Field(default=100, description="Maximum number of files")


class ListFilesTool(AgentTool):
    """
    list files tool
    List files in a directory
    """
    
    DEFAULT_EXCLUDE_DIRS = {
        "node_modules", "vendor", "dist", "build", ".git",
        "__pycache__", ".pytest_cache", "coverage",
    }
    
    def __init__(
        self, 
        project_root: str,
        exclude_patterns: Optional[List[str]] = None,
        target_files: Optional[List[str]] = None,
    ):
        super().__init__()
        self.project_root = project_root
        self.exclude_patterns = exclude_patterns or []
        self.target_files = set(target_files) if target_files else None
        
        # from exclude_patterns Extract directory exclusions from
        self.exclude_dirs = set(self.DEFAULT_EXCLUDE_DIRS)
        for pattern in self.exclude_patterns:
            # If it is directory mode (such as node_modules/**), extract the directory name
            if pattern.endswith("/**"):
                self.exclude_dirs.add(pattern[:-3])
            elif "/" not in pattern and "*" not in pattern:
                self.exclude_dirs.add(pattern)
    
    @property
    def name(self) -> str:
        return "list_files"
    
    @property
    def description(self) -> str:
        return """List files in a directory.

Usage scenarios:
- Understand the project structure
- Find specific types of files
- Browse directory contents

input:
- directory: directory path
- pattern: Optional, filename pattern
- recursive: Is it recursive?
- max_files: Maximum number of files"""
    
    @property
    def args_schema(self):
        return ListFilesInput
    
    async def _execute(
        self,
        directory: str = ".",
        pattern: Optional[str] = None,
        recursive: bool = False,
        max_files: int = 100,
        **kwargs
    ) -> ToolResult:
        """Execution file list"""
        try:
            #  Compatibility processing: support path parameters as directory alias
            if "path" in kwargs and kwargs["path"]:
                directory = kwargs["path"]

            target_dir = os.path.normpath(os.path.join(self.project_root, directory))
            if not target_dir.startswith(os.path.normpath(self.project_root)):
                return ToolResult(
                    success=False,
                    error="Security error: Access to directories outside the project directory is not allowed",
                )
            
            if not os.path.exists(target_dir):
                return ToolResult(
                    success=False,
                    error=f"Directory does not exist: {directory}",
                )
            
            files = []
            dirs = []
            
            if recursive:
                for root, dirnames, filenames in os.walk(target_dir):
                    # exclude directory
                    dirnames[:] = [d for d in dirnames if d not in self.exclude_dirs]
                    
                    for filename in filenames:
                        if pattern and not fnmatch.fnmatch(filename, pattern):
                            continue
                        
                        full_path = os.path.join(root, filename)
                        relative_path = os.path.relpath(full_path, self.project_root)
                        
                        # Check if it is in the target file list
                        if self.target_files and relative_path not in self.target_files:
                            continue
                        
                        # Check exclusion patterns
                        should_skip = False
                        for excl_pattern in self.exclude_patterns:
                            if fnmatch.fnmatch(relative_path, excl_pattern) or fnmatch.fnmatch(filename, excl_pattern):
                                should_skip = True
                                break
                        if should_skip:
                            continue
                        
                        files.append(relative_path)
                        
                        if len(files) >= max_files:
                            break
                    
                    if len(files) >= max_files:
                        break
            else:
                #  If set target_files, only display the target file and the directory containing the target file
                if self.target_files:
                    # Calculate which directories contain target files
                    dirs_with_targets = set()
                    for tf in self.target_files:
                        # Get the directory part of the target file
                        tf_dir = os.path.dirname(tf)
                        while tf_dir:
                            dirs_with_targets.add(tf_dir)
                            tf_dir = os.path.dirname(tf_dir)
                    
                    for item in os.listdir(target_dir):
                        if item in self.exclude_dirs:
                            continue
                        
                        full_path = os.path.join(target_dir, item)
                        relative_path = os.path.relpath(full_path, self.project_root)
                        
                        if os.path.isdir(full_path):
                            # Show only directories containing target files
                            if relative_path in dirs_with_targets or any(
                                tf.startswith(relative_path + "/") for tf in self.target_files
                            ):
                                dirs.append(relative_path + "/")
                        else:
                            if pattern and not fnmatch.fnmatch(item, pattern):
                                continue
                            
                            # Check if it is in the target file list
                            if relative_path not in self.target_files:
                                continue
                            
                            files.append(relative_path)
                            
                            if len(files) >= max_files:
                                break
                else:
                    # no settings target_files, listed normally
                    for item in os.listdir(target_dir):
                        if item in self.exclude_dirs:
                            continue
                        
                        full_path = os.path.join(target_dir, item)
                        relative_path = os.path.relpath(full_path, self.project_root)
                        
                        if os.path.isdir(full_path):
                            dirs.append(relative_path + "/")
                        else:
                            if pattern and not fnmatch.fnmatch(item, pattern):
                                continue
                            
                            # Check exclusion patterns
                            should_skip = False
                            for excl_pattern in self.exclude_patterns:
                                if fnmatch.fnmatch(relative_path, excl_pattern) or fnmatch.fnmatch(item, excl_pattern):
                                    should_skip = True
                                    break
                            if should_skip:
                                continue
                            
                            files.append(relative_path)
                            
                            if len(files) >= max_files:
                                break
            
            # Formatted output
            output_parts = [f" Directory: {directory}\n"]
            
            #  If set target_files, display prompt information
            if self.target_files:
                output_parts.append(f" Note: The audit scope is limited to {len(self.target_files)} specified files\n")
            
            if dirs:
                output_parts.append("Directory:")
                for d in sorted(dirs)[:20]:
                    output_parts.append(f"   {d}")
                if len(dirs) > 20:
                    output_parts.append(f"  ... Also {len(dirs) - 20} directories")
            
            if files:
                output_parts.append(f"\nFile ({len(files)}):")
                for f in sorted(files):
                    output_parts.append(f"   {f}")
            elif self.target_files:
                # If there is no file but it is set target_files, display the target file list
                output_parts.append(f"\nspecified target file ({len(self.target_files)}):")
                for f in sorted(self.target_files)[:20]:
                    output_parts.append(f"   {f}")
                if len(self.target_files) > 20:
                    output_parts.append(f"  ... Also {len(self.target_files) - 20} files")
            
            if len(files) >= max_files:
                output_parts.append(f"\n... Results are truncated (maximum {max_files} files)")
            
            return ToolResult(
                success=True,
                data="\n".join(output_parts),
                metadata={
                    "directory": directory,
                    "file_count": len(files),
                    "dir_count": len(dirs),
                }
            )
            
        except Exception as e:
            return ToolResult(
                success=False,
                error=f"Failed to list files: {str(e)}",
            )

