"""
RAG Search tool
Support semantic retrieval code
"""

from typing import Optional, List
from pydantic import BaseModel, Field

from .base import AgentTool, ToolResult
from app.services.rag import CodeRetriever


class RAGQueryInput(BaseModel):
    """RAG Query input parameters"""
    query: str = Field(description="Search query that describes the code function or feature you are looking for")
    top_k: int = Field(default=10, description="Number of results returned")
    file_path: Optional[str] = Field(default=None, description="Limit the search file path")
    language: Optional[str] = Field(default=None, description="limited programming language")
    

class RAGQueryTool(AgentTool):
    """
    RAG Code retrieval tool
    Use semantic search to find related code in your code base
    """
    
    def __init__(self, retriever: CodeRetriever):
        super().__init__()
        self.retriever = retriever
    
    @property
    def name(self) -> str:
        return "rag_query"
    
    @property
    def description(self) -> str:
        return """Semantic search in the code base.
Usage scenarios:
- Find implementation code for a specific function
- Find code that calls a function
- Find code that handles user input
- Find code related to database operations
- Find Certifications/Authorization related codes

input: 
- query: Describe the code you are looking for, e.g. "Function to handle user login","SQLQuery execution","File upload processing"
- top_k: Number of results returned (default10)
- file_path: Optional, limit the search to a certain file
- language: Optional, limited programming language

output: List of related code snippets, including file path, line number, code content and similarity score"""
    
    @property
    def args_schema(self):
        return RAGQueryInput
    
    async def _execute(
        self,
        query: str,
        top_k: int = 10,
        file_path: Optional[str] = None,
        language: Optional[str] = None,
        **kwargs
    ) -> ToolResult:
        """execute RAG Search"""
        try:
            results = await self.retriever.retrieve(
                query=query,
                top_k=top_k,
                filter_file_path=file_path,
                filter_language=language,
            )
            
            if not results:
                return ToolResult(
                    success=True,
                    data="No relevant code found",
                    metadata={"query": query, "results_count": 0}
                )
            
            # Formatted output
            output_parts = [f"found {len(results)} related code snippets:\n"]
            
            for i, result in enumerate(results):
                output_parts.append(f"\n--- result {i+1} (Similarity: {result.score:.2f}) ---")
                output_parts.append(f"File: {result.file_path}")
                output_parts.append(f"Line number: {result.line_start}-{result.line_end}")
                if result.name:
                    output_parts.append(f"Name: {result.name}")
                if result.security_indicators:
                    output_parts.append(f"Security indicators: {', '.join(result.security_indicators)}")
                output_parts.append(f"code:\n```{result.language}\n{result.content}\n```")
            
            return ToolResult(
                success=True,
                data="\n".join(output_parts),
                metadata={
                    "query": query,
                    "results_count": len(results),
                    "results": [r.to_dict() for r in results],
                }
            )
            
        except Exception as e:
            return ToolResult(
                success=False,
                error=f"RAG Retrieval failed: {str(e)}",
            )


class SecurityCodeSearchInput(BaseModel):
    """Security code search input"""
    vulnerability_type: str = Field(
        description="Vulnerability type: sql_injection, xss, command_injection, path_traversal, ssrf, deserialization, auth_bypass, hardcoded_secret"
    )
    top_k: int = Field(default=20, description="Number of results returned")


class SecurityCodeSearchTool(AgentTool):
    """
    Security related code search tool
    Designed specifically to find code that may have security vulnerabilities
    """
    
    def __init__(self, retriever: CodeRetriever):
        super().__init__()
        self.retriever = retriever
    
    @property
    def name(self) -> str:
        return "security_code_search"
    
    @property
    def description(self) -> str:
        return """Search code for possible security vulnerabilities.
Search specifically for specific vulnerability types.

Supported vulnerability types:
- sql_injection: SQL Inject
- xss: cross-site scripting
- command_injection: command injection
- path_traversal: path traversal
- ssrf: Server request forgery
- deserialization: Unsafe deserialization
- auth_bypass: Authentication bypass
- hardcoded_secret: hardcoded key"""
    
    @property
    def args_schema(self):
        return SecurityCodeSearchInput
    
    async def _execute(
        self,
        vulnerability_type: str,
        top_k: int = 20,
        **kwargs
    ) -> ToolResult:
        """Perform a secure code search"""
        try:
            results = await self.retriever.retrieve_security_related(
                vulnerability_type=vulnerability_type,
                top_k=top_k,
            )
            
            if not results:
                return ToolResult(
                    success=True,
                    data=f"Not found with {vulnerability_type} Related code",
                    metadata={"vulnerability_type": vulnerability_type, "results_count": 0}
                )
            
            # Formatted output
            output_parts = [f"found {len(results)} possible with {vulnerability_type} Related code:\n"]
            
            for i, result in enumerate(results):
                output_parts.append(f"\n--- suspicious code {i+1} ---")
                output_parts.append(f"File: {result.file_path}:{result.line_start}")
                if result.security_indicators:
                    output_parts.append(f" Security indicators: {', '.join(result.security_indicators)}")
                output_parts.append(f"code:\n```{result.language}\n{result.content}\n```")
            
            return ToolResult(
                success=True,
                data="\n".join(output_parts),
                metadata={
                    "vulnerability_type": vulnerability_type,
                    "results_count": len(results),
                }
            )
            
        except Exception as e:
            error_msg = str(e)
            # Provide friendlier error messages
            if "401" in error_msg or "Unauthorized" in error_msg:
                return ToolResult(
                    success=False,
                    error=f"Security code search failed: API Authentication failed (401 Unauthorized).\n"
                          f"Please check the system configuration LLM API Key Is it set correctly?\n"
                          f"Error details: {error_msg[:200]}",
                )
            elif "403" in error_msg or "Forbidden" in error_msg:
                return ToolResult(
                    success=False,
                    error=f"Security code search failed: API Access Denied (403 Forbidden).\n"
                          f"please check API Key Do you have sufficient permissions?\n"
                          f"Error details: {error_msg[:200]}",
                )
            else:
                return ToolResult(
                    success=False,
                    error=f"Security code search failed: {error_msg[:500]}",
                )


class FunctionContextInput(BaseModel):
    """Function context search input"""
    function_name: str = Field(description="function name")
    file_path: Optional[str] = Field(default=None, description="file path")
    include_callers: bool = Field(default=True, description="Whether to include the caller")
    include_callees: bool = Field(default=True, description="Whether to include the called function")


class FunctionContextTool(AgentTool):
    """
    Function context search tool
    Find function definition, caller and callee
    """
    
    def __init__(self, retriever: CodeRetriever):
        super().__init__()
        self.retriever = retriever
    
    @property
    def name(self) -> str:
        return "function_context"
    
    @property
    def description(self) -> str:
        return """Find contextual information about a function, including its definition, caller, and called functions.
Used to trace data flow and understand how functions are used.

input:
- function_name: function name to look for
- file_path: Optional, qualified file path
- include_callers: Whether to find the code that calls this function
- include_callees: Whether to find other functions called by this function"""
    
    @property
    def args_schema(self):
        return FunctionContextInput
    
    async def _execute(
        self,
        function_name: str,
        file_path: Optional[str] = None,
        include_callers: bool = True,
        include_callees: bool = True,
        **kwargs
    ) -> ToolResult:
        """Perform function context search"""
        try:
            context = await self.retriever.retrieve_function_context(
                function_name=function_name,
                file_path=file_path,
                include_callers=include_callers,
                include_callees=include_callees,
            )
            
            output_parts = [f"function '{function_name}' contextual analysis:\n"]
            
            # function definition
            if context["definition"]:
                output_parts.append("### function definition:")
                for result in context["definition"]:
                    output_parts.append(f"File: {result.file_path}:{result.line_start}")
                    output_parts.append(f"```{result.language}\n{result.content}\n```")
            else:
                output_parts.append("Function definition not found")
            
            # caller
            if context["callers"]:
                output_parts.append(f"\n### The code that calls this function ({len(context['callers'])} at):")
                for result in context["callers"][:5]:
                    output_parts.append(f"- {result.file_path}:{result.line_start}")
                    output_parts.append(f"```{result.language}\n{result.content[:500]}\n```")
            
            # callee
            if context["callees"]:
                output_parts.append(f"\n### Other functions called by this function:")
                for result in context["callees"][:5]:
                    if result.name:
                        output_parts.append(f"- {result.name} ({result.file_path})")
            
            return ToolResult(
                success=True,
                data="\n".join(output_parts),
                metadata={
                    "function_name": function_name,
                    "definition_count": len(context["definition"]),
                    "callers_count": len(context["callers"]),
                    "callees_count": len(context["callees"]),
                }
            )
            
        except Exception as e:
            return ToolResult(
                success=False,
                error=f"Function context search failed: {str(e)}",
            )

