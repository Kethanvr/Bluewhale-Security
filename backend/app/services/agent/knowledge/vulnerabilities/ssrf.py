"""
SSRF (Server request forgery) Vulnerability knowledge
"""

from ..base import KnowledgeDocument, KnowledgeCategory


SSRF = KnowledgeDocument(
    id="vuln_ssrf",
    title="Server-Side Request Forgery (SSRF)",
    category=KnowledgeCategory.VULNERABILITY,
    tags=["ssrf", "request", "url", "network", "internal", "cloud"],
    severity="high",
    cwe_ids=["CWE-918"],
    owasp_ids=["A10:2021"],
    content="""
SSRFAllows an attacker to trick the server into making a request to an internal resource or any external address.

## danger mode

### Python
```python
# danger - Directly use the userURL
response = requests.get(user_provided_url)
urllib.request.urlopen(url_from_user)
httpx.get(user_url)

# danger - URLSplicing
base_url = "http://internal-api/"
requests.get(base_url + user_path)

# danger - pictures/File acquisition
image_url = request.args.get('url')
response = requests.get(image_url)
```

### Node.js
```javascript
// danger
fetch(req.body.url);
axios.get(userUrl);
http.get(url, callback);
```

## attack target
1. Internal services (localhost, 127.0.0.1, IntranetIP)
2. Cloud Metadata Service
   - AWS: http://169.254.169.254/latest/meta-data/
   - GCP: http://metadata.google.internal/
   - Azure: http://169.254.169.254/metadata/
3. internalAPIand database
4. file protocol (file://)

## Bypass technology
```
# IPbypass
http://127.0.0.1 -> http://127.1 -> http://0
http://localhost -> http://[::1]
http://2130706433 (decimal)
http://0x7f000001 (hexadecimal)

# DNSrebind
attacker.com -> Resolve to intranetIP

# URLparse differences
http://evil.com@internal/
http://internal#@evil.com
```

## Detection points
1. All initiatedHTTPrequest place
2. URLWhether the parameter comes from the user
3. Is thereURLWhitelist verification
4. Are protocols and ports restricted?

## safety practices
1. URLWhitelist verification
2. No access to internalIPaddress
3. UseDNSParse verification
4. Restriction Agreement (onlyhttp/https)
5. Disable or limit redirects

## Fix example
```python
import ipaddress
from urllib.parse import urlparse

def is_safe_url(url):
    try:
        parsed = urlparse(url)
        
        # only allowedhttp/https
        if parsed.scheme not in ['http', 'https']:
            return False
        
        # parseIP
        import socket
        ip = socket.gethostbyname(parsed.hostname)
        ip_obj = ipaddress.ip_address(ip)
        
        # No privateIP
        if ip_obj.is_private or ip_obj.is_loopback:
            return False
        
        # Whitelist domain name
        if parsed.hostname not in ALLOWED_HOSTS:
            return False
            
        return True
    except:
        return False

# Use
if is_safe_url(user_url):
    response = requests.get(user_url, allow_redirects=False)
```
""",
)
