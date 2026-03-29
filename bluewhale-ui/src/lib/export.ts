import {
  getBusinessRiskLabel,
  getConfidenceScore,
  getEvidenceStrength,
  getSafeExploitSimulation,
} from '@/lib/finding-intelligence';

function escapeHtml(value: string): string {
  return value
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function normalizeSeverity(value: unknown): 'CRITICAL' | 'HIGH' | 'MEDIUM' | 'LOW' | 'UNKNOWN' {
  const upper = String(value || '').toUpperCase();
  if (upper === 'CRITICAL' || upper === 'HIGH' || upper === 'MEDIUM' || upper === 'LOW') {
    return upper;
  }
  return 'UNKNOWN';
}

function dedupeIssues(issues: any[]) {
  const seen = new Set<string>();
  return issues
    .map((issue) => ({ ...issue, severity: normalizeSeverity(issue?.severity) }))
    .filter((issue) => {
      const key = [
        issue.severity,
        issue.title || issue.category || '',
        issue.file_path || '',
        issue.line_number ?? '',
        issue.description || '',
      ].join('|');
      if (seen.has(key)) return false;
      seen.add(key);
      return true;
    });
}

type CodeLine = {
  number: number;
  content: string;
  focus: boolean;
};

function getIssueCodeCanvasLines(issue: any, sourceCode?: string): CodeLine[] {
  const lineNumber = Number(issue?.line_number || 0);
  const hasSourceCode = typeof sourceCode === 'string' && sourceCode.trim().length > 0;

  if (hasSourceCode && lineNumber > 0) {
    const lines = sourceCode.split('\n');
    const safeLine = Math.max(1, Math.min(lineNumber, lines.length));
    const start = Math.max(1, safeLine - 5);
    const end = Math.min(lines.length, safeLine + 5);
    const view: CodeLine[] = [];

    for (let current = start; current <= end; current += 1) {
      view.push({
        number: current,
        content: lines[current - 1] ?? '',
        focus: current === safeLine,
      });
    }
    return view;
  }

  const snippet = String(issue?.code_snippet || '').trim();
  if (!snippet) {
    return [];
  }

  const snippetLines = snippet.split('\n');
  const inferredCenter = Math.max(1, Math.ceil(snippetLines.length / 2));
  const startLine = lineNumber > 0 ? Math.max(1, lineNumber - inferredCenter + 1) : 1;

  return snippetLines.map((content, index) => {
    const line = startLine + index;
    return {
      number: line,
      content,
      focus: lineNumber > 0 ? line === lineNumber : index + 1 === inferredCenter,
    };
  });
}

function buildBeforeAndPatch(issue: any, sourceCode?: string): { before: string; patch: string } {
  const lines = getIssueCodeCanvasLines(issue, sourceCode);
  const focusIndex = Math.max(0, lines.findIndex((line) => line.focus));
  const sample = lines.slice(Math.max(0, focusIndex - 1), Math.max(0, focusIndex - 1) + 3);
  const usable = sample.length > 0 ? sample : lines.slice(0, Math.min(3, lines.length));

  const before = usable.length
    ? usable.map((line) => `${String(line.number).padStart(4, ' ')} | ${line.content || ' '}`).join('\n')
    : '// source line unavailable';

  const focus = usable.find((line) => line.focus) || usable[0];
  const lineNo = focus?.number || Number(issue?.line_number || 1);
  const fixText = String(issue?.fix_suggestion || issue?.suggestion || issue?.remediation || '').trim();

  const patch = [
    `@@ -${lineNo},1 +${lineNo},2 @@`,
    `- ${focus?.content || '// vulnerable line'}`,
    `+ // fix: ${fixText || 'replace with validated, secure implementation'}`,
    '+ // secure implementation goes here',
  ].join('\n');

  return { before, patch };
}

function renderHtmlCodeCanvas(issue: any, sourceCode?: string): string {
  const lines = getIssueCodeCanvasLines(issue, sourceCode);
  const lineNumber = Number(issue?.line_number || 0);

  if (lines.length === 0) {
    return `
      <div class="code-canvas-empty">
        Source reference is unavailable for this finding.
      </div>
    `;
  }

  const rows = lines
    .map(
      (line) => `
      <div class="code-row ${line.focus ? 'focus' : ''}">
        <span class="code-line-no">${line.number}</span>
        <span class="code-line-content">${escapeHtml(line.content || ' ')}</span>
      </div>
    `
    )
    .join('');

  return `
    <div class="code-canvas-wrap">
      <div class="code-canvas-header">
        <span>Code Canvas</span>
        ${lineNumber > 0 ? `<span class="line-chip">Line ${lineNumber}</span>` : ''}
      </div>
      <div class="code-canvas">${rows}</div>
    </div>
  `;
}

export function downloadHTMLReport(projectName: string, score: number, issues: any[], duration: string, sourceCode?: string) {
  const date = new Date().toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' });
  const normalizedIssues = dedupeIssues(issues || []);
  const severityCounts = {
    critical: normalizedIssues.filter((i) => i.severity === 'CRITICAL').length,
    high: normalizedIssues.filter((i) => i.severity === 'HIGH').length,
    medium: normalizedIssues.filter((i) => i.severity === 'MEDIUM').length,
    low: normalizedIssues.filter((i) => i.severity === 'LOW').length,
  };
  
  const issuesHtml = normalizedIssues.map(issue => {
    const { before, patch } = buildBeforeAndPatch(issue, sourceCode);
    const confidenceScore = getConfidenceScore(issue);
    const evidenceStrength = getEvidenceStrength(issue);
    const businessRisk = getBusinessRiskLabel(issue);
    const simulationSteps = getSafeExploitSimulation(issue);
    let extra = '';
    const fixText = issue.fix_suggestion || issue.suggestion;
    if (fixText) extra += `<p class="fix"><strong>Recommended Modification:</strong> ${escapeHtml(String(fixText))}</p>`;
    if (issue.vibe_pattern) extra += `<p class="vibe">🤖 Classic Vibe Coding Pattern</p>`;
    if (issue.impact) extra += `<div class="impact"><strong>Impact:</strong> <br/>${escapeHtml(String(issue.impact))}</div>`;
    if (issue.remediation) extra += `<div class="remediation"><strong>Remediation:</strong> <br/>${escapeHtml(String(issue.remediation))}</div>`;

    return `
    <div class="card">
      <div class="badge ${escapeHtml(String(issue.severity || 'UNKNOWN'))}">${escapeHtml(String(issue.severity || 'UNKNOWN'))}</div>
      <h3>${escapeHtml(String(issue.title || issue.category || 'Issue'))}</h3>
      <div class="mono">${escapeHtml(String(issue.file_path || 'snippet'))}${issue.line_number ? ':' + escapeHtml(String(issue.line_number)) : ''}</div>
      ${renderHtmlCodeCanvas(issue, sourceCode)}
      <div class="diff-grid">
        <div class="diff-card before">
          <div class="diff-title">Before</div>
          <pre>${escapeHtml(before)}</pre>
        </div>
        <div class="diff-card patch">
          <div class="diff-title">Suggested Fix Patch</div>
          <pre>${escapeHtml(patch)}</pre>
        </div>
      </div>
      <div class="intel-grid">
        <div class="intel-card">
          <div class="intel-label">Confidence Score</div>
          <div class="intel-value">${confidenceScore}%</div>
        </div>
        <div class="intel-card">
          <div class="intel-label">Evidence Strength</div>
          <div class="intel-value">${escapeHtml(evidenceStrength)}</div>
        </div>
        <div class="intel-card risk">
          <div class="intel-label">Risk-to-Business</div>
          <div class="intel-value risk-text">${escapeHtml(businessRisk)}</div>
        </div>
      </div>
      <div class="simulation">
        <div class="simulation-title">Exploit Simulation Mode (Safe)</div>
        <ol>
          ${simulationSteps.map((step) => `<li>${escapeHtml(step)}</li>`).join('')}
        </ol>
      </div>
      <p>${escapeHtml(String(issue.description || ''))}</p>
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

    .code-canvas-wrap {
      border: 1px solid var(--border);
      border-radius: 10px;
      overflow: hidden;
      margin-bottom: 16px;
      background: #090b13;
    }
    .code-canvas-header {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
      padding: 10px 12px;
      border-bottom: 1px solid var(--border);
      font-size: 11px;
      letter-spacing: 0.15em;
      text-transform: uppercase;
      color: var(--muted);
      font-weight: 700;
    }
    .line-chip {
      border: 1px solid rgba(0, 212, 255, 0.3);
      color: var(--primary);
      border-radius: 999px;
      padding: 2px 8px;
      letter-spacing: 0;
      text-transform: none;
      font-size: 11px;
    }
    .code-canvas {
      max-height: 280px;
      overflow: auto;
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      font-size: 12px;
    }
    .code-row {
      display: grid;
      grid-template-columns: 64px 1fr;
      border-bottom: 1px solid #131320;
    }
    .code-row.focus {
      background: rgba(0, 212, 255, 0.1);
      box-shadow: inset 2px 0 0 #00d4ff;
    }
    .code-line-no {
      padding: 8px 10px;
      text-align: right;
      color: #64748b;
      user-select: none;
      border-right: 1px solid #131320;
    }
    .code-row.focus .code-line-no {
      color: #00d4ff;
    }
    .code-line-content {
      padding: 8px 10px;
      color: #c8d4e8;
      white-space: pre-wrap;
      word-break: break-word;
    }
    .code-row.focus .code-line-content {
      color: #e6f7ff;
    }
    .code-canvas-empty {
      border: 1px dashed var(--border);
      border-radius: 8px;
      padding: 12px;
      margin-bottom: 16px;
      color: var(--muted);
      font-size: 13px;
    }

    .diff-grid {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 12px;
      margin-bottom: 16px;
    }
    .diff-card {
      border-radius: 10px;
      overflow: hidden;
      border: 1px solid;
    }
    .diff-card.before {
      border-color: #2b3548;
      background: #0a0f17;
    }
    .diff-card.patch {
      border-color: #1f5a46;
      background: #07150f;
    }
    .diff-title {
      font-size: 10px;
      text-transform: uppercase;
      letter-spacing: 0.12em;
      font-weight: 700;
      padding: 8px 10px;
      border-bottom: 1px solid;
    }
    .diff-card.before .diff-title {
      color: #9aa7bc;
      border-color: #2b3548;
    }
    .diff-card.patch .diff-title {
      color: #78d2ae;
      border-color: #1f5a46;
    }
    .diff-grid pre {
      margin: 0;
      padding: 10px;
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      font-size: 11px;
      line-height: 1.5;
      white-space: pre-wrap;
      word-break: break-word;
    }

    @media (max-width: 700px) {
      .diff-grid {
        grid-template-columns: 1fr;
      }
    }

    .intel-grid {
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 10px;
      margin-bottom: 14px;
    }
    .intel-card {
      border: 1px solid #2b3550;
      border-radius: 8px;
      background: #11182a;
      padding: 10px;
    }
    .intel-card.risk {
      border-color: #4a3b5f;
      background: #1a1526;
    }
    .intel-label {
      font-size: 10px;
      text-transform: uppercase;
      letter-spacing: 0.12em;
      color: #9ab5ff;
      font-weight: 700;
      margin-bottom: 4px;
    }
    .intel-value {
      font-size: 17px;
      font-weight: 800;
      color: #e8f1ff;
    }
    .intel-value.risk-text {
      font-size: 13px;
      line-height: 1.4;
      color: #f0e6ff;
    }

    .simulation {
      margin-bottom: 14px;
      border: 1px solid #7a3f57;
      border-radius: 8px;
      background: #170f14;
      padding: 10px 12px;
    }
    .simulation-title {
      font-size: 10px;
      text-transform: uppercase;
      letter-spacing: 0.12em;
      color: #ff9cb0;
      font-weight: 800;
      margin-bottom: 8px;
    }
    .simulation ol {
      margin: 0;
      padding-left: 16px;
      color: #ffd6df;
      font-size: 12px;
    }
    .simulation li {
      margin-bottom: 4px;
    }

    @media (max-width: 900px) {
      .intel-grid {
        grid-template-columns: 1fr;
      }
    }
    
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
          <strong>Date (IST):</strong> ${date} <br/>
          <strong>Duration:</strong> ${duration}
        </div>
      </div>
    </header>

    <div class="stats">
      <div class="stat-card">
        <div class="stat-label">Safety Security Score</div>
        <div class="stat-value score-value">${score}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Critical</div>
        <div class="stat-value CRITICAL">${severityCounts.critical}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">High</div>
        <div class="stat-value HIGH">${severityCounts.high}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Total Issues</div>
        <div class="stat-value" style="color:white">${normalizedIssues.length}</div>
      </div>
    </div>

    <h2>Identified Vulnerabilities</h2>
    
    ${normalizedIssues.length === 0 ? '<p>No vulnerabilities found. Code is secure!</p>' : issuesHtml}
    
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

async function buildLogoImageDataUrl(): Promise<string> {
  const canvas = document.createElement('canvas');
  canvas.width = 420;
  canvas.height = 120;
  const ctx = canvas.getContext('2d');
  if (!ctx) {
    return '';
  }

  ctx.fillStyle = '#0a0a0f';
  ctx.fillRect(0, 0, canvas.width, canvas.height);

  ctx.fillStyle = '#00d4ff';
  ctx.font = '700 26px sans-serif';
  ctx.fillText('BlueWhale', 88, 52);
  ctx.font = '700 12px sans-serif';
  ctx.fillText('SECURITY', 92, 74);

  ctx.font = '700 48px serif';
  ctx.fillText('🐋', 24, 72);

  return canvas.toDataURL('image/png');
}

function addPageNumbers(doc: any) {
  const pages = doc.getNumberOfPages();
  for (let page = 1; page <= pages; page += 1) {
    doc.setPage(page);
    const width = doc.internal.pageSize.getWidth();
    const height = doc.internal.pageSize.getHeight();
    doc.setFont('helvetica', 'normal');
    doc.setFontSize(9);
    doc.setTextColor(130, 130, 130);
    doc.text(`Page ${page} of ${pages}`, width - 92, height - 20);
  }
}

export async function downloadPDFReport(projectName: string, score: number, issues: any[], duration: string, sourceCode?: string) {
  const { jsPDF } = await import('jspdf');
  const normalizedIssues = dedupeIssues(issues || []);

  const doc = new jsPDF({ unit: 'pt', format: 'a4' });
  const pageWidth = doc.internal.pageSize.getWidth();
  const pageHeight = doc.internal.pageSize.getHeight();
  const margin = 48;
  const contentWidth = pageWidth - margin * 2;
  const generatedAt = new Date().toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' });

  const severityCounts = {
    critical: normalizedIssues.filter(i => i.severity === 'CRITICAL').length,
    high: normalizedIssues.filter(i => i.severity === 'HIGH').length,
    medium: normalizedIssues.filter(i => i.severity === 'MEDIUM').length,
    low: normalizedIssues.filter(i => i.severity === 'LOW').length,
  };

  const writeWrapped = (text: string, y: number, fontSize = 11) => {
    doc.setFontSize(fontSize);
    const lines = doc.splitTextToSize(text, contentWidth);
    doc.text(lines, margin, y);
    return y + lines.length * (fontSize + 3);
  };

  const drawCodeCanvas = (issue: any, y: number) => {
    const lines = getIssueCodeCanvasLines(issue, sourceCode).slice(0, 12);
    if (lines.length === 0) {
      return y;
    }

    const rowHeight = 12;
    const headerHeight = 18;
    const blockHeight = headerHeight + lines.length * rowHeight + 10;

    if (y + blockHeight > 760) {
      doc.addPage();
      y = 56;
    }

    doc.setFillColor(14, 18, 28);
    doc.roundedRect(margin, y - 11, contentWidth, blockHeight, 6, 6, 'F');
    doc.setDrawColor(42, 56, 78);
    doc.roundedRect(margin, y - 11, contentWidth, blockHeight, 6, 6, 'S');

    doc.setFont('helvetica', 'bold');
    doc.setTextColor(128, 149, 176);
    doc.setFontSize(9);
    doc.text('CODE CANVAS', margin + 10, y + 2);
    if (Number(issue.line_number || 0) > 0) {
      doc.setTextColor(0, 212, 255);
      doc.text(`Line ${issue.line_number}`, pageWidth - margin - 54, y + 2);
    }

    let rowY = y + 16;
    for (const line of lines) {
      if (line.focus) {
        doc.setFillColor(20, 44, 68);
        doc.rect(margin + 6, rowY - 8, contentWidth - 12, rowHeight, 'F');
      }

      doc.setFont('courier', 'normal');
      doc.setFontSize(9);
      doc.setTextColor(line.focus ? 0 : 132, line.focus ? 212 : 146, line.focus ? 255 : 164);
      doc.text(String(line.number).padStart(4, ' '), margin + 10, rowY);

      const clipped = String(line.content || '').replace(/\t/g, '  ').slice(0, 94);
      doc.setTextColor(line.focus ? 227 : 196, line.focus ? 247 : 208, line.focus ? 255 : 229);
      doc.text(clipped || ' ', margin + 44, rowY);
      rowY += rowHeight;
    }

    return y + blockHeight + 10;
  };

  const drawDiffPanels = (issue: any, y: number) => {
    const { before, patch } = buildBeforeAndPatch(issue, sourceCode);
    const gap = 10;
    const panelWidth = (contentWidth - gap) / 2;
    const panelPadding = 8;
    const titleHeight = 15;

    doc.setFont('courier', 'normal');
    doc.setFontSize(8.5);
    const beforeLines = doc.splitTextToSize(before, panelWidth - panelPadding * 2);
    const patchLines = doc.splitTextToSize(patch, panelWidth - panelPadding * 2);

    const bodyHeight = Math.max(beforeLines.length, patchLines.length) * 10 + panelPadding * 2;
    const panelHeight = titleHeight + bodyHeight;

    if (y + panelHeight > 760) {
      doc.addPage();
      y = 56;
    }

    const leftX = margin;
    const rightX = margin + panelWidth + gap;

    doc.setFillColor(10, 15, 23);
    doc.setDrawColor(43, 53, 72);
    doc.roundedRect(leftX, y - 6, panelWidth, panelHeight, 5, 5, 'FD');
    doc.setFillColor(7, 21, 15);
    doc.setDrawColor(31, 90, 70);
    doc.roundedRect(rightX, y - 6, panelWidth, panelHeight, 5, 5, 'FD');

    doc.setFont('helvetica', 'bold');
    doc.setFontSize(8.5);
    doc.setTextColor(154, 167, 188);
    doc.text('BEFORE', leftX + panelPadding, y + 5);
    doc.setTextColor(120, 210, 174);
    doc.text('SUGGESTED FIX PATCH', rightX + panelPadding, y + 5);

    doc.setDrawColor(43, 53, 72);
    doc.line(leftX + panelPadding, y + 9, leftX + panelWidth - panelPadding, y + 9);
    doc.setDrawColor(31, 90, 70);
    doc.line(rightX + panelPadding, y + 9, rightX + panelWidth - panelPadding, y + 9);

    doc.setFont('courier', 'normal');
    doc.setFontSize(8.5);
    doc.setTextColor(212, 219, 232);
    doc.text(beforeLines, leftX + panelPadding, y + 21);
    doc.setTextColor(201, 242, 223);
    doc.text(patchLines, rightX + panelPadding, y + 21);

    return y + panelHeight + 8;
  };

  const drawFindingIntelligence = (issue: any, y: number) => {
    const confidence = getConfidenceScore(issue);
    const evidence = getEvidenceStrength(issue);
    const risk = getBusinessRiskLabel(issue);
    const simulation = getSafeExploitSimulation(issue);

    const panelHeight = 96;
    if (y + panelHeight > 760) {
      doc.addPage();
      y = 56;
    }

    doc.setFillColor(241, 246, 255);
    doc.setDrawColor(198, 215, 239);
    doc.roundedRect(margin, y - 6, contentWidth, panelHeight, 6, 6, 'FD');

    doc.setFont('helvetica', 'bold');
    doc.setFontSize(9);
    doc.setTextColor(71, 93, 122);
    doc.text('FINDING INTELLIGENCE', margin + 10, y + 7);

    doc.setFont('helvetica', 'normal');
    doc.setFontSize(10);
    doc.setTextColor(38, 57, 84);
    doc.text(`Confidence Score: ${confidence}%`, margin + 10, y + 24);
    doc.text(`Evidence Strength: ${evidence}`, margin + 10, y + 40);
    doc.text(`Risk-to-Business: ${risk}`, margin + 10, y + 56);

    doc.setFont('helvetica', 'bold');
    doc.setFontSize(8.5);
    doc.setTextColor(132, 59, 81);
    doc.text('SAFE EXPLOIT SIMULATION', margin + 10, y + 74);

    doc.setFont('helvetica', 'normal');
    doc.setTextColor(104, 44, 62);
    doc.setFontSize(8.5);
    let stepY = y + 88;
    for (let i = 0; i < simulation.length; i += 1) {
      const line = `${i + 1}. ${simulation[i]}`;
      const wrapped = doc.splitTextToSize(line, contentWidth - 20);
      doc.text(wrapped, margin + 10, stepY);
      stepY += wrapped.length * 10;
    }

    return Math.max(y + panelHeight + 8, stepY + 2);
  };

  // Cover page
  doc.setFillColor(244, 248, 255);
  doc.rect(0, 0, pageWidth, pageHeight, 'F');

  doc.setFillColor(231, 242, 255);
  doc.rect(0, 0, pageWidth, 120, 'F');

  doc.setDrawColor(0, 124, 176);
  doc.setLineWidth(3);
  doc.line(margin, 96, pageWidth - margin, 96);

  doc.setFillColor(224, 249, 255);
  doc.circle(pageWidth - 92, 74, 38, 'F');

  doc.setDrawColor(0, 212, 255);
  doc.setLineWidth(1.2);

  const logoData = await buildLogoImageDataUrl();
  if (logoData) {
    doc.addImage(logoData, 'PNG', margin, 28, 186, 54);
  }

  doc.setFont('helvetica', 'bold');
  doc.setTextColor(0, 96, 144);
  doc.setFontSize(32);
  doc.text('Security Assessment', margin, 174);

  doc.setFontSize(14);
  doc.setTextColor(79, 101, 128);
  doc.text('Branded Vulnerability Report', margin, 198);

  doc.setFont('helvetica', 'normal');
  doc.setFontSize(11.5);
  doc.setTextColor(66, 87, 114);
  const introLines = doc.splitTextToSize(
    'BlueWhale Security helps engineering teams detect, prioritize, and remediate security vulnerabilities with AI-assisted evidence, risk context, and fix guidance.',
    contentWidth
  );
  doc.text(introLines, margin, 220);

  doc.setFillColor(255, 255, 255);
  doc.roundedRect(margin, 248, contentWidth, 152, 10, 10, 'F');
  doc.setDrawColor(207, 223, 242);
  doc.roundedRect(margin, 248, contentWidth, 152, 10, 10, 'S');

  doc.setTextColor(41, 62, 89);
  doc.setFontSize(12);
  doc.text(`Project: ${projectName}`, margin + 16, 282);
  doc.text(`Generated (IST): ${generatedAt}`, margin + 16, 310);
  doc.text(`Duration: ${duration}`, margin + 16, 338);
  doc.text(`Safety Security Score: ${score}`, margin + 16, 366);

  doc.setFontSize(10.5);
  doc.setTextColor(84, 109, 139);
  doc.text('Slogan: Find vulnerabilities before they find you.', margin + 16, 390);

  doc.setTextColor(90, 114, 142);
  doc.setFontSize(10);
  doc.text('BlueWhale Security', margin, pageHeight - 34);

  doc.addPage();

  // Summary page
  let y = 56;
  if (logoData) {
    doc.addImage(logoData, 'PNG', margin, 18, 160, 46);
  }
  doc.setDrawColor(0, 212, 255);
  doc.setLineWidth(1.2);
  doc.line(margin, 74, pageWidth - margin, 74);

  doc.setFont('helvetica', 'bold');
  doc.setTextColor(8, 8, 8);
  doc.setFontSize(20);
  doc.text('Executive Summary', margin, y + 34);
  y += 56;

  doc.setFont('helvetica', 'normal');
  doc.setTextColor(60, 60, 60);
  y = writeWrapped(`Project: ${projectName}`, y, 11);
  y = writeWrapped(`Generated (IST): ${generatedAt}`, y, 11);
  y = writeWrapped(`Duration: ${duration}`, y, 11);

  y += 10;
  doc.setFont('helvetica', 'bold');
  doc.setTextColor(10, 10, 10);
  y = writeWrapped(`Safety Security Score: ${score}`, y, 13);
  doc.setFont('helvetica', 'normal');
  y = writeWrapped(
    `Severity Totals  |  Critical: ${severityCounts.critical}  High: ${severityCounts.high}  Medium: ${severityCounts.medium}  Low: ${severityCounts.low}  Total: ${normalizedIssues.length}`,
    y + 2,
    11
  );

  y += 14;
  doc.setFont('helvetica', 'bold');
  doc.setTextColor(0, 0, 0);
  doc.setDrawColor(0, 212, 255);
  doc.setLineWidth(1);
  doc.line(margin, y - 8, pageWidth - margin, y - 8);
  y = writeWrapped('Findings', y, 14);

  doc.setFont('helvetica', 'normal');
  for (let i = 0; i < normalizedIssues.length; i += 1) {
    const issue = normalizedIssues[i];

    if (y > 760) {
      doc.addPage();
      y = 56;
    }

    doc.setDrawColor(220, 220, 220);
    doc.rect(margin, y - 16, contentWidth, 20);

    doc.setFont('helvetica', 'bold');
    doc.setTextColor(25, 25, 25);
    y = writeWrapped(
      `${i + 1}. [${String(issue.severity || 'UNKNOWN').toUpperCase()}] ${String(issue.title || issue.category || 'Issue')}`,
      y,
      11
    );

    doc.setFont('helvetica', 'normal');
    doc.setTextColor(70, 70, 70);
    y = writeWrapped(
      `Location: ${String(issue.file_path || 'snippet')}${issue.line_number ? ':' + String(issue.line_number) : ''}`,
      y,
      10
    );
    y = drawCodeCanvas(issue, y + 2);
    y = drawDiffPanels(issue, y);
    y = drawFindingIntelligence(issue, y);
    y = writeWrapped(`Description: ${String(issue.description || 'N/A')}`, y, 10);

    const fixText = issue.fix_suggestion || issue.suggestion;
    if (fixText) {
      doc.setTextColor(20, 120, 75);
      y = writeWrapped(`Recommended Modification: ${String(fixText)}`, y + 2, 10);
      doc.setTextColor(70, 70, 70);
    }
    if (issue.impact) {
      y = writeWrapped(`Impact: ${String(issue.impact)}`, y + 2, 10);
    }
    if (issue.remediation) {
      y = writeWrapped(`Remediation: ${String(issue.remediation)}`, y + 2, 10);
    }

    y += 14;
  }

  doc.addPage();
  doc.setFillColor(248, 251, 255);
  doc.rect(0, 0, pageWidth, pageHeight, 'F');
  doc.setFillColor(231, 242, 255);
  doc.rect(0, 0, pageWidth, 118, 'F');
  if (logoData) {
    doc.addImage(logoData, 'PNG', margin, 30, 186, 54);
  }

  doc.setDrawColor(0, 124, 176);
  doc.setLineWidth(2);
  doc.line(margin, 106, pageWidth - margin, 106);

  doc.setFont('helvetica', 'bold');
  doc.setFontSize(24);
  doc.setTextColor(11, 92, 137);
  doc.text('Thank You', margin, 182);

  doc.setFont('helvetica', 'normal');
  doc.setFontSize(12);
  doc.setTextColor(66, 87, 114);
  const closing = doc.splitTextToSize(
    'BlueWhale Security turns AI code findings into actionable remediation with confidence scoring, evidence quality, business impact mapping, and safe simulation guidance.',
    contentWidth
  );
  doc.text(closing, margin, 212);

  doc.setFont('helvetica', 'bold');
  doc.setFontSize(11);
  doc.setTextColor(84, 109, 139);
  doc.text('Slogan: Proudly building safer code.', margin, 274);

  doc.setFont('helvetica', 'normal');
  doc.setFontSize(10);
  doc.setTextColor(94, 118, 145);
  doc.text('BlueWhale Security • confidence engine for secure development', margin, pageHeight - 42);

  addPageNumbers(doc);

  doc.save(`BlueWhale_Report_${projectName.replace(/[^a-z0-9]/gi, '_')}.pdf`);
}
