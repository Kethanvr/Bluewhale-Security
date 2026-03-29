const fs = require('fs');
let code = fs.readFileSync('src/components/layout/Sidebar.tsx', 'utf8');

code = code.replace(
    '<p className="flex items-center gap-1 mb-2"><Shield size={12}/> Enterprise-grade security</p>',
    '<p className="flex items-center gap-1 mb-2 whitespace-normal break-words leading-tight"><Shield size={12} className="shrink-0"/> <span>Enterprise-grade security</span></p>'
);

fs.writeFileSync('src/components/layout/Sidebar.tsx', code);
