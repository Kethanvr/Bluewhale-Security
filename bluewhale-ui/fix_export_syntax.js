const fs = require('fs');
let file = fs.readFileSync('src/lib/export.ts', 'utf8');

file = file.replace(/\\\`<p class="fix"[^>]*>.*<\\/p>\\\`/g, '`<p class="fix"><strong>→ Fix:</strong> ${issue.fix_suggestion}</p>`');
file = file.replace(/\\\`<p class="vibe"[^>]*>.*<\\/p>\\\`/g, '`<p class="vibe">🤖 Classic Vibe Coding Pattern</p>`');
file = file.replace(/\\\`<div class="impact"[^>]*>.*<\\/div>\\\`/g, '`<div class="impact"><strong>Impact:</strong> <br/>${issue.impact}</div>`');
file = file.replace(/\\\`<div class="remediation"[^>]*>.*<\\/div>\\\`/g, '`<div class="remediation"><strong>Remediation:</strong> <br/>${issue.remediation}</div>`');

fs.writeFileSync('src/lib/export.ts', file);
