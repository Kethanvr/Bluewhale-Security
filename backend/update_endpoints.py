import glob
import re

for filepath in glob.glob("app/api/v1/endpoints/*.py"):
    with open(filepath, 'r') as f:
        content = f.read()

    # Find where current_user occurs in signature
    # Since endpoints have @router.something immediately followed by def, 
    # and then arguments which might span multiple lines.
    
    # We can match: current_user: [^=]+ = Depends\(deps.get_current_user\)
    # or variations
    
    # Actually, the string replacement can be done with regex:
    # 1. Remove it from signature:
    pattern1 = r",?\s*current_user\s*:\s*[A-Za-z_]+\s*=\s*Depends\(deps\.get_current_user\),?"
    pattern2 = r",?\s*current_user\s*:\s*[A-Za-z_]+\s*=\s*Depends\(deps\.get_current_active_superuser\),?"
    pattern3 = r",?\s*current_user\s*=\s*Depends\(deps\.get_current_user\),?"
    
    modified = re.sub(pattern1, "", content)
    modified = re.sub(pattern2, "", modified)
    modified = re.sub(pattern3, "", modified)
    
    if modified != content:
        print(f"Modifying {filepath}")
        
        # Now we need to inject `current_user = deps.get_current_user()` into the body of functions
        # A simple hack: anywhere there's `current_user.` we know it needs `current_user`
        # But wait, what if we just redefine User in memory or add `current_user = ...` at the top?
        # A simpler way: Find every function that has a docstring or just `def ...:\n`
        # We can regex replace `:\n    """` with `:\n    """\n    current_user = deps.get_current_user()`
        # Not all functions have docstrings.
        # How about regex replacing `\) -> [^:]+:\n` with `...:\n    current_user = deps.get_current_user()\n`
        
        def insert_mock(match):
            return f"{match.group(0)}\n    current_user = deps.get_current_user()"
        
        modified = re.sub(r"\)\s*(?:->\s*[^:]+)?\s*:", insert_mock, modified)
        
        with open(filepath, 'w') as f:
            f.write(modified)
