"""
Open redirect vulnerability knowledge module
"""

from ..base import KnowledgeDocument, KnowledgeCategory

OPEN_REDIRECT = KnowledgeDocument(
    id="vuln_open_redirect",
    title="open redirect",
    category=KnowledgeCategory.VULNERABILITY,
    tags=["open-redirect", "url", "phishing", "unvalidated-redirect"],
    content="""
# Open redirect vulnerability

## Overview

Open redirects allow attackers to redirect users from legitimate websites to malicious websites, often used in phishing attacks or to bypass security checks.

## vulnerability mode

### 1. direct redirect
```python
# danger mode - Unvalidated redirect
@app.route('/redirect')
def redirect_page():
    url = request.args.get('url')
    return redirect(url)  # Can be redirected to anyURL
```

### 2. Redirect after login
```python
# danger mode - Redirect after login
@app.route('/login', methods=['POST'])
def login():
    next_url = request.args.get('next', '/')
    if authenticate(request.form):
        return redirect(next_url)  # may be exploited
```

### 3. protocol relativeURL
```python
# danger mode - protocol relativeURLNot processed
url = request.args.get('goto')
# //evil.com will be parsed as http://evil.com
return redirect(url)
```

### 4. JavaScriptRedirect
```javascript
// danger mode - JSopen redirect in
var url = new URLSearchParams(window.location.search).get('redirect');
window.location = url;  // Not verified
```

## Common bypass techniques

```
# Basically bypass
?url=https://evil.com
?url=//evil.com
?url=\/\/evil.com
?url=https:evil.com

# Domain name confusion
?url=https://legitimate.com@evil.com
?url=https://legitimate.com.evil.com
?url=https://evil.com?legitimate.com

# encoding bypass
?url=%68%74%74%70%73%3a%2f%2f%65%76%69%6c%2e%63%6f%6d
?url=https://evil.com  # Unicodefull stop
```

## discovery technology

1. Searchredirect,url,next,gotoand other parameters
2. Check the response headers forLocation
3. analysisJavaScriptinlocationAssignment
4. FindURLHandle related functions

## Repair suggestions

```python
from urllib.parse import urlparse

ALLOWED_HOSTS = ['example.com', 'app.example.com']

def is_safe_url(url):
    if not url:
        return False
    
    # Check protocol
    parsed = urlparse(url)
    
    # Only relative paths allowed
    if not parsed.netloc:
        return url.startswith('/')
    
    # Check domain name whitelist
    return parsed.netloc in ALLOWED_HOSTS

@app.route('/redirect')
def redirect_page():
    url = request.args.get('url', '/')
    if not is_safe_url(url):
        url = '/'
    return redirect(url)

# Djangobuilt-in functions
from django.utils.http import url_has_allowed_host_and_scheme

if url_has_allowed_host_and_scheme(url, allowed_hosts=ALLOWED_HOSTS):
    return redirect(url)
```

## Severity assessment

- Available forOAuth/SSOBypass:High
- Database connection stringMedium
- Restricted scenarios:Low
""",
)

__all__ = ["OPEN_REDIRECT"]
