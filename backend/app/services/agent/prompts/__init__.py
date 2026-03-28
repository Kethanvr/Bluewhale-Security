"""
Agent Prompts module

Provide professional system prompt word templates, designed with reference to industry best practices.
Support:
- Vulnerability Type Specific Knowledge Module
- Dynamic module loading
- Code audit best practices
"""

from pathlib import Path
from typing import Dict, List, Set, Optional
import logging

logger = logging.getLogger(__name__)

# module directory
PROMPTS_DIR = Path(__file__).parent
VULNERABILITIES_DIR = PROMPTS_DIR / "vulnerabilities"
FRAMEWORKS_DIR = PROMPTS_DIR / "frameworks"


def get_available_prompt_modules() -> Dict[str, List[str]]:
    """
    Get all available prompt word modules
    
    Returns:
        Dictionary of modules organized by categories {category: [module_names]}
    """
    available_modules = {}
    
    # Scan categories of directories
    for category_dir in [VULNERABILITIES_DIR, FRAMEWORKS_DIR]:
        if not category_dir.exists():
            continue
            
        category_name = category_dir.name
        modules = []
        
        # Scan .jinja or .py File
        for file_path in category_dir.glob("*.jinja"):
            module_name = file_path.stem
            if not module_name.startswith("_"):
                modules.append(module_name)
        
        for file_path in category_dir.glob("*.py"):
            module_name = file_path.stem
            if not module_name.startswith("_"):
                modules.append(module_name)
        
        if modules:
            available_modules[category_name] = sorted(set(modules))
    
    return available_modules


def get_all_module_names() -> Set[str]:
    """Get all module names"""
    all_modules = set()
    for category_modules in get_available_prompt_modules().values():
        all_modules.update(category_modules)
    return all_modules


def validate_module_names(module_names: List[str]) -> Dict[str, List[str]]:
    """
    Verify module name is valid
    
    Args:
        module_names: List of module names to verify
        
    Returns:
        {"valid": [...], "invalid": [...]}
    """
    available_modules = get_all_module_names()
    valid_modules = []
    invalid_modules = []
    
    for module_name in module_names:
        if module_name in available_modules:
            valid_modules.append(module_name)
        else:
            # Try fuzzy matching
            matched = False
            for am in available_modules:
                if module_name.lower() in am.lower() or am.lower() in module_name.lower():
                    valid_modules.append(am)
                    matched = True
                    break
            if not matched:
                invalid_modules.append(module_name)
    
    return {"valid": valid_modules, "invalid": invalid_modules}


def generate_modules_description() -> str:
    """Generate module description text (for tool parameter description)"""
    available_modules = get_available_prompt_modules()
    
    if not available_modules:
        return "No prompt modules available"
    
    all_module_names = get_all_module_names()
    if not all_module_names:
        return "No prompt modules available"
    
    sorted_modules = sorted(all_module_names)
    modules_str = ", ".join(sorted_modules[:15])
    if len(sorted_modules) > 15:
        modules_str += f"... (total{len(sorted_modules)}a)"
    
    return (
        f"Available knowledge modules (most5a): {modules_str}. "
        f"Example: sql_injection, xss For analysis of specific vulnerability types"
    )


def load_prompt_module(module_name: str) -> Optional[str]:
    """
    Load a single prompt word module
    
    Args:
        module_name: module name
        
    Returns:
        Module contents (if present)
    """
    available_modules = get_available_prompt_modules()
    
    # Find module path
    module_path = None
    
    for category, modules in available_modules.items():
        if module_name in modules:
            # Prioritize search jinja File
            jinja_path = PROMPTS_DIR / category / f"{module_name}.jinja"
            if jinja_path.exists():
                module_path = jinja_path
                break
            
            # alternative py File
            py_path = PROMPTS_DIR / category / f"{module_name}.py"
            if py_path.exists():
                module_path = py_path
                break
    
    if not module_path or not module_path.exists():
        logger.warning(f"Prompt module not found: {module_name}")
        return None
    
    try:
        content = module_path.read_text(encoding="utf-8")
        logger.debug(f"Loaded prompt module: {module_name}")
        return content
    except Exception as e:
        logger.warning(f"Failed to load prompt module {module_name}: {e}")
        return None


def load_prompt_modules(module_names: List[str]) -> Dict[str, str]:
    """
    Batch loading prompt word module
    
    Args:
        module_names: module name list
        
    Returns:
        Module name to content mapping
    """
    result = {}
    for name in module_names:
        content = load_prompt_module(name)
        if content:
            result[name] = content
    return result


def build_specialized_prompt(
    base_prompt: str,
    module_names: List[str],
) -> str:
    """
    Construct prompt words containing professional knowledge modules
    
    Args:
        base_prompt: Basic prompt words
        module_names: The name of the module to load
        
    Returns:
        Enhanced prompt words
    """
    if not module_names:
        return base_prompt
    
    modules = load_prompt_modules(module_names)
    
    if not modules:
        return base_prompt
    
    knowledge_sections = []
    for name, content in modules.items():
        knowledge_sections.append(f"<{name}_knowledge>\n{content}\n</{name}_knowledge>")
    
    knowledge_text = "\n\n".join(knowledge_sections)
    
    return f"""{base_prompt}

<specialized_knowledge>
The following are the expertise modules you have loaded. Please refer to this knowledge when performing tasks:

{knowledge_text}
</specialized_knowledge>
"""


# Import system prompt words
from .system_prompts import (
    CORE_SECURITY_PRINCIPLES,
    FILE_VALIDATION_RULES,  #  v2.1
    VULNERABILITY_PRIORITIES,
    TOOL_USAGE_GUIDE,
    MULTI_AGENT_RULES,
    build_enhanced_prompt,
)


__all__ = [
    # Module management
    "get_available_prompt_modules",
    "get_all_module_names",
    "validate_module_names",
    "generate_modules_description",
    "load_prompt_module",
    "load_prompt_modules",
    "build_specialized_prompt",
    # System prompt word
    "CORE_SECURITY_PRINCIPLES",
    "FILE_VALIDATION_RULES",  #  v2.1
    "VULNERABILITY_PRIORITIES",
    "TOOL_USAGE_GUIDE",
    "MULTI_AGENT_RULES",
    "build_enhanced_prompt",
]

