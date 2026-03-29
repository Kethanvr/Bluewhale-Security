const fs = require('fs');
const content = fs.readFileSync('src/app/results/instant/page.tsx', 'utf8');
console.log(content.slice(0, 8000));
