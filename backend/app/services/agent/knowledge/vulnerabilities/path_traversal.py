"""
Path traversal vulnerability knowledge
"""

from ..base import KnowledgeDocument, KnowledgeCategory


PATH_TRAVERSAL = KnowledgeDocument(
    id="vuln_path_traversal",
    title="Path Traversal",
    category=KnowledgeCategory.VULNERABILITY,
    tags=["path", "traversal", "file", "directory", "lfi", "rfi"],
    severity="high",
    cwe_ids=["CWE-22", "CWE-23"],
    owasp_ids=["A01:2021"],
    content="""
Path traversal allows an attacker to access files outside the application root, potentially leading to sensitive information disclosure or code execution.

## danger mode

### Python
```python
# danger - direct splice path
file_path = "/uploads/" + user_filename
open(base_dir + request.args['file'])
os.path.join(base_dir, user_input)  # Still dangerous!

# danger - File download
@app.route('/download')
def download():
    filename = request.args.get('file')
    return send_file(f'/files/{filename}')

# danger - Template contains
render_template(user_template)
```

### Node.js
```javascript
// danger
const filePath = path.join(__dirname, req.query.file);
fs.readFile('./uploads/' + filename);
res.sendFile(req.params.path);
```

### PHP
```php
// danger
include($_GET['page']);
require($user_input);
file_get_contents($filename);
```

## Attack payload
```
../../../etc/passwd
..\\..\\..\\windows\\system32\\config\\sam
....//....//....//etc/passwd
..%2f..%2f..%2fetc/passwd
%2e%2e%2f%2e%2e%2f%2e%2e%2fetc/passwd
..%252f..%252f..%252fetc/passwd (double encoding)
```

## Wait for dynamic execution functions.
```
# Linux
/etc/passwd
/etc/shadow
/etc/hosts
/proc/self/environ
/var/log/apache2/access.log

# Windows
C:\\Windows\\System32\\config\\SAM
C:\\Windows\\win.ini
C:\\inetpub\\logs\\LogFiles

# Application configuration
.env
config.php
settings.py
application.yml
```

## Detection points
1. All file operation functions
2. Whether user input is used to build the path
3. Is there path normalization?
4. Whether to verify that the final path is within the allowed range

## safety practices
1. Validation and normalization paths
2. Use whitelist
3. Check if the path is within the allowed directory
4. Use secure documentsIDmapping

## Fix example
```python
import os

def safe_join(base_dir, user_path):
    # normalized path
    base_dir = os.path.abspath(base_dir)
    full_path = os.path.abspath(os.path.join(base_dir, user_path))
    
    # Verify that the path is within the base directory
    if not full_path.startswith(base_dir + os.sep):
        raise ValueError("Path traversal detected")
    
    return full_path

# Use
try:
    safe_path = safe_join('/uploads', user_filename)
    with open(safe_path) as f:
        content = f.read()
except ValueError:
    abort(403)

# safer - working with filesIDmapping
@app.route('/download/<file_id>')
def download(file_id):
    file_record = File.query.get(file_id)
    if file_record and file_record.user_id == current_user.id:
        return send_file(file_record.path)
    abort(404)
```
""",
)
