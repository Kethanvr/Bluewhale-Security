"""
Deserialization vulnerability knowledge
"""

from ..base import KnowledgeDocument, KnowledgeCategory


INSECURE_DESERIALIZATION = KnowledgeDocument(
    id="vuln_deserialization",
    title="Insecure Deserialization",
    category=KnowledgeCategory.VULNERABILITY,
    tags=["deserialization", "pickle", "yaml", "json", "object", "rce"],
    severity="critical",
    cwe_ids=["CWE-502"],
    owasp_ids=["A08:2021"],
    content="""
Insecure deserialization can lead to remote code execution, denial of service, or privilege escalation.

## danger mode

### Python Pickle
```python
# danger - Deserialize untrusted data
import pickle
data = pickle.loads(user_data)
data = pickle.load(open(user_file, 'rb'))

# danger - Receive via network
data = pickle.loads(request.data)
```

### Python YAML
```python
# danger - unsafeyaml.load
import yaml
data = yaml.load(user_input)  # WithoutLoaderparameters
data = yaml.load(user_input, Loader=yaml.Loader)  # unsafeLoader
```

### Python Marshal
```python
# danger
import marshal
code = marshal.loads(user_data)
```

### Java
```java
// danger - ObjectInputStream
ObjectInputStream ois = new ObjectInputStream(userInput);
Object obj = ois.readObject();

// danger - XMLDecoder
XMLDecoder decoder = new XMLDecoder(userInput);
Object obj = decoder.readObject();
```

### PHP
```php
// danger
$data = unserialize($_POST['data']);
```

### Node.js
```javascript
// danger - node-serialize
var serialize = require('node-serialize');
var obj = serialize.unserialize(userInput);
```

## Attack principle
```python
# Pickle RCEExample
import pickle
import os

class Exploit:
    def __reduce__(self):
        return (os.system, ('id',))

payload = pickle.dumps(Exploit())
# Executed during deserializationos.system('id')
```

## Detection points
1. Searchpickle.loads, yaml.load, unserialize
2. Check if the data source is trustworthy
3. Check if there is signature verification
4. Pay attention to the serialized data received by the network

## safety practices
1. Avoid deserializing untrusted data
2. Use a safe serialization format (JSON)
3. Useyaml.safe_load()
4. Implement integrity checks (HMACsignature)
5. Use a whitelist to limit the classes that can be deserialized

## Fix example
```python
# safe - UseJSON
import json
data = json.loads(user_input)

# safe - Usesafe_load
import yaml
data = yaml.safe_load(user_input)

# safe - Signature verification
import hmac
import pickle

def safe_loads(data, signature, key):
    expected_sig = hmac.new(key, data, 'sha256').hexdigest()
    if not hmac.compare_digest(signature, expected_sig):
        raise ValueError("Invalid signature")
    return pickle.loads(data)
```
""",
)
