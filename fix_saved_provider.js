const fs = require('fs');
const path = './bluewhale-ui/src/app/page.tsx';

let code = fs.readFileSync(path, 'utf8');

// Add state
code = code.replace(
    "const [provider, setProvider] = useState('gemini');",
    "const [provider, setProvider] = useState('gemini');\n  const [savedProvider, setSavedProvider] = useState('gemini');"
);

// Update getConfig to set it
code = code.replace(
    "setProvider(data.llmConfig.llmProvider || 'gemini');",
    "setProvider(data.llmConfig.llmProvider || 'gemini');\n        setSavedProvider(data.llmConfig.llmProvider || 'gemini');"
);

// Update save config to set it
code = code.replace(
    "setConfigSuccess(true);",
    "setConfigSuccess(true);\n      setSavedProvider(provider);"
);

// Add the banner above Start Analysis
code = code.replace(
    "<Button type=\"submit\"",
    "<p className=\"text-xs text-muted-foreground text-center mb-4\">\n              Using active LLM provider: <span className=\"text-[#00d4ff] uppercase font-bold\">{savedProvider}</span>\n              {provider !== savedProvider && <span className=\"text-[#ffaa00] ml-2\">(Unsaved changes in configuration tab)</span>}\n            </p>\n            <Button type=\"submit\""
);

fs.writeFileSync(path, code);
console.log("Saved provider ui added!");
