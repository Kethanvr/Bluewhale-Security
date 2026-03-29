import { Badge } from '@/components/ui/badge';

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

      {issue.description && (
        <div className="px-4 py-3 border-t border-[#1e1e2e] bg-[#0a0f17]">
          <p className="text-[11px] uppercase tracking-[0.15em] text-[#00d4ff] font-semibold mb-1">Why It Matters</p>
          <p className="text-sm text-[#c8d4e8]">{issue.description}</p>
        </div>
      )}
    </div>
  );
}
