export function downloadHTMLReport(projectName: string, score: number, issues: any[], duration: string) {
  const date = new Date().toLocaleString();
  
  const issuesHtml = issues.map(issue => {
    let extra = '';
    if (issue.fix_suggestion) extra += `<p class="fix"><strong>→ Fix:</strong> ${issue.fix_suggestion}</p>`;
    if (issue.vibe_pattern) extra += `<p class="vibe">🤖 Classic Vibe Coding Pattern</p>`;
    if (issue.impact) extra += `<div class="impact"><strong>Impact:</strong> <br/>${issue.impact}</div>`;
    if (issue.remediation) extra += `<div class="remediation"><strong>Remediation:</strong> <br/>${issue.remediation}</div>`;

    return `
    <div class="card">
      <div class="badge ${issue.severity || 'LOW'}">${issue.severity || 'LOW'}</div>
      <h3>${issue.title || issue.category || 'Issue'}</h3>
      <div class="mono">${issue.file_path || 'snippet'}${issue.line_number ? ':' + issue.line_number : ''}</div>
      <p>${issue.description || ''}</p>
      ${extra}
    </div>
    `;
  }).join('');

  const html = `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>BlueWhale Security Report - ${projectName}</title>
  <style>
    :root {
      --bg: #0a0a0f;
      --card: #12121a;
      --text: #e2e8f0;
      --muted: #8892a4;
      --primary: #00d4ff;
      --border: #1e1e2e;
    }
    body {
      font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
      background-color: var(--bg);
      color: var(--text);
      line-height: 1.6;
      margin: 0;
      padding: 0;
    }
    .container {
      max-width: 900px;
      margin: 0 auto;
      padding: 40px 20px;
    }
    header {
      border-bottom: 1px solid var(--border);
      padding-bottom: 20px;
      margin-bottom: 40px;
    }
    .brand {
      color: var(--primary);
      font-size: 28px;
      font-weight: 800;
      display: flex;
      align-items: center;
      gap: 12px;
      margin: 0;
    }
    .brand-sub {
      font-size: 11px;
      letter-spacing: 0.2em;
      text-transform: uppercase;
      color: var(--primary);
      opacity: 0.7;
      display: block;
      margin-top: -4px;
    }
    .hero {
      display: flex;
      justify-content: space-between;
      align-items: flex-end;
    }
    .meta { color: var(--muted); font-size: 14px; margin-top: 10px; }
    
    .stats {
      display: grid;
      grid-template-columns: repeat(4, 1fr);
      gap: 20px;
      margin-bottom: 40px;
    }
    .stat-card {
      background: var(--card);
      border: 1px solid var(--border);
      padding: 20px;
      border-radius: 8px;
      text-align: center;
    }
    .stat-value {
      font-size: 32px;
      font-weight: 900;
      margin: 10px 0;
    }
    .stat-label {
      color: var(--muted);
      font-size: 12px;
      text-transform: uppercase;
      letter-spacing: 1px;
      font-weight: 600;
    }
    
    /* Colors */
    .CRITICAL { color: #ef4444; border-color: rgba(239,68,68,0.3); background: rgba(239,68,68,0.1); }
    .HIGH { color: #f97316; border-color: rgba(249,115,22,0.3); background: rgba(249,115,22,0.1); }
    .MEDIUM { color: #eab308; border-color: rgba(234,179,8,0.3); background: rgba(234,179,8,0.1); }
    .LOW { color: #3b82f6; border-color: rgba(59,130,246,0.3); background: rgba(59,130,246,0.1); }
    .score-value {
      color: ${score >= 71 ? '#22c55e' : score >= 41 ? '#f97316' : '#ef4444'};
    }

    h2 { color: var(--primary); margin-bottom: 24px; font-size: 22px; }
    
    .card {
      background: var(--card);
      border: 1px solid var(--border);
      padding: 24px;
      border-radius: 8px;
      margin-bottom: 16px;
    }
    .badge {
      display: inline-block;
      padding: 4px 10px;
      border-radius: 50px;
      font-size: 11px;
      font-weight: 700;
      border: 1px solid;
      margin-bottom: 12px;
    }
    .card h3 { margin: 0 0 8px 0; font-size: 18px; color: #fff; }
    .mono { font-family: monospace; color: var(--muted); font-size: 13px; margin-bottom: 16px; }
    .card p { margin: 0 0 16px 0; font-size: 14px; color: #cbd5e1; }
    
    .fix { color: #22c55e !important; }
    .vibe { color: #a855f7 !important; border: 1px solid rgba(168,85,247,0.3); padding: 6px 12px; border-radius: 4px; display: inline-block; margin-bottom:16px;}
    
    .remediation, .impact {
      background: rgba(255,255,255,0.03);
      border: 1px solid var(--border);
      padding: 12px;
      border-radius: 6px;
      font-size: 13px;
      margin-top: 12px;
    }
    .remediation strong { color: var(--primary); text-transform: uppercase; font-size: 11px; letter-spacing: 1px; }
    .impact strong { color: var(--primary); text-transform: uppercase; font-size: 11px; letter-spacing: 1px; }
    
  </style>
</head>
<body>
  <div class="container">
    <header class="hero">
      <div>
        <div class="brand">🐋 <div>BlueWhale<span class="brand-sub">Security</span></div></div>
        <div class="meta">
          <strong>Project:</strong> ${projectName} <br/>
          <strong>Date:</strong> ${date} <br/>
          <strong>Duration:</strong> ${duration}
        </div>
      </div>
    </header>

    <div class="stats">
      <div class="stat-card">
        <div class="stat-label">Security Score</div>
        <div class="stat-value score-value">${score}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Critical</div>
        <div class="stat-value CRITICAL">${issues.filter(i => (i.severity||'') === 'CRITICAL').length}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">High</div>
        <div class="stat-value HIGH">${issues.filter(i => (i.severity||'') === 'HIGH').length}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Total Issues</div>
        <div class="stat-value" style="color:white">${issues.length}</div>
      </div>
    </div>

    <h2>Identified Vulnerabilities</h2>
    
    ${issues.length === 0 ? '<p>No vulnerabilities found. Code is secure!</p>' : issuesHtml}
    
  </div>
</body>
</html>`;

  const blob = new Blob([html], { type: 'text/html' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `BlueWhale_Report_${projectName.replace(/[^a-z0-9]/gi, '_')}.html`;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}
