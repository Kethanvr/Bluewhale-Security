const fs = require('fs');

const path = '/home/kethanvr/Documents/Main-Projects/bluewhale/bluewhale-ui/src/app/page.tsx';
let data = fs.readFileSync(path, 'utf-8');

// Fixing the remaining raw hexes causing it to fail to transition colors.
data = data.replaceAll("text-[#00d4ff]", "text-primary");
data = data.replaceAll("text-[#8892a4]", "text-muted-foreground");
data = data.replaceAll("bg-[#00d4ff]/10", "bg-primary/10");

// Adjusting the border class logic for remaining hardcoded strings
data = data.replaceAll("bg-muted border border-[#3a3f58] hover:bg-[#2a2f44]", "bg-muted border border-border hover:bg-muted/80");

// The scan statuses at the bottom
data = data.replaceAll("bg-[#00ff88]/10 text-[#00ff88]", "bg-green-100 text-green-700");
data = data.replaceAll("bg-[#ff2222]/10 text-[#ff2222]", "bg-red-100 text-red-700");

// Header elements that are still static
data = data.replaceAll("text-[#8892a4]", "text-muted-foreground");
data = data.replaceAll("border-[#3a3f58]", "border-border");

fs.writeFileSync(path, data);
console.log('Fixed straggling hardcoded hex colors');
