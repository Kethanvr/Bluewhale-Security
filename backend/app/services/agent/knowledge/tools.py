"""
Knowledge query tool - letAgentSecurity knowledge can be queried at runtime

Based onRAGknowledge retrieval tools
"""

import logging
from typing import Dict, Any, Optional, List, Type
from pydantic import BaseModel, Field

from ..tools.base import AgentTool, ToolResult
from .rag_knowledge import security_knowledge_rag, KnowledgeCategory

logger = logging.getLogger(__name__)


class SecurityKnowledgeQueryInput(BaseModel):
    """Security knowledge query input"""
    query: str = Field(..., description="Search queries such as vulnerability types, technical names, security concepts, etc.")
    category: Optional[str] = Field(
        None,
        description="Knowledge category filtering: vulnerability, best_practice, remediation, code_pattern, compliance"
    )
    top_k: int = Field(3, description="Number of results returned", ge=1, le=10)


class SecurityKnowledgeQueryTool(AgentTool):
    """
    Security knowledge query tool
    
    Used to query security vulnerability knowledge, best practices, repair suggestions, etc.
    """
    
    @property
    def name(self) -> str:
        return "query_security_knowledge"
    
    @property
    def description(self) -> str:
        return """Query the security knowledge base to obtain professional knowledge such as vulnerability types, detection methods, and repair suggestions.

Usage scenarios:
- Need to know more about a vulnerability type
- Find security best practices
- Get fix suggestions
- Understand the security considerations of specific technologies

Example query:
- "SQL injection detection methods"
- "XSS prevention best practices"
- "SSRF vulnerability patterns"
- "hardcoded credentials"
"""
    
    @property
    def args_schema(self) -> Type[BaseModel]:
        return SecurityKnowledgeQueryInput
    
    async def _execute(
        self,
        query: str,
        category: Optional[str] = None,
        top_k: int = 3,
    ) -> ToolResult:
        """Perform knowledge queries"""
        try:
            # Conversion category
            knowledge_category = None
            if category:
                try:
                    knowledge_category = KnowledgeCategory(category.lower())
                except ValueError:
                    pass
            
            # Perform a search
            results = await security_knowledge_rag.search(
                query=query,
                category=knowledge_category,
                top_k=top_k,
            )
            
            if not results:
                return ToolResult(
                    success=True,
                    data="No relevant security knowledge was found. Please try using different keywords.",
                    metadata={"query": query, "results_count": 0},
                )
            
            # Format results
            formatted_results = []
            for i, result in enumerate(results, 1):
                formatted = f"### result {i}"
                if result.get("title"):
                    formatted += f": {result['title']}"
                formatted += f"\nRelevance: {result.get('score', 0):.2f}\n"
                if result.get("tags"):
                    formatted += f"label: {', '.join(result['tags'])}\n"
                if result.get("cwe_ids"):
                    formatted += f"CWE: {', '.join(result['cwe_ids'])}\n"
                formatted += f"\n{result.get('content', '')}"
                formatted_results.append(formatted)
            
            output = f"found {len(results)} pieces of relevant knowledge:\n\n" + "\n\n---\n\n".join(formatted_results)
            
            return ToolResult(
                success=True,
                data=output,
                metadata={
                    "query": query,
                    "results_count": len(results),
                    "results": results,
                },
            )
            
        except Exception as e:
            logger.error(f"Knowledge query failed: {e}")
            return ToolResult(
                success=False,
                error=f"Knowledge query failed: {str(e)}",
            )


class VulnerabilityKnowledgeInput(BaseModel):
    """Vulnerability knowledge query input"""
    vulnerability_type: str = Field(
        ...,
        description="Vulnerability type, such as: sql_injection, xss, command_injection, path_traversal, ssrf, deserialization, hardcoded_secrets, auth_bypass"
    )
    project_language: Optional[str] = Field(
        None,
        description="The primary programming language of the target project (e.g. python, php, javascript, rust, go), used to filter related examples"
    )


class GetVulnerabilityKnowledgeTool(AgentTool):
    """
    Gain complete knowledge of specific vulnerability types
    
    Returns complete information such as detection methods, dangerous modes, and repair suggestions for this vulnerability type.
    """
    
    @property
    def name(self) -> str:
        return "get_vulnerability_knowledge"
    
    @property
    def description(self) -> str:
        return """Get complete expertise on specific vulnerability types.

Supported vulnerability types:
- sql_injection: SQLInject
- xss: Cross-site scripting attack
- command_injection: command injection
- path_traversal: path traversal
- ssrf: Server request forgery
- deserialization: Unsafe deserialization
- hardcoded_secrets: Hardcoded credentials
- auth_bypass: Authentication bypass

The returned content includes:
- Vulnerability overview and harm
- Dangerous code patterns
- Detection method
- safety practices
- Fix example
"""
    
    @property
    def args_schema(self) -> Type[BaseModel]:
        return VulnerabilityKnowledgeInput
    
    async def _execute(self, vulnerability_type: str, project_language: Optional[str] = None) -> ToolResult:
        """Gain knowledge about vulnerabilities"""
        try:
            knowledge = await security_knowledge_rag.get_vulnerability_knowledge(
                vulnerability_type
            )

            if not knowledge:
                available = security_knowledge_rag.get_all_vulnerability_types()
                return ToolResult(
                    success=True,
                    data=f"Vulnerability type not found '{vulnerability_type}' knowledge.\n\nAvailable vulnerability types: {', '.join(available)}",
                    metadata={"available_types": available},
                )

            # Formatted output
            output_parts = [
                f"# {knowledge.get('title', vulnerability_type)}",
                f"Severity: {knowledge.get('severity', 'N/A')}",
            ]

            if knowledge.get("cwe_ids"):
                output_parts.append(f"CWE: {', '.join(knowledge['cwe_ids'])}")
            if knowledge.get("owasp_ids"):
                output_parts.append(f"OWASP: {', '.join(knowledge['owasp_ids'])}")

            #  v2.2: Add language mismatch warning
            content = knowledge.get("content", "")
            knowledge_lang = self._detect_code_language(content)

            if project_language and knowledge_lang:
                project_lang_lower = project_language.lower()
                if knowledge_lang.lower() != project_lang_lower:
                    output_parts.append("")
                    output_parts.append("=" * 60)
                    output_parts.append(f" **Important warning**: The following sample code is {knowledge_lang.upper()} language")
                    output_parts.append(f"   The project you are auditing is {project_language.upper()} Project")
                    output_parts.append("   **These code examples are for conceptual reference only and should not be directly applied to the target project!**")
                    output_parts.append("   Please look for equivalent vulnerability patterns specific to the language in the target project.")
                    output_parts.append("=" * 60)

            output_parts.append("")
            output_parts.append(content)

            #  v2.2: Add usage guide
            output_parts.append("")
            output_parts.append("---")
            output_parts.append(" **User Guide**:")
            output_parts.append("1. The above knowledge is for reference only, you must verify whether the vulnerability exists in the actual code")
            output_parts.append("2. Do not assume that the code patterns in the examples exist in your project")
            output_parts.append("3. only in read_file Only report vulnerabilities when there is indeed a problem in the code you read.")
            output_parts.append("4. If the sample language is different from the project language, find the equivalent vulnerability pattern in that language")

            return ToolResult(
                success=True,
                data="\n".join(output_parts),
                metadata={
                    **knowledge,
                    "knowledge_language": knowledge_lang,
                    "project_language": project_language,
                },
            )

        except Exception as e:
            logger.error(f"Get vulnerability knowledge failed: {e}")
            return ToolResult(
                success=False,
                error=f"Failed to obtain vulnerability knowledge: {str(e)}",
            )

    def _detect_code_language(self, content: str) -> Optional[str]:
        """Detect primary coding languages in knowledge content"""
        # Detect language tags in code blocks
        import re
        code_blocks = re.findall(r'```(\w+)', content)
        if code_blocks:
            # Most common languages for statistics
            from collections import Counter
            lang_counts = Counter(code_blocks)
            most_common = lang_counts.most_common(1)
            if most_common:
                return most_common[0][0]

        # Detection based on content features
        if "def " in content or "import " in content or "@app.route" in content:
            return "python"
        if "<?php" in content or "$_GET" in content or "$_POST" in content:
            return "php"
        if "function " in content and ("const " in content or "let " in content):
            return "javascript"
        if "func " in content and "package " in content:
            return "go"
        if "fn " in content and "let mut" in content:
            return "rust"
        if "public class" in content or "private void" in content:
            return "java"

        return None


class ListKnowledgeModulesInput(BaseModel):
    """List knowledge module inputs"""
    category: Optional[str] = Field(
        None,
        description="Filter by category: vulnerability, best_practice, remediation"
    )


class ListKnowledgeModulesTool(AgentTool):
    """
    List all available knowledge modules
    """
    
    @property
    def name(self) -> str:
        return "list_knowledge_modules"
    
    @property
    def description(self) -> str:
        return "List all available security knowledge modules, including vulnerability types, best practices, etc."
    
    @property
    def args_schema(self) -> Type[BaseModel]:
        return ListKnowledgeModulesInput
    
    async def _execute(self, category: Optional[str] = None) -> ToolResult:
        """List knowledge modules"""
        try:
            modules = security_knowledge_rag.get_all_vulnerability_types()
            
            output = "Available security knowledge modules:\n\n"
            output += "## Vulnerability type\n"
            for module in modules:
                output += f"- {module}\n"
            
            return ToolResult(
                success=True,
                data=output,
                metadata={"modules": modules},
            )
            
        except Exception as e:
            logger.error(f"List knowledge modules failed: {e}")
            return ToolResult(
                success=False,
                error=f"Failed to list knowledge modules: {str(e)}",
            )
