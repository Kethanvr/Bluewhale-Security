const fs = require('fs');
let code = fs.readFileSync('src/components/layout/Sidebar.tsx', 'utf8');

code = code.replace(
  '<h1 className="text-2xl font-bold font-syne text-primary">BlueWhale</h1>',
  `<div className="flex flex-col">
          <h1 className="text-2xl font-bold font-syne text-primary leading-none">BlueWhale</h1>
          <span className="text-[10px] font-bold text-primary/70 tracking-[0.2em] uppercase mt-1">Security</span>
        </div>`
);

fs.writeFileSync('src/components/layout/Sidebar.tsx', code);
