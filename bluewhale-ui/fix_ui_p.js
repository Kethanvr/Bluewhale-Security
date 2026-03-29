const fs = require('fs');
let code = fs.readFileSync('src/app/page.tsx', 'utf8');

code = code.replace(/<p className="text-xs text-muted-foreground text-center mb-4">\s*Using active LLM provider[\s\S]*?<\/p>\s*<p className="text-xs text-muted-foreground text-center mb-4">\s*\{provider !== savedProvider[\s\S]*?<\/p>/, `<p className="text-xs text-muted-foreground text-center mb-4">
              Using active LLM provider: <span className="text-[#00d4ff] uppercase font-bold">{savedProvider}</span>
              {provider !== savedProvider && <span className="text-[#ffaa00] ml-2">(Unsaved changes in configuration tab)</span>}
            </p>`);

fs.writeFileSync('src/app/page.tsx', code);
