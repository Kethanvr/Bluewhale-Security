const fs = require('fs');

const path = '/home/kethanvr/Documents/Main-Projects/bluewhale/bluewhale-ui/src/app/page.tsx';
let data = fs.readFileSync(path, 'utf-8');

// Replacements for hardcoded colors
data = data.replaceAll("bg-[#00d4ff]", "bg-primary");
data = data.replaceAll("text-[#00d4ff]", "text-primary");
data = data.replaceAll("border-[#00d4ff]/30", "border-primary/30");
data = data.replaceAll("hover:bg-[#00b3d6]", "hover:bg-primary/90");
data = data.replaceAll("text-[#8892a4]", "text-muted-foreground");
data = data.replaceAll("bg-[#12121a]", "bg-card text-card-foreground");
data = data.replaceAll("border-[#1e1e2e]", "border-border");
data = data.replaceAll("bg-[#1e1e2e]", "bg-muted");
data = data.replaceAll("bg-[#0a0a0f]", "bg-background");
data = data.replaceAll("text-white", "text-foreground");
data = data.replaceAll("text-black", "text-primary-foreground");

// Import updates: Add Eye, EyeOff to lucide-react
data = data.replace(
  "import { GitBranch, Upload, Code2, Play, Settings } from 'lucide-react';",
  "import { GitBranch, Upload, Code2, Play, Settings, Eye, EyeOff, FileText } from 'lucide-react';"
);

fs.writeFileSync(path, data);
console.log('Hex replaced in page.tsx');
