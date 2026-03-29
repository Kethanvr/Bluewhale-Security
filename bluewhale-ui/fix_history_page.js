const fs = require('fs');
let file = fs.readFileSync('src/app/history/page.tsx', 'utf8');
file = file.replace(/\\`\/results\/\\\${task\.id}\\`/g, '`/results/${task.id}`');
fs.writeFileSync('src/app/history/page.tsx', file);
