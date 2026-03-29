"""
Django Correct verification
"""

from ..base import KnowledgeDocument, KnowledgeCategory


DJANGO_SECURITY = KnowledgeDocument(
    id="framework_django",
    title="Django Security",
    category=KnowledgeCategory.FRAMEWORK,
    tags=["django", "python", "web", "orm"],
    content="""
Django There are many security protections built in, but improper use can still introduce vulnerabilities.

## Built-in security features
1. CSRFprotect
2. XSSProtection (template automatic escaping)
3. SQLinjection protection (ORM)
4. Clickjacking protection
5. Secure password hashing

## Common vulnerability patterns

### SQLInject
```python
# danger - raw()andextra()
User.objects.raw(f"SELECT * FROM users WHERE name = '{name}'")
User.objects.extra(where=[f"name = '{name}'"])

# danger - RawSQL
from django.db.models.expressions import RawSQL
User.objects.annotate(val=RawSQL(f"SELECT {user_input}"))

# safe - UseORM
User.objects.filter(name=name)
User.objects.raw("SELECT * FROM users WHERE name = %s", [name])
```

### XSS
```python
# danger - Disable auto-escaping
{{ user_input|safe }}
{% autoescape off %}{{ user_input }}{% endautoescape %}
mark_safe(user_input)

# safe - Default escape
{{ user_input }}
```

### CSRFbypass
```python
# danger - DisableCSRF
@csrf_exempt
def my_view(request):
    pass

# danger - Build message
MIDDLEWARE = [
    # 'django.middleware.csrf.CsrfViewMiddleware',  # annotated
]
```

### Unsafe deserialization
```python
# danger - Signature data can be tampered with
from django.core import signing
data = signing.loads(user_input)  # ifSECRET_KEYleak

# danger - pickle
import pickle
data = pickle.loads(request.body)
```

### Sensitive information leaked
```python
# danger - DEBUGMode in production environment
DEBUG = True  # settings.py

# danger - Detailed error message
ALLOWED_HOSTS = []  # The empty list is inDEBUG=FalseAn error will be reported when
```

### File upload
```python
# danger - Do not verify file type
def upload(request):
    file = request.FILES['file']
    with open(f'/uploads/{file.name}', 'wb') as f:
        f.write(file.read())

# safe - Verify and rename
import uuid
def upload(request):
    file = request.FILES['file']
    ext = os.path.splitext(file.name)[1].lower()
    if ext not in ['.jpg', '.png', '.pdf']:
        raise ValidationError("Invalid file type")
    safe_name = f"{uuid.uuid4()}{ext}"
    # UseDjangofile storage
    default_storage.save(safe_name, file)
```

## Security configuration check
```python
# settings.py Security configuration
DEBUG = False
SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY')
ALLOWED_HOSTS = ['example.com']
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 31536000
X_FRAME_OPTIONS = 'DENY'
```
""",
)
