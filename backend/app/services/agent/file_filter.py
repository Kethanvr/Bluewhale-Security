import re
import os

SKIP_EXTENSIONS = {
    ".md", ".txt", ".json", ".lock", ".png", 
    ".jpg", ".svg", ".ico", ".css", ".yaml",
    ".toml", ".env.example", ".gitignore"
}

SKIP_FOLDERS = {
    "node_modules", ".git", "dist", "build", 
    "__pycache__", ".next", "coverage"
}

HIGH_PRIORITY = [
    "auth", "login", "api", "route", "server",
    "config", "env", "database", "db", "admin",
    "middleware", "handler", "controller"
]

def should_skip_file(filepath: str, content: str = "") -> bool:
    """Check if a file should be skipped based on extension, folder, or content size/minification."""
    path_parts = filepath.split(os.sep)
    
    # Check skipped folders
    if any(folder in path_parts for folder in SKIP_FOLDERS):
        return True
        
    # Check extensions
    _, ext = os.path.splitext(filepath)
    if ext.lower() in SKIP_EXTENSIONS:
        return True
        
    # Check size if content is provided
    if content:
        size = len(content.encode("utf-8"))
        if size < 100 or size > 50000:
            return True
        # Check if minified
        if "\n" not in content and len(content) > 500:
            return True
            
    return False

def priority_score(filepath: str) -> int:
    """Score 0-100 based on filename keywords."""
    score = 0
    name = filepath.lower()
    
    for keyword in HIGH_PRIORITY:
        if keyword in name:
            score += 10
            
    if "api/v1/" in name or "pages/api/" in name or "app/api/" in name or "routes/" in name:
        score += 30
        
    return score

def chunk_file_by_functions(content: str, max_chars: int = 5000) -> list[str]:
    """Split content on function/class boundaries, keeping chunks under max_chars."""
    boundaries = re.split(
        r'\n(?=(?:def |async def |export function |export const |export default |class ))', 
        content
    )
    
    chunks = []
    current = ""
    for block in boundaries:
        if len(current) + len(block) > max_chars:
            if current:
                chunks.append(current)
            current = block
        else:
            current += block
    if current:
        chunks.append(current)
        
    return chunks

def get_model_settings(model_size: str) -> dict:
    """"small" (1-4B), "medium" (7-13B), "large" (gemini/claude/gpt4)"""
    model_size = model_size.lower()
    
    if "small" in model_size or "mini" in model_size or "2b" in model_size or "3b" in model_size or "4b" in model_size:
        return {
            "max_files": 20, 
            "max_chunks_per_file": 3, 
            "max_chars": 4000, 
            "concurrency": 1, 
            "gap_ms": 0
        }
    elif "medium" in model_size or "7b" in model_size or "8b" in model_size or "13b" in model_size or "14b" in model_size:
        return {
            "max_files": 50, 
            "max_chunks_per_file": 5, 
            "max_chars": 6000, 
            "concurrency": 1, 
            "gap_ms": 0
        }
    else: # large
        return {
            "max_files": 200, 
            "max_chunks_per_file": 10, 
            "max_chars": 12000, 
            "concurrency": 3, 
            "gap_ms": 4000
        }
