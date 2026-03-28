"""
XSS (cross-site scripting) Vulnerability knowledge
"""

from ..base import KnowledgeDocument, KnowledgeCategory


XSS_REFLECTED = KnowledgeDocument(
    id="vuln_xss_reflected",
    title="Reflected XSS",
    category=KnowledgeCategory.VULNERABILITY,
    tags=["xss", "reflected", "javascript", "html", "injection"],
    severity="high",
    cwe_ids=["CWE-79"],
    owasp_ids=["A03:2021"],
    content="""
ReflectiveXSS:The malicious script comes from the currentHTTPrequest, the server reflects user input directly into the response.

## danger mode

### Python/Flask
```python
# danger - Return user input directly
@app.route('/search')
def search():
    query = request.args.get('q')
    return f"<h1>Search results: {query}</h1>"

# danger - Disable auto-escaping
return render_template_string(user_input)
return Markup(user_input)
```

### JavaScript/Express
```javascript
// danger
res.send(`<h1>Hello ${req.query.name}</h1>`);
res.write(req.body.content);
```

### PHP
```php
// danger
echo "Hello " . $_GET['name'];
print($_POST['content']);
```

## Attack payload
```html
<script>alert('XSS')</script>
<img src=x onerror=alert('XSS')>
<svg onload=alert('XSS')>
javascript:alert('XSS')
<body onload=alert('XSS')>
```

## safety practices
1. Output encoding/HTMLescape
2. Automatic escaping using template engines
3. Content-TypeSet up correctly
4. UseCSPhead

## Fix example
```python
# safe - Useescape
from markupsafe import escape
return f"<h1>Search results: {escape(query)}</h1>"

# safe - Use templates (auto-escaping)
return render_template('search.html', query=query)
```
""",
)


XSS_STORED = KnowledgeDocument(
    id="vuln_xss_stored",
    title="Stored XSS",
    category=KnowledgeCategory.VULNERABILITY,
    tags=["xss", "stored", "persistent", "javascript", "database"],
    severity="high",
    cwe_ids=["CWE-79"],
    owasp_ids=["A03:2021"],
    content="""
storage typeXSS: Malicious scripts are stored on the server (database, files, etc.) and executed when other users access it.

## dangerous scene
- User comments/message board
- User profile
- forum post
- file name/Description
- must have been completed

## danger mode
```python
# danger - Store unfiltered user input
comment = request.form['comment']
db.save_comment(comment)  # storage

# danger - Show unescaped content
comments = db.get_comments()
return render_template_string(f"<div>{comments}</div>")
```

## Detection points
1. Track the flow of user input into the database
2. Check output processing after reading from database
3. Pay attention to the processing of rich text editor
4. Check the data display in the management background

## safety practices
1. Filter on input/Escape when storing
2. Always escape on output
3. Use whitelistHTMLTags (if rich text is required)
4. UseDOMPurifyWait for the library to be cleanedHTML

## Fix example
```python
# safe - Usebleachclean upHTML
import bleach
clean_comment = bleach.clean(comment, tags=['p', 'b', 'i'])
db.save_comment(clean_comment)
```
""",
)


XSS_DOM = KnowledgeDocument(
    id="vuln_xss_dom",
    title="DOM-based XSS",
    category=KnowledgeCategory.VULNERABILITY,
    tags=["xss", "dom", "javascript", "client-side"],
    severity="high",
    cwe_ids=["CWE-79"],
    owasp_ids=["A03:2021"],
    content="""
DOMtypeXSS: The vulnerability exists on the client sideJavaScriptCode, by modificationDOMenvironment to execute malicious scripts.

## Danger source (Sources)
```javascript
// URLRelated
location.href
location.search
location.hash
document.URL
document.referrer

// Storage related
localStorage.getItem()
sessionStorage.getItem()

// News related
window.postMessage
```

## risk sink (Sinks)
```javascript
// danger - HTMLInject
element.innerHTML = userInput;
element.outerHTML = userInput;
document.write(userInput);
document.writeln(userInput);

// danger - JavaScriptexecute
eval(userInput);
setTimeout(userInput, 1000);
setInterval(userInput, 1000);
new Function(userInput);

// danger - URLJump
location.href = userInput;
location.assign(userInput);
window.open(userInput);
```

## danger mode
```javascript
// danger - fromURLGet and use it directly
const name = new URLSearchParams(location.search).get('name');
document.getElementById('greeting').innerHTML = 'Hello ' + name;

// danger - hashInject
const hash = location.hash.substring(1);
document.getElementById('content').innerHTML = decodeURIComponent(hash);
```

## safety practices
1. UsetextContentinstead ofinnerHTML
2. safe to useDOM API
3. YesURLparameters to verify
4. UseDOMPurifyclean upHTML

## Fix example
```javascript
// safe - UsetextContent
element.textContent = userInput;

// safe - UseDOMPurify
element.innerHTML = DOMPurify.sanitize(userInput);

// safe - Create text node
element.appendChild(document.createTextNode(userInput));
```
""",
)
