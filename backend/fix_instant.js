const fs = require('fs');

const path = '/home/kethanvr/Documents/Main-Projects/bluewhale/bluewhale-ui/src/app/results/instant/page.tsx';
let data = fs.readFileSync(path, 'utf-8');

data = data.replace(/bg-\[#12121a\]/g, 'bg-card')
           .replace(/border-\[#1e1e2e\]/g, 'border-border')
           .replace(/text-slate-200/g, 'text-foreground')
           .replace(/text-\[#8892a4\]/g, 'text-muted-foreground')
           .replace(/text-\[#00d4ff\]/g, 'text-primary')
           .replace(/bg-\[#0a0a0f\]/g, 'bg-muted')
           .replace(/text-\[#00ff88\]/g, 'text-green-500')
           .replace(/bg-\[#ff2222\]/g, 'bg-red-500')
           .replace(/text-\[#ff2222\]/g, 'text-red-500')
           .replace(/bg-\[#ffaa00\]/g, 'bg-orange-500')
           .replace(/text-\[#ffaa00\]/g, 'text-orange-500')
           .replace(/bg-\[#00d4ff\]/g, 'bg-primary')
           .replace(/border-\[#00ff88\]/g, 'border-green-500');

// Fix old hex code references to match our theming exactly
fs.writeFileSync(path, data);
