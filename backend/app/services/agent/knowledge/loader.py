"""
knowledge loader - Based onRAGThe knowledge module is loaded

Integrate security knowledge intoAgentin the system prompt words
"""

import logging
from typing import List, Dict, Any, Optional

from .base import KnowledgeCategory

logger = logging.getLogger(__name__)


class KnowledgeLoader:
    """
    knowledge loader
    
    Responsible forRAGThe retrieved knowledge is integrated intoAgentThe system prompts the word
    """
    
    def __init__(self, rag=None):
        # Delayed import avoids circular dependencies
        if rag is None:
            from .rag_knowledge import security_knowledge_rag
            rag = security_knowledge_rag
        self._rag = rag
    
    async def load_module(self, module_name: str) -> str:
        """
        Load a single knowledge module
        
        Args:
            module_name: module name (e.g.sql_injection, xssetc.)
            
        Returns:
            Module content
        """
        knowledge = await self._rag.get_vulnerability_knowledge(module_name)
        if knowledge:
            return knowledge.get("content", "")
        return ""
    
    async def load_modules(self, module_names: List[str]) -> Dict[str, str]:
        """
        Batch loading of knowledge modules
        
        Args:
            module_names: module name list
            
        Returns:
            Module name to content mapping
        """
        result = {}
        for name in module_names:
            content = await self.load_module(name)
            if content:
                result[name] = content
        return result
    
    async def search_knowledge(
        self,
        query: str,
        top_k: int = 3,
    ) -> List[Dict[str, Any]]:
        """
        Search related knowledge
        
        Args:
            query: search query
            top_k: Return quantity
            
        Returns:
            Related knowledge list
        """
        return await self._rag.search(query, top_k=top_k)
    
    def build_system_prompt_with_modules(
        self,
        base_prompt: str,
        module_names: List[str],
    ) -> str:
        """
        Build system prompt words containing knowledge modules (synchronized version, using built-in knowledge)
        
        Args:
            base_prompt: Basic system prompt words
            module_names: List of module names to load
            
        Returns:
            Enhanced system prompt words
        """
        if not module_names:
            return base_prompt
        
        # Use built-in knowledge (synchronized)
        knowledge_sections = []
        for name in module_names:
            knowledge = self._get_builtin_knowledge(name)
            if knowledge:
                knowledge_sections.append(f"### {knowledge['title']}\n{knowledge['content']}")
        
        if not knowledge_sections:
            return base_prompt
        
        knowledge_text = "\n\n".join(knowledge_sections)
        
        return f"""{base_prompt}

---
## Professional safety knowledge reference

The following is safety knowledge related to the current task, please refer to it when analyzing:

{knowledge_text}

---
"""
    
    def _get_builtin_knowledge(self, module_name: str) -> Optional[Dict[str, Any]]:
        """Get built-in knowledge (synchronized)"""
        module_name_normalized = module_name.lower().replace("-", "_").replace(" ", "_")
        
        for doc in self._rag._builtin_knowledge:
            if doc.id == f"vuln_{module_name_normalized}" or doc.id == module_name_normalized:
                return doc.to_dict()
        
        # fuzzy matching
        for doc in self._rag._builtin_knowledge:
            if module_name_normalized in doc.id or any(
                module_name_normalized in tag for tag in doc.tags
            ):
                return doc.to_dict()
        
        return None
    
    def get_available_modules(self) -> List[str]:
        """Get all available knowledge modules"""
        return self._rag.get_all_vulnerability_types()
    
    def get_all_module_names(self) -> List[str]:
        """Get all module names (including exploits and frameworks)"""
        vuln_types = self._rag.get_all_vulnerability_types()
        frameworks = self._rag.get_all_frameworks()
        return vuln_types + frameworks
    
    def validate_modules(self, module_names: List[str]) -> Dict[str, List[str]]:
        """
        Verify whether the knowledge module exists
        
        Args:
            module_names: List of module names to verify
            
        Returns:
            {"valid": [...], "invalid": [...]}
        """
        all_modules = self.get_all_module_names()
        all_modules_normalized = {m.lower().replace("-", "_") for m in all_modules}
        
        # Add common aliases
        aliases = {
            "sql": "sql_injection",
            "sqli": "sql_injection",
            "xss": "xss_reflected",
            "auth": "auth_bypass",
            "idor": "idor",
            "ssrf": "ssrf",
            "rce": "command_injection",
            "lfi": "path_traversal",
            "xxe": "xxe",
        }
        
        valid = []
        invalid = []
        
        for name in module_names:
            name_normalized = name.lower().replace("-", "_").replace(" ", "_")
            
            # Check for direct matches
            if name_normalized in all_modules_normalized:
                valid.append(name)
            # Check aliases
            elif name_normalized in aliases:
                valid.append(aliases[name_normalized])
            # Check for partial matches
            elif any(name_normalized in m for m in all_modules_normalized):
                valid.append(name)
            else:
                invalid.append(name)
        
        return {"valid": valid, "invalid": invalid}


# global instance
knowledge_loader = KnowledgeLoader()


# Convenience function
def get_available_modules() -> List[str]:
    """Get all available knowledge modules"""
    return knowledge_loader.get_available_modules()


def get_module_content(module_name: str) -> Optional[str]:
    """Get module content (synchronized)"""
    knowledge = knowledge_loader._get_builtin_knowledge(module_name)
    return knowledge.get("content") if knowledge else None
