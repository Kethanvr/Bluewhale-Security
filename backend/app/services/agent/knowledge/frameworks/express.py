"""
Express.js Correct verification
"""

from ..base import KnowledgeDocument, KnowledgeCategory


EXPRESS_SECURITY = KnowledgeDocument(
    id="framework_express",
    title="Express.js Security",
    category=KnowledgeCategory.FRAMEWORK,
    tags=["express", "nodejs", "javascript", "api"],
    content="""
Express.js YesNode.jsmost popularWebFramework, there are various security issues that need to be paid attention to.

## Common vulnerability patterns

### NoSQLInject
```javascript
// danger - MongoDBquery injection
app.post('/login', async (req, res) => {
    const user = await User.findOne({
        username: req.body.username,
        password: req.body.password
    });
    // attack: {"username": {"$ne": ""}, "password": {"$ne": ""}}
});

// safe - Type verification
app.post('/login', async (req, res) => {
    const { username, password } = req.body;
    if (typeof username !== 'string' || typeof password !== 'string') {
        return res.status(400).json({ error: 'Invalid input' });
    }
    const user = await User.findOne({ username, password });
});
```

### Prototype contamination
```javascript
// danger - Merge user input
const merge = require('lodash.merge');
app.post('/config', (req, res) => {
    merge(config, req.body);
    // attack: {"__proto__": {"isAdmin": true}}
});

// safe - UseObject.assignor whitelist
app.post('/config', (req, res) => {
    const allowed = ['theme', 'language'];
    allowed.forEach(key => {
        if (req.body[key]) config[key] = req.body[key];
    });
});
```

### command injection
```javascript
// danger
const { exec } = require('child_process');
app.get('/ping', (req, res) => {
    exec(`ping ${req.query.host}`, (err, stdout) => {
        res.send(stdout);
    });
});

// safe - UseexecFileand parameter array
const { execFile } = require('child_process');
app.get('/ping', (req, res) => {
    execFile('ping', ['-c', '4', req.query.host], (err, stdout) => {
        res.send(stdout);
    });
});
```

### XSS
```javascript
// danger - Directly output user input
app.get('/search', (req, res) => {
    res.send(`<h1>Results for: ${req.query.q}</h1>`);
});

// safe - Use a template engine or escape
const escape = require('escape-html');
app.get('/search', (req, res) => {
    res.send(`<h1>Results for: ${escape(req.query.q)}</h1>`);
});
```

### path traversal
```javascript
// danger
app.get('/files/:name', (req, res) => {
    res.sendFile(`/uploads/${req.params.name}`);
});

// safe - Verify path
const path = require('path');
app.get('/files/:name', (req, res) => {
    const safePath = path.join('/uploads', req.params.name);
    if (!safePath.startsWith('/uploads/')) {
        return res.status(400).send('Invalid path');
    }
    res.sendFile(safePath);
});
```

### unsafe dependencies
```javascript
// danger - Using vulnerable packages
const serialize = require('node-serialize');
const obj = serialize.unserialize(userInput);  // RCE!

// safe - UseJSON
const obj = JSON.parse(userInput);
```

## security middleware
```javascript
const helmet = require('helmet');
const rateLimit = require('express-rate-limit');

// safety head
app.use(helmet());

// rate limit
app.use(rateLimit({
    windowMs: 15 * 60 * 1000,
    max: 100
}));

// CORS
const cors = require('cors');
app.use(cors({
    origin: 'https://example.com',
    credentials: true
}));
```

## Safety Checklist
1. UsehelmetSet security header
2. Implement rate limiting
3. Validate all user input types
4. Use parameterized queries
5. Update dependencies regularly (npm audit)
6. Don't expose stack information in errors
""",
)
