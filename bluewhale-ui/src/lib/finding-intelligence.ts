export type EvidenceStrength = 'Strong' | 'Moderate' | 'Limited';

const BUSINESS_RISK_KEYWORDS = {
  accountTakeover: ['auth', 'authentication', 'authorization', 'session', 'token', 'credential', 'password', 'account', 'privilege'],
  dataLeak: ['sql', 'injection', 'xss', 'csrf', 'secret', 'pii', 'data', 'exfiltration', 'leak', 'exposure', 'deserialization'],
  outage: ['dos', 'ddos', 'resource', 'exhaustion', 'availability', 'crash', 'loop', 'timeout', 'memory', 'cpu'],
};

function toText(value: unknown): string {
  return String(value || '').toLowerCase();
}

function includesAny(haystack: string, needles: string[]): boolean {
  return needles.some((needle) => haystack.includes(needle));
}

export function getConfidenceScore(issue: any): number {
  const severity = toText(issue?.severity);
  const hasLine = Number(issue?.line_number || 0) > 0;
  const hasSnippet = Boolean(String(issue?.code_snippet || '').trim());
  const hasFix = Boolean(String(issue?.fix_suggestion || issue?.suggestion || '').trim());
  const descriptionLength = String(issue?.description || '').trim().length;
  const hasImpact = Boolean(String(issue?.impact || '').trim());

  const baseBySeverity: Record<string, number> = {
    critical: 82,
    high: 74,
    medium: 66,
    low: 58,
  };

  let score = baseBySeverity[severity] ?? 52;
  if (hasLine) score += 6;
  if (hasSnippet) score += 6;
  if (hasFix) score += 4;
  if (hasImpact) score += 3;
  if (descriptionLength >= 80) score += 4;
  if (descriptionLength >= 150) score += 2;

  return Math.max(35, Math.min(98, score));
}

export function getEvidenceStrength(issue: any): EvidenceStrength {
  const score = getConfidenceScore(issue);
  if (score >= 80) return 'Strong';
  if (score >= 65) return 'Moderate';
  return 'Limited';
}

export function getBusinessRiskLabel(issue: any): string {
  const severity = toText(issue?.severity);
  const haystack = [
    issue?.title,
    issue?.description,
    issue?.impact,
    issue?.issue_type,
    issue?.type,
    issue?.category,
    issue?.file_path,
  ]
    .map(toText)
    .join(' ');

  if (includesAny(haystack, BUSINESS_RISK_KEYWORDS.accountTakeover)) {
    return 'Account Takeover Risk';
  }
  if (includesAny(haystack, BUSINESS_RISK_KEYWORDS.dataLeak)) {
    return 'Data Leak Risk';
  }
  if (includesAny(haystack, BUSINESS_RISK_KEYWORDS.outage)) {
    return 'Service Outage Risk';
  }

  if (severity === 'critical' || severity === 'high') {
    return 'Unauthorized Access Risk';
  }
  return 'Operational Security Risk';
}

export function getSafeExploitSimulation(issue: any): string[] {
  const file = String(issue?.file_path || 'the target file');
  const line = Number(issue?.line_number || 0);
  const location = line > 0 ? `${file}:${line}` : file;
  const title = String(issue?.title || issue?.category || 'the vulnerability');
  const impact = String(issue?.impact || issue?.description || 'security impact').trim();

  return [
    `Identify the vulnerable input path around ${location} where ${title} appears.`,
    'Submit a controlled, non-destructive malformed input to trigger the vulnerable behavior in a safe test environment.',
    `Observe the security outcome (${impact.slice(0, 120)}${impact.length > 120 ? '...' : ''}) and verify logs/alerts capture it.`,
  ];
}
