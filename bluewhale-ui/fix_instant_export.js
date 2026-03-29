const fs = require('fs');
let file = fs.readFileSync('src/app/results/instant/page.tsx', 'utf8');

if (!file.includes('downloadHTMLReport')) {
  file = file.replace(
    'import { Badge } from \'@/components/ui/badge\';',
    'import { Badge } from \'@/components/ui/badge\';\nimport { downloadHTMLReport } from \'@/lib/export\';\nimport { Download } from \'lucide-react\';'
  );
  
  file = file.replace(
    '<Button onClick={() => router.push(\'/\')} variant="outline" className="border-border bg-card hover:bg-muted text-foreground font-semibold">\n          Run Another Scan\n        </Button>',
    '<div className="flex gap-3">\n          <Button variant="outline" onClick={() => downloadHTMLReport(\'Snippet Analysis\', score, issues, ((data.analysis_time || 0).toFixed(2)) + \'s\')} className="border-[#1e1e2e] bg-[#12121a] hover:bg-[#1e1e2e] text-slate-200">\n            <Download className="w-4 h-4 mr-2" /> Export HTML Report\n          </Button>\n          <Button onClick={() => router.push(\'/\')} variant="outline" className="border-border bg-card hover:bg-muted text-foreground font-semibold">\n            Run Another Scan\n          </Button>\n        </div>'
  );
  
  fs.writeFileSync('src/app/results/instant/page.tsx', file);
}
