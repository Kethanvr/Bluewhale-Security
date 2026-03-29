const fs = require('fs');
const path = './src/app/page.tsx';

let code = fs.readFileSync(path, 'utf8');

code = code.replace(
    "const [savedProvider, setSavedProvider] = useState('gemini');\n  const [savedProvider, setSavedProvider] = useState('gemini');",
    "const [savedProvider, setSavedProvider] = useState('gemini');"
);

fs.writeFileSync(path, code);
