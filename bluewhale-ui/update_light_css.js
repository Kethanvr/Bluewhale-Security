const fs = require('fs');

const path = '/home/kethanvr/Documents/Main-Projects/bluewhale/bluewhale-ui/src/app/globals.css';
let data = fs.readFileSync(path, 'utf-8');

// I need to override the hardcoded dark colors at the bottom that are forcefully taking over the global scope.
const themeBlock = `@theme {
  --color-primary: #00d4ff;
  --color-primary-foreground: #000000;
  --color-success: #00ff88;
  --color-error: #ff2222;
  --color-warning: #ffaa00;

  --color-background: #0a0a0f;
  --color-foreground: #ffffff;
  
  --color-muted: #1e1e2e;
  --color-muted-foreground: #8892a4;

  --color-card: #12121a;
  --color-card-foreground: #ffffff;

  --font-sans: var(--font-dm-sans);
  --font-mono: var(--font-dm-mono);
  --font-syne: var(--font-syne);
}`;

const newThemeBlock = `@theme {
  --color-primary: #005f73;
  --color-primary-foreground: #ffffff;
  --color-success: #008844;
  --color-error: #cc0000;
  --color-warning: #aa6600;

  --color-background: #ffffff;
  --color-foreground: #111111;
  
  --color-muted: #f1f5f9;
  --color-muted-foreground: #64748b;

  --color-card: #ffffff;
  --color-card-foreground: #111111;
  --color-border: #e2e8f0;

  --font-sans: var(--font-dm-sans);
  --font-mono: var(--font-dm-mono);
  --font-syne: var(--font-syne);
}`;

data = data.replace(themeBlock, newThemeBlock);

fs.writeFileSync(path, data);
console.log('Fixed css theme overrrides for light mode');
