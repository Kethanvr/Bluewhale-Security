"""
Flask Correct verification
"""

from ..base import KnowledgeDocument, KnowledgeCategory


FLASK_SECURITY = KnowledgeDocument(
    id="framework_flask",
    title="Flask Security",
    category=KnowledgeCategory.FRAMEWORK,
    tags=["flask", "python", "web", "jinja2"],
    content="""
Flask It is a lightweight framework, and its security depends largely on the developer's implementation.

## Common vulnerability patterns

### template injection (SSTI)
```python
# danger - User input as template
from flask import render_template_string
@app.route('/hello')
def hello():
    name = request.args.get('name')
    return render_template_string(f'Hello {name}!')
    # attack: ?name={{config}}

# safe - Use parameters
@app.route('/hello')
def hello():
    name = request.args.get('name')
    return render_template_string('Hello {{ name }}!', name=name)
```

### XSS
```python
# danger - Disable escaping
from markupsafe import Markup
return Markup(user_input)

# in template
{{ user_input|safe }}

# safe - Default escape
return render_template('page.html', content=user_input)
```

### SQLInject
```python
# danger - String concatenation
@app.route('/user/<name>')
def get_user(name):
    cursor.execute(f"SELECT * FROM users WHERE name = '{name}'")

# safe - parameterization
@app.route('/user/<name>')
def get_user(name):
    cursor.execute("SELECT * FROM users WHERE name = ?", (name,))
```

### session security
```python
# danger - weak key
app.secret_key = 'dev'

# danger - hardcoded key
app.secret_key = 'super-secret-key-12345'

# safe
app.secret_key = os.environ.get('FLASK_SECRET_KEY')
```

### File upload
```python
# danger - Do not verify file
@app.route('/upload', methods=['POST'])
def upload():
    file = request.files['file']
    file.save(f'/uploads/{file.filename}')

# safe - Authentication and secure filenames
from werkzeug.utils import secure_filename
ALLOWED_EXTENSIONS = {'png', 'jpg', 'pdf'}

def allowed_file(filename):
    return '.' in filename and \\
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

@app.route('/upload', methods=['POST'])
def upload():
    file = request.files['file']
    if file and allowed_file(file.filename):
        filename = secure_filename(file.filename)
        file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
```

### open redirect
```python
# danger - Unvalidated redirect
@app.route('/redirect')
def redirect_url():
    url = request.args.get('url')
    return redirect(url)

# safe - VerifyURL
from urllib.parse import urlparse

@app.route('/redirect')
def redirect_url():
    url = request.args.get('url', '/')
    # Add tool call information
    parsed = urlparse(url)
    if parsed.netloc and parsed.netloc != request.host:
        return redirect('/')
    return redirect(url)
```

### Debugmode
```python
# danger - Start production environmentdebug
if __name__ == '__main__':
    app.run(debug=True)  # may causeRCE

# safe
if __name__ == '__main__':
    app.run(debug=os.environ.get('FLASK_DEBUG', 'False') == 'True')
```

## Security configuration
```python
app.config.update(
    SECRET_KEY=os.environ.get('SECRET_KEY'),
    SESSION_COOKIE_SECURE=True,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE='Lax',
)
```
""",
)
