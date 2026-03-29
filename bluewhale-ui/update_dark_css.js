const fs = require('fs');

const path = '/home/kethanvr/Documents/Main-Projects/bluewhale/bluewhale-ui/src/app/globals.css';
let data = fs.readFileSync(path, 'utf-8');

const themeBlockRegex = /@theme \{[^}]+\}/;

const newThemeBlock = `@theme {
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
  --color-border: #1e1e2e;

  --font-sans: var(--font-dm-sans);
  --font-mono: var(--font-dm-mono);
  --font-syne: var(--font-syne);
}`;

data = data.replace(themeBlockRegex, newThemeBlock);

fs.writeFileSync(path, data);
