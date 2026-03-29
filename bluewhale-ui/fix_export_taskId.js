const fs = require('fs');
let file = fs.readFileSync('src/app/results/[taskId]/page.tsx', 'utf8');

file = file.replace(
  'import { getTask } from "@/lib/api";',
  'import { getTask } from "@/lib/api";\nimport { downloadHTMLReport } from "@/lib/export";'
);

file = file.replace(
  '<Button variant="outline" className="border-[#1e1e2e] bg-[#12121a] hover:bg-[#1e1e2e] text-slate-200">',
  '<Button variant="outline" onClick={() => downloadHTMLReport(projectName, score, issues, durationStr + "s")} className="border-[#1e1e2e] bg-[#12121a] hover:bg-[#1e1e2e] text-slate-200">'
);

file = file.replace(
  '<Download className="w-4 h-4 mr-2" /> Export JSON',
  '<Download className="w-4 h-4 mr-2" /> Export HTML Report'
);

fs.writeFileSync('src/app/results/[taskId]/page.tsx', file);
