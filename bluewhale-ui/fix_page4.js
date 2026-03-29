const fs = require('fs');

const path = '/home/kethanvr/Documents/Main-Projects/bluewhale/bluewhale-ui/src/app/page.tsx';
let data = fs.readFileSync(path, 'utf-8');

data = data.replaceAll("text-[#ff2222]", "text-red-600");
data = data.replaceAll("text-[#00ff88]", "text-green-600");

fs.writeFileSync(path, data);
