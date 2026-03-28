import glob
import re

for filepath in glob.glob("app/api/v1/endpoints/*.py"):
    with open(filepath, 'r') as f:
        content = f.read()

    # Regex patterns to remove current_user from the arguments
    # We will remove: current_user: AnyType = Depends(...)
    # or current_user = Depends(...) 
    
    pat1 = r"\s*current_user\s*:\s*[A-Za-z0-9_\[\]]+\s*=\s*Depends\([^)]+\),?"
    pat2 = r"\s*current_user\s*=\s*Depends\([^)]+\),?"
    
    if not (re.search(pat1, content) or re.search(pat2, content)):
        continue
        
    print(f"Fixing {filepath}")
    
    # We will process line by line to inject current_user = deps.get_current_user()
    lines = content.split('\n')
    out_lines = []
    
    in_def = False
    needs_injection = False
    
    for i, line in enumerate(lines):
        if line.lstrip().startswith("@router."):
            pass
        if line.lstrip().startswith("def ") or line.lstrip().startswith("async def "):
            in_def = True
            
        modified_line = re.sub(r"current_user\s*:\s*[A-Za-z0-9_\[\]]+\s*=\s*Depends\([^)]+\),?", "", line)
        modified_line = re.sub(r"current_user\s*=\s*Depends\([^)]+\),?", "", modified_line)
        
        if modified_line != line:
            needs_injection = True
            # if we replaced it, and the line is now empty except spaces, just skip
            if not modified_line.strip():
                continue
            line = modified_line
            
        out_lines.append(line)
        
        if in_def and needs_injection:
            if re.search(r"\)\s*(?:->\s*[^:]+)?\s*:", line):
                in_def = False
                needs_injection = False
                
                # find indent inside the function by looking ahead or just using def indent + 4 spaces
                indent_match = re.match(r"^(\s*)", line)
                if not indent_match:
                    indent = "    "
                else:
                    indent = indent_match.group(1) + "    "
                    if not line.startswith(" "):
                        indent = "    " # def is at column 0 usually
                    
                # We need to consider if line has the def keyword itself
                def_indent_match = re.match(r"^(\s*)(?:async\s+)?def\s", [l for l in out_lines if "def " in l][-1])
                if def_indent_match:
                    indent = def_indent_match.group(1) + "    "
                    
                out_lines.append(indent + "current_user = deps.get_current_user()")
                
    with open(filepath, 'w') as f:
        f.write('\n'.join(out_lines))
