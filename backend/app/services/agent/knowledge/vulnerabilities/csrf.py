"""
CSRF(Cross-site request forgery) vulnerability knowledge module
"""

from ..base import KnowledgeDocument, KnowledgeCategory

CSRF = KnowledgeDocument(
    id="vuln_csrf",
    title="Cross-site request forgery (CSRF)",
    category=KnowledgeCategory.VULNERABILITY,
    tags=["csrf", "cross-site", "request-forgery", "state-changing"],
    content="""
# Cross-site request forgery (CSRF)

## Overview

CSRF(Cross-Site Request Forgery) attack allows an attacker to trick a user into authenticatingWebThe application performs unexpected operations.

## vulnerability mode

### 1. missingCSRF Token
```python
# danger mode - NoneCSRFprotect
@app.route('/transfer', methods=['POST'])
def transfer():
    to_account = request.form['to']
    amount = request.form['amount']
    # Execute the transfer directly, noCSRFVerify
    execute_transfer(to_account, amount)
```

### 2. TokenAuthentication bypass
```python
# danger mode - TokenPredictable or not validating correctly
def verify_csrf(request):
    token = request.form.get('csrf_token')
    # Check onlytokenExists, does not verify value
    return token is not None  # should be compared to the actual value
```

### 3. Use for sensitive operationsGETRequest
```python
# danger mode - Status change operations useGET
@app.route('/delete/<id>', methods=['GET'])
def delete_item(id):
    Item.query.filter_by(id=id).delete()
```

## discovery technology

1. Check for status change operationsHTTPmethod
2. Verify existenceCSRF Token
3. CheckTokenValidation logic
4. FindSameSite CookieConfiguration
5. Analyze protection mechanisms for sensitive operations

## Test steps

1. Identify the state change endpoint (POST/PUT/DELETE)
2. Check if the request containsCSRF Token
3. Try replaying the request (withoutTokenor expiredToken)
4. CheckReferrerVerify
5. Test cross-domain requests

## Repair suggestions

```python
# safe mode - UseCSRF Token
from flask_wtf.csrf import CSRFProtect

csrf = CSRFProtect(app)

@app.route('/transfer', methods=['POST'])
@csrf.exempt  # Do not useexempt
def transfer():
    # TokenAutomatic verification
    pass

# safe mode - SameSite Cookie
response.set_cookie(
    'session',
    value=session_id,
    samesite='Strict',  # or 'Lax'
    secure=True,
    httponly=True
)
```

## Severity assessment

- Involving financial operations:Critical
- Involving account settings:High
- Involving data modification:Medium
- Only affects personal preference:Low
""",
)

__all__ = ["CSRF"]
