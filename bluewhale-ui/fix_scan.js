const fs = require('fs');
let code = fs.readFileSync('src/app/scan/[taskId]/page.tsx', 'utf8');

code = code.replace(
    '<Shield className="w-5 h-5 text-[#00d4ff]"/>',
    '<Shield className="w-5 h-5 text-[#00d4ff] animate-pulse"/>'
);

code = code.replace(
    'className="h-3 bg-[#1e1e2e]"',
    'className="h-2 bg-[#1e1e2e]"'
);

code = code.replace(
    "} files</span>",
    "}</span>"
);

code = code.replace(
    '<p className="text-xs text-[#8892a4]">{task?.status === \'running\' ? \'Analyzing code...\' : task?.status || \'Initializing...\'}</p>',
    '<p className="text-xs text-[#8892a4]">{task?.status === \'running\' ? `Analyzing file ${task?.scanned_files || 0} of ${task?.total_files || \'?\'}...` : task?.status || \'Initializing...\'}</p>'
);

fs.writeFileSync('src/app/scan/[taskId]/page.tsx', code);
