"""
Knowledge of Authentication and Authorization Vulnerabilities
"""

from ..base import KnowledgeDocument, KnowledgeCategory


AUTH_BYPASS = KnowledgeDocument(
    id="vuln_auth_bypass",
    title="Authentication Bypass",
    category=KnowledgeCategory.VULNERABILITY,
    tags=["authentication", "bypass", "login", "session", "jwt"],
    severity="critical",
    cwe_ids=["CWE-287", "CWE-306"],
    owasp_ids=["A07:2021"],
    content="""
Authentication bypass allows an attacker to access the system without providing valid credentials.

## danger mode

### JWTMissing validation
```python
# danger - Don't verify signature
jwt.decode(token, options={"verify_signature": False})

# danger - allownonealgorithm
jwt.decode(token, algorithms=["HS256", "none"])

# danger - weak key
jwt.encode(payload, "secret", algorithm="HS256")
```

### Session management issues
```python
# danger - Predictable sessionsID
session_id = str(user_id)
session_id = hashlib.md5(username.encode()).hexdigest()

# danger - session pinning
session['user'] = user  # Not regenerated after loginsession
```

### Authentication logic flaw
```python
# danger - Logic bypass
if user.is_admin or request.args.get('admin') == 'true':
    return admin_panel()

# danger - Default credentials
if username == "admin" and password == "admin":
    return login_success()
```

## Detection points
1. JWTalgorithm and signature verification
2. sessionIDof randomness
3. Whether to regenerate the session after logging in
4. Authentication logical integrity
5. Default/Hardcoded credentials

## safety practices
1. Force verificationJWTsignature
2. Use strong random sessionsID
3. Regenerate session after login
4. Multi-factor authentication
5. Account lock mechanism

## Fix example
```python
# safe - Correct verificationJWT
jwt.decode(token, SECRET_KEY, algorithms=["HS256"])

# safe - Regenerate session after login
session.regenerate()
session['user_id'] = user.id
```
""",
)


IDOR = KnowledgeDocument(
    id="vuln_idor",
    title="Insecure Direct Object Reference (IDOR)",
    category=KnowledgeCategory.VULNERABILITY,
    tags=["idor", "authorization", "access-control", "bola"],
    severity="high",
    cwe_ids=["CWE-639"],
    owasp_ids=["A01:2021"],
    content="""
IDOR(Insecure Direct Object Reference) allows an attacker to access other users' data by modifying parameters.

## danger mode

### Directly using user inputID
```python
# danger - No permission check
@app.route('/api/user/<user_id>')
def get_user(user_id):
    return User.query.get(user_id).to_dict()

# danger - file access
@app.route('/download/<file_id>')
def download(file_id):
    return send_file(f"/uploads/{file_id}")
```

### APIendpoint
```python
# danger
GET /api/orders/12345  # Can be changed to other ordersID
GET /api/users/100/profile
DELETE /api/documents/999
```

## Attack method
1. Increment/DecreasingIDvalue
2. Use another user'sID
3. Batch enumeration
4. Parameter contamination

## Detection points
1. Check all usesIDendpoint of parameter
2. Verify permissions check
3. Check to verify resource ownership
4. Pay attention to the batch operation interface

## safety practices
1. Always verify resource ownership
2. UseUUIDreplace auto-incrementID
3. Implement role-based access control
4. Record access log

## Fix example
```python
# safe - Verify ownership
@app.route('/api/user/<user_id>')
@login_required
def get_user(user_id):
    user = User.query.get(user_id)
    if user.id != current_user.id and not current_user.is_admin:
        abort(403)
    return user.to_dict()

# safe - Use current user context
@app.route('/api/profile')
@login_required
def get_profile():
    return current_user.to_dict()
```
""",
)


BROKEN_ACCESS_CONTROL = KnowledgeDocument(
    id="vuln_broken_access_control",
    title="Broken Access Control",
    category=KnowledgeCategory.VULNERABILITY,
    tags=["access-control", "authorization", "privilege", "rbac"],
    severity="critical",
    cwe_ids=["CWE-284", "CWE-285"],
    owasp_ids=["A01:2021"],
    content="""
Access control failures allow users to perform actions beyond their permissions.

## danger mode

### Missing permission check
```python
# danger - No permission verification for management functions
@app.route('/admin/delete_user/<user_id>')
def delete_user(user_id):
    User.query.get(user_id).delete()
    return "Deleted"

# danger - Only frontend hidden
# The frontend hides the button, butAPIno protection
```

### Privilege escalation
```python
# danger - Modifiable roles
@app.route('/api/user/update', methods=['POST'])
def update_user():
    user = current_user
    user.role = request.json.get('role')  # Users can upgrade their permissions themselves
    db.commit()
```

### Horizontal ultra vires
```python
# danger - Can access other user data
@app.route('/api/orders')
def get_orders():
    user_id = request.args.get('user_id')  # Any user can be specified
    return Order.query.filter_by(user_id=user_id).all()
```

## Detection points
1. Whether all sensitive operations have permission checks
2. Check whether permissions are on the server side
3. Can I modify my permissions?
4. Can you access other users' resources?

## safety practices
1. All access is denied by default
2. Server-side mandatory permission check
3. UseRBAC/ABAC
4. Log all access attempts
5. Regularly audit permission configuration

## Fix example
```python
# safe - Decorator checks permissions
@app.route('/admin/delete_user/<user_id>')
@login_required
@admin_required
def delete_user(user_id):
    User.query.get(user_id).delete()
    return "Deleted"

# safe - Whitelist editable fields
ALLOWED_FIELDS = ['name', 'email', 'avatar']
@app.route('/api/user/update', methods=['POST'])
@login_required
def update_user():
    for field in request.json:
        if field in ALLOWED_FIELDS:
            setattr(current_user, field, request.json[field])
```
""",
)
