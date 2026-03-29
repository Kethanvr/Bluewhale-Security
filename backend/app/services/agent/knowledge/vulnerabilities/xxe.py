"""
XXE (XMLExternal entity injection) Vulnerability knowledge
"""

from ..base import KnowledgeDocument, KnowledgeCategory


XXE = KnowledgeDocument(
    id="vuln_xxe",
    title="XML External Entity (XXE) Injection",
    category=KnowledgeCategory.VULNERABILITY,
    tags=["xxe", "xml", "entity", "injection", "ssrf"],
    severity="high",
    cwe_ids=["CWE-611"],
    owasp_ids=["A05:2021"],
    content="""
XXEAllow attackers to passXMLExternal entities read server files and executeSSRFattack or cause a denial of service.

## danger mode

### Python
```python
# danger - lxmlDefault configuration
from lxml import etree
doc = etree.parse(user_xml)
doc = etree.fromstring(user_xml)

# danger - xml.etree (Python < 3.7.1)
import xml.etree.ElementTree as ET
ET.parse(user_xml)

# danger - xml.dom
from xml.dom import minidom
minidom.parseString(user_xml)
```

### Java
```java
// danger - DocumentBuilderDefault configuration
DocumentBuilderFactory dbf = DocumentBuilderFactory.newInstance();
DocumentBuilder db = dbf.newDocumentBuilder();
Document doc = db.parse(userInput);

// danger - SAXParser
SAXParserFactory spf = SAXParserFactory.newInstance();
SAXParser parser = spf.newSAXParser();
parser.parse(userInput, handler);
```

### PHP
```php
// danger
$doc = simplexml_load_string($xml);
$doc = new DOMDocument();
$doc->loadXML($xml);
```

## Attack payload

### file reading
```xml
<?xml version="1.0"?>
<!DOCTYPE foo [
  <!ENTITY xxe SYSTEM "file:///etc/passwd">
]>
<root>&xxe;</root>
```

### SSRF
```xml
<?xml version="1.0"?>
<!DOCTYPE foo [
  <!ENTITY xxe SYSTEM "http://internal-server/api">
]>
<root>&xxe;</root>
```

### Denial of service (Billion Laughs)
```xml
<?xml version="1.0"?>
<!DOCTYPE lolz [
  <!ENTITY lol "lol">
  <!ENTITY lol2 "&lol;&lol;&lol;&lol;&lol;">
  <!ENTITY lol3 "&lol2;&lol2;&lol2;&lol2;&lol2;">
]>
<root>&lol3;</root>
```

## Detection points
1. allXMLparse code
2. Whether external entities are disabled
3. Is it disabledDTDProcess
4. Whether user input is parsed directly

## safety practices
1. Disable external entities
2. DisableDTDProcess
3. UseJSONinstead ofXML
4. Input validation

## Fix example

### Python
```python
# safe - lxmlDisable entity
from lxml import etree
parser = etree.XMLParser(
    resolve_entities=False,
    no_network=True,
    dtd_validation=False,
    load_dtd=False
)
doc = etree.parse(user_xml, parser)

# safe - defusedxml
import defusedxml.ElementTree as ET
doc = ET.parse(user_xml)
```

### Java
```java
// safe - Disable external entities
DocumentBuilderFactory dbf = DocumentBuilderFactory.newInstance();
dbf.setFeature("http://apache.org/xml/features/disallow-doctype-decl", true);
dbf.setFeature("http://xml.org/sax/features/external-general-entities", false);
dbf.setFeature("http://xml.org/sax/features/external-parameter-entities", false);
```
""",
)
