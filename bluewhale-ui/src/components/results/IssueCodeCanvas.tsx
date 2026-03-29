import { Badge } from '@/components/ui/badge';
import {
  getBusinessRiskLabel,
  getConfidenceScore,
  getEvidenceStrength,
  getSafeExploitSimulation,
} from '@/lib/finding-intelligence';

type CanvasIssue = {
  title?: string;
  description?: string;
  line_number?: number | null;
  code_snippet?: string | null;
  fix_suggestion?: string | null;
  suggestion?: string | null;
  remediation?: string | null;
  file_path?: string | null;
};

type IssueCodeCanvasProps = {
  issue: CanvasIssue;
  sourceCode?: string;
};

type LineView = {
  no: number;
  content: string;
  isFocus: boolean;
};

function buildSuggestedPatch(beforeLines: LineView[], fixText?: string | null): string {
  const focusLine = beforeLines.find((line) => line.isFocus) || beforeLines[0];
  if (!focusLine) {
    return fixText ? `+ ${fixText}` : '+ Apply the suggested secure implementation here';
  }

  const header = `@@ -${focusLine.no},1 +${focusLine.no},2 @@`;
  const before = `- ${focusLine.content || '// vulnerable line'}`;
  const afterComment = fixText
    ? `+ // fix: ${fixText}`
    : '+ // fix: replace with a validated, secure implementation';
  const afterPlaceholder = '+ // secure implementation goes here';

  return [header, before, afterComment, afterPlaceholder].join('\n');
}

function buildWindowFromSource(sourceCode: string, lineNumber: number, radius = 5): LineView[] {
  const lines = sourceCode.split('\n');
  const safeLine = Math.max(1, Math.min(lineNumber, lines.length));
  const start = Math.max(1, safeLine - radius);
  const end = Math.min(lines.length, safeLine + radius);
  const view: LineView[] = [];

  for (let i = start; i <= end; i += 1) {
    view.push({
      no: i,
      content: lines[i - 1] ?? '',
      isFocus: i === safeLine,
    });
  }

  return view;
}

function buildViewFromSnippet(snippet: string, targetLine?: number | null): LineView[] {
  const lines = snippet.split('\n');
  const inferredCenter = Math.max(1, Math.ceil(lines.length / 2));
  const focusLine = targetLine && targetLine > 0 ? targetLine : inferredCenter;
  const startLine = Math.max(1, focusLine - inferredCenter + 1);

  return lines.map((content, idx) => {
    const no = startLine + idx;
    return {
      no,
      content,
      isFocus: targetLine ? no === targetLine : idx + 1 === inferredCenter,
    };
  });
}

export function IssueCodeCanvas({ issue, sourceCode }: IssueCodeCanvasProps) {
  const lineNumber = Number(issue.line_number || 0);
  const hasSourceCode = Boolean(sourceCode && sourceCode.trim());
  const hasSnippet = Boolean(issue.code_snippet && issue.code_snippet.trim());

  let view: LineView[] = [];
  if (hasSourceCode && lineNumber > 0) {
    view = buildWindowFromSource(sourceCode || '', lineNumber, 5);
  } else if (hasSnippet) {
    view = buildViewFromSnippet(issue.code_snippet || '', lineNumber > 0 ? lineNumber : null);
  }

  const fixText = issue.fix_suggestion || issue.suggestion || issue.remediation;
  const confidenceScore = getConfidenceScore(issue);
  const evidenceStrength = getEvidenceStrength(issue);
  const businessRisk = getBusinessRiskLabel(issue);
  const simulationSteps = getSafeExploitSimulation(issue);
  const previewBefore = view.slice(Math.max(0, view.findIndex((line) => line.isFocus) - 1), Math.max(0, view.findIndex((line) => line.isFocus) - 1) + 3);
  const fallbackBefore = view.slice(0, Math.min(3, view.length));
  const beforeBlock = (previewBefore.length > 0 ? previewBefore : fallbackBefore)
    .map((line) => `${String(line.no).padStart(4, ' ')} | ${line.content || ' '}`)
    .join('\n');
  const patchBlock = buildSuggestedPatch(previewBefore.length > 0 ? previewBefore : fallbackBefore, fixText);

  return (
    <div className="rounded-xl border border-[#1e1e2e] bg-[#0a0a0f] overflow-hidden">
      <div className="px-4 py-3 border-b border-[#1e1e2e] flex items-center justify-between gap-3">
        <div className="text-xs uppercase tracking-[0.18em] text-[#8892a4] font-semibold">Code Canvas</div>
        {lineNumber > 0 && <Badge variant="outline" className="border-[#00d4ff]/30 text-[#00d4ff]">Line {lineNumber}</Badge>}
      </div>

      {view.length > 0 ? (
        <div className="max-h-[280px] overflow-auto font-mono text-xs">
          {view.map((line) => (
            <div
              key={`${line.no}-${line.content}`}
              className={`grid grid-cols-[64px_minmax(0,1fr)] ${line.isFocus ? 'bg-[#00d4ff]/10 border-l-2 border-[#00d4ff]' : 'bg-transparent'} border-b border-[#131320]`}
            >
              <span className={`px-3 py-2 text-right select-none ${line.isFocus ? 'text-[#00d4ff]' : 'text-[#64748b]'}`}>
                {line.no}
              </span>
              <span className={`px-3 py-2 whitespace-pre-wrap break-all ${line.isFocus ? 'text-[#dff8ff]' : 'text-[#b7c2d4]'}`}>
                {line.content || ' '}
              </span>
            </div>
          ))}
        </div>
      ) : (
        <div className="px-4 py-6 text-sm text-[#8892a4]">
          Source reference is unavailable for this finding. Run a new instant scan with pasted code to get line-level highlighted context.
        </div>
      )}

      {fixText && (
        <div className="px-4 py-3 border-t border-[#1e1e2e] bg-[#0b1412]">
          <p className="text-[11px] uppercase tracking-[0.15em] text-[#00ff88] font-semibold mb-1">Recommended Modification</p>
          <p className="text-sm text-[#d2ffe8]">{fixText}</p>
        </div>
      )}

      <div className="px-4 py-4 border-t border-[#1e1e2e] bg-[#101421]">
        <p className="text-[11px] uppercase tracking-[0.15em] text-[#9ab5ff] font-semibold mb-3">Finding Intelligence</p>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          <div className="rounded-md border border-[#2b3550] bg-[#11182a] px-3 py-2">
            <p className="text-[10px] uppercase tracking-[0.12em] text-[#8aa1cc]">Confidence Score</p>
            <p className="text-lg font-bold text-[#ddebff]">{confidenceScore}%</p>
          </div>
          <div className="rounded-md border border-[#3b485f] bg-[#121a26] px-3 py-2">
            <p className="text-[10px] uppercase tracking-[0.12em] text-[#9bb1c7]">Evidence Strength</p>
            <p className="text-lg font-bold text-[#e5edf6]">{evidenceStrength}</p>
          </div>
          <div className="rounded-md border border-[#4a3b5f] bg-[#1a1526] px-3 py-2">
            <p className="text-[10px] uppercase tracking-[0.12em] text-[#bea7da]">Risk-to-Business</p>
            <p className="text-sm font-bold text-[#f0e6ff] mt-1">{businessRisk}</p>
          </div>
        </div>
      </div>

      {view.length > 0 && (
        <div className="px-4 py-4 border-t border-[#1e1e2e] bg-[#0b1018]">
          <p className="text-[11px] uppercase tracking-[0.15em] text-[#8fb3d9] font-semibold mb-3">Before / Suggested Fix Patch</p>
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
            <div className="rounded-md border border-[#2b3548] bg-[#0a0f17] overflow-hidden">
              <div className="px-3 py-2 text-[10px] font-semibold tracking-[0.12em] uppercase text-[#9aa7bc] border-b border-[#2b3548]">Before</div>
              <pre className="px-3 py-3 text-[11px] leading-5 text-[#d4dbe8] overflow-auto whitespace-pre-wrap break-words">{beforeBlock || '// source line unavailable'}</pre>
            </div>
            <div className="rounded-md border border-[#1f5a46] bg-[#07150f] overflow-hidden">
              <div className="px-3 py-2 text-[10px] font-semibold tracking-[0.12em] uppercase text-[#78d2ae] border-b border-[#1f5a46]">Suggested Fix Patch</div>
              <pre className="px-3 py-3 text-[11px] leading-5 text-[#c9f2df] overflow-auto whitespace-pre-wrap break-words">{patchBlock}</pre>
            </div>
          </div>
        </div>
      )}

      {issue.description && (
        <div className="px-4 py-3 border-t border-[#1e1e2e] bg-[#0a0f17]">
          <p className="text-[11px] uppercase tracking-[0.15em] text-[#00d4ff] font-semibold mb-1">Why It Matters</p>
          <p className="text-sm text-[#c8d4e8]">{issue.description}</p>
        </div>
      )}

      <div className="px-4 py-3 border-t border-[#1e1e2e] bg-[#140f12]">
        <p className="text-[11px] uppercase tracking-[0.15em] text-[#ff9cb0] font-semibold mb-2">Exploit Simulation Mode (Safe)</p>
        <ol className="space-y-1 text-sm text-[#ffd6df] list-decimal ml-4">
          {simulationSteps.map((step, idx) => (
            <li key={`${idx}-${step}`}>{step}</li>
          ))}
        </ol>
      </div>
    </div>
  );
}
