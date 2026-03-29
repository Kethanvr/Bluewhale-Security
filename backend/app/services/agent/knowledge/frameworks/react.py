"""
React Correct verification
"""

from ..base import KnowledgeDocument, KnowledgeCategory


REACT_SECURITY = KnowledgeDocument(
    id="framework_react",
    title="React Security",
    category=KnowledgeCategory.FRAMEWORK,
    tags=["react", "javascript", "frontend", "jsx"],
    content="""
React Default pairXSSThere is good protection, but there are still some safety issues that need attention.

## security features
1. JSXauto-escaping
2. virtualDOMquarantine

## Common vulnerability patterns

### dangerouslySetInnerHTML
```jsx
// danger - Direct renderingHTML
function Comment({ content }) {
    return <div dangerouslySetInnerHTML={{ __html: content }} />;
}

// safe - UseDOMPurify
import DOMPurify from 'dompurify';
function Comment({ content }) {
    return <div dangerouslySetInnerHTML={{ 
        __html: DOMPurify.sanitize(content) 
    }} />;
}
```

### href/srcInject
```jsx
// danger - javascript:Agreement
function Link({ url }) {
    return <a href={url}>Click</a>;
    // attack: url = "javascript:alert('XSS')"
}

// safe - Verification protocol
function Link({ url }) {
    const safeUrl = url.startsWith('http') ? url : '#';
    return <a href={safeUrl}>Click</a>;
}
```

### evalandFunction
```jsx
// danger
function Calculator({ expression }) {
    const result = eval(expression);  // RCErisk
    return <div>{result}</div>;
}

// safe - Use a safe expression parser
import { evaluate } from 'mathjs';
function Calculator({ expression }) {
    const result = evaluate(expression);
    return <div>{result}</div>;
}
```

### Server-side rendering(SSR) XSS
```jsx
// danger - Next.jsin
export async function getServerSideProps({ query }) {
    return {
        props: {
            search: query.q  // unescaped
        }
    };
}

// in page
function Page({ search }) {
    return <script dangerouslySetInnerHTML={{
        __html: `window.search = "${search}"`  // XSS!
    }} />;
}

// safe - UseJSONserialization
function Page({ search }) {
    return <script dangerouslySetInnerHTML={{
        __html: `window.search = ${JSON.stringify(search)}`
    }} />;
}
```

### Sensitive data exposed
```jsx
// danger - Store sensitive data on the front end
localStorage.setItem('token', apiToken);
localStorage.setItem('user', JSON.stringify(userData));

// danger - Store sensitive information in state
const [creditCard, setCreditCard] = useState(cardNumber);

// safe - UseHttpOnly Cookiestoragetoken
// Sensitive data is only fetched from the backend when needed
```

### Rely on safety
```jsx
// danger - Using vulnerable packages
import serialize from 'serialize-javascript';
// Some versions haveXSSloopholes

// safe - regular audit
// npm audit
// yarn audit
```

### Environment variables leaked
```jsx
// danger - Expose server secret
// .env
REACT_APP_API_KEY=secret_key  // Will be packaged to the front end!

// safe - Sensitive keys are only used on the server side
// The frontend only uses public configuration
```

## Security Best Practices
1. avoid usingdangerouslySetInnerHTML
2. Verify allURLAgreement
3. Don't store sensitive data on the front end
4. UseContent Security Policy
5. Update dependencies regularly
6. UseTypeScriptEnhanced type safety
""",
)
