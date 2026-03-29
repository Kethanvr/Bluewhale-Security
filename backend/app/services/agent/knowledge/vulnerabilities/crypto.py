"""
Encryption related vulnerability knowledge
"""

from ..base import KnowledgeDocument, KnowledgeCategory


WEAK_CRYPTO = KnowledgeDocument(
    id="vuln_weak_crypto",
    title="Weak Cryptography",
    category=KnowledgeCategory.VULNERABILITY,
    tags=["crypto", "encryption", "hash", "md5", "sha1"],
    severity="medium",
    cwe_ids=["CWE-327", "CWE-328"],
    owasp_ids=["A02:2021"],
    content="""
Using weak encryption algorithms or improper encryption implementation can lead to data leakage.

## danger mode

### Weak hash algorithm
```python
# danger - MD5/SHA1for password
password_hash = hashlib.md5(password.encode()).hexdigest()
password_hash = hashlib.sha1(password.encode()).hexdigest()

# danger - Unsalted hash
hash = hashlib.sha256(password.encode()).hexdigest()
```

### Weak encryption algorithm
```python
# danger - DES/3DES
from Crypto.Cipher import DES
cipher = DES.new(key, DES.MODE_ECB)

# danger - ECBmode
cipher = AES.new(key, AES.MODE_ECB)

# danger - weak key
key = "12345678"  # short key
key = password.encode()[:16]  # Derived from password
```

### Unsafe random numbers
```python
# danger - Userandommodule
import random
token = ''.join(random.choices(string.ascii_letters, k=32))
session_id = random.randint(0, 999999)
```

## Detect keywords
- md5, sha1, des, 3des, rc4
- MODE_ECB
- random.random, random.randint
- hardcoded key/IV

## safety practices
1. Password usagebcrypt/argon2/scrypt
2. Encryption usageAES-256-GCM
3. UsesecretsModule generates random numbers
4. UseKDFderived key

## Fix example
```python
# safe - Password hash
import bcrypt
password_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt())

# safe - Encryption
from cryptography.fernet import Fernet
key = Fernet.generate_key()
cipher = Fernet(key)

# safe - random number
import secrets
token = secrets.token_urlsafe(32)
```
""",
)


HARDCODED_SECRETS = KnowledgeDocument(
    id="vuln_hardcoded_secrets",
    title="Hardcoded Secrets",
    category=KnowledgeCategory.VULNERABILITY,
    tags=["secrets", "password", "credentials", "api-key", "token", "leak"],
    severity="high",
    cwe_ids=["CWE-798", "CWE-259"],
    owasp_ids=["A07:2021"],
    content="""
Hardcoded credentials can be extracted by attackers from source code, logs, or configuration files.

## danger mode

### hardcoded password
```python
# danger
password = "admin123"
db_password = "P@ssw0rd!"
root_password = "toor"
```

### hardcodedAPIkey
```python
# danger
api_key = "sk-1234567890abcdef"
aws_access_key = "AKIAIOSFODNN7EXAMPLE"
stripe_key = "sk_live_xxxxx"
github_token = "ghp_xxxxxxxxxxxx"
```

### Hardcoded connection string
```python
# danger
connection_string = "mysql://root:password@localhost/db"
redis_url = "redis://:password@localhost:6379"
mongodb_uri = "mongodb://admin:pass@localhost:27017"
```

### Key in configuration file
```yaml
# danger - config.yaml
database:
  password: "secret123"
jwt:
  secret: "my-jwt-secret"
```

## Detect regular
```regex
# API Keys
(api[_-]?key|apikey)['\"]?\\s*[:=]\\s*['\"][a-zA-Z0-9]{16,}['\"]
# AWS Keys
AKIA[0-9A-Z]{16}
# Private Keys
-----BEGIN (RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----
# JWT Secrets
(jwt[_-]?secret|secret[_-]?key)['\"]?\\s*[:=]\\s*['\"][^'\"]+['\"]
```

## safety practices
1. Use environment variables
2. Use key management services(AWS Secrets Manager, HashiCorp Vault)
3. Use.gitignoreExclude sensitive files
4. Usegit-secretsPrevent submission
5. Rotate keys regularly

## Fix example
```python
# safe - environment variables
import os
password = os.environ.get("DB_PASSWORD")
api_key = os.environ.get("API_KEY")

# safe - Configuration file references environment variables
# config.yaml
database:
  password: ${DB_PASSWORD}
```
""",
)
