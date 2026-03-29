'use client';

import { useEffect, useState } from 'react';
import { Card, CardContent, CardTitle, CardHeader, CardDescription } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { downloadHTMLReport, downloadPDFReport } from '@/lib/export';
import { Download } from 'lucide-react';
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from '@/components/ui/accordion';
import { ShieldAlert, ShieldCheck, Shield, Bug, ArrowLeft } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { IssueCodeCanvas } from '@/components/results/IssueCodeCanvas';
import { getBusinessRiskLabel, getConfidenceScore } from '@/lib/finding-intelligence';
import { Issue } from '@/lib/api';
import { useRouter } from 'next/navigation';
import { PieChart, Pie, Cell, Tooltip as RechartsTooltip, BarChart, Bar, XAxis, YAxis, CartesianGrid, ResponsiveContainer, AreaChart, Area } from 'recharts';

export default function InstantResults() {
  const router = useRouter();
  const [data, setData] = useState<{ quality_score: number, issues: any[], analysis_time: number } | null>(null);
  const [filterLevel, setFilterLevel] = useState('ALL');

  useEffect(() => {
    const stored = sessionStorage.getItem('instant_scan');
    if (stored) {
      setData(JSON.parse(stored));
    } else {
      router.push('/');
    }
  }, [router]);

  if (!data) return (
    <div className="flex items-center justify-center min-h-[400px]">
      <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary"></div>
    </div>
  );

  const score = data.quality_score || 0;
  const sourceCode = typeof (data as any).source_code === 'string' ? (data as any).source_code : '';
  const metricsColor = score >= 71 ? 'text-[#00ff88]' : score >= 41 ? 'text-[#ffaa00]' : 'text-[#ff2222]';

  const issues = Array.isArray(data.issues) ? data.issues : (data as any).findings || [];
  const normalizedIssues = issues.map((issue: any) => ({
    ...issue,
    severity: String(issue.severity || '').toUpperCase(),
  }));

  const seenIssueKeys = new Set<string>();
  const dedupedIssues = normalizedIssues.filter((issue: any) => {
    const key = [
      issue.severity,
      issue.title || issue.category || '',
      issue.file_path || '',
      issue.line_number ?? '',
      issue.description || '',
    ].join('|');
    if (seenIssueKeys.has(key)) {
      return false;
    }
    seenIssueKeys.add(key);
    return true;
  });
  
  const criticalCount = dedupedIssues.filter((i: any) => i.severity === 'CRITICAL').length;
  const highCount = dedupedIssues.filter((i: any) => i.severity === 'HIGH').length;
  const mediumCount = dedupedIssues.filter((i: any) => i.severity === 'MEDIUM').length;
  const lowCount = dedupedIssues.filter((i: any) => i.severity === 'LOW').length;

  const filteredIssues = filterLevel === 'ALL'
    ? dedupedIssues
    : dedupedIssues.filter((i: any) => i.severity === filterLevel);

  const chartData = [
    { name: 'Critical', value: criticalCount, color: '#ef4444' }, // red-500
    { name: 'High', value: highCount, color: '#f97316' },     // orange-500
    { name: 'Medium', value: mediumCount, color: '#eab308' }, // yellow-500
    { name: 'Low', value: lowCount, color: '#3b82f6' },       // blue-500
  ].filter(d => d.value > 0);

  const severityImpactData = [
    { severity: 'Critical', count: criticalCount, impact: criticalCount * 10, color: '#ef4444' },
    { severity: 'High', count: highCount, impact: highCount * 6, color: '#f97316' },
    { severity: 'Medium', count: mediumCount, impact: mediumCount * 3, color: '#eab308' },
    { severity: 'Low', count: lowCount, impact: lowCount * 1, color: '#3b82f6' },
  ];

  const fileHotspotsData = Object.entries(
    issues.reduce((acc: Record<string, number>, issue: any) => {
      const key = issue.file_path || 'snippet';
      acc[key] = (acc[key] || 0) + 1;
      return acc;
    }, {})
  )
    .map(([file, count]) => ({
      file: file.length > 28 ? `...${file.slice(-25)}` : file,
      count: Number(count),
    }))
    .sort((a, b) => b.count - a.count)
    .slice(0, 6);

  const confidenceTrendData = [
    { band: '80-100', count: dedupedIssues.filter((i: any) => getConfidenceScore(i) >= 80).length },
    { band: '65-79', count: dedupedIssues.filter((i: any) => getConfidenceScore(i) >= 65 && getConfidenceScore(i) < 80).length },
    { band: '0-64', count: dedupedIssues.filter((i: any) => getConfidenceScore(i) < 65).length },
  ];

  const businessRiskData = Object.entries(
    dedupedIssues.reduce((acc: Record<string, number>, issue: any) => {
      const label = getBusinessRiskLabel(issue);
      acc[label] = (acc[label] || 0) + 1;
      return acc;
    }, {})
  )
    .map(([risk, count]) => ({ risk: risk.length > 24 ? `${risk.slice(0, 22)}..` : risk, count: Number(count) }))
    .sort((a, b) => b.count - a.count)
    .slice(0, 5);

  return (
    <div className="max-w-6xl mx-auto p-8 space-y-8 animate-in fade-in slide-in-from-bottom-4 duration-500">
      <div className="flex justify-between items-start md:items-center flex-col md:flex-row gap-4">
        <div>
          <div className="flex items-center gap-3">
             <Button variant="ghost" size="icon" onClick={() => router.push('/')} className="mr-2">
               <ArrowLeft className="w-5 h-5" />
             </Button>
            <h1 className="text-3xl font-extrabold font-syne flex items-center gap-3 text-primary">
              <Bug className="w-8 h-8"/> Analysis Report
            </h1>
          </div>
          <p className="text-muted-foreground mt-2 ml-14">
            <span className="text-foreground tracking-wide font-medium mr-2">{dedupedIssues.length} vulnerabilities found</span>
            | Scan completed successfully in <b>{(data.analysis_time || 0).toFixed(2)}s</b>
          </p>
          <p className="text-muted-foreground text-sm ml-14 mt-1">Project: Snippet Analysis</p>
        </div>
        <div className="flex gap-3">
          <Button
            variant="outline"
            onClick={() => void downloadPDFReport('Snippet Analysis', score, dedupedIssues, `${(data.analysis_time || 0).toFixed(2)}s`, sourceCode)}
            className="border-[#1e1e2e] bg-[#12121a] hover:bg-[#1e1e2e] text-slate-200"
          >
            <Download className="w-4 h-4 mr-2" /> Export PDF
          </Button>
          <Button
            variant="outline"
            onClick={() => downloadHTMLReport('Snippet Analysis', score, dedupedIssues, `${(data.analysis_time || 0).toFixed(2)}s`, sourceCode)}
            className="border-[#1e1e2e] bg-[#12121a] hover:bg-[#1e1e2e] text-slate-200"
          >
            <Download className="w-4 h-4 mr-2" /> Export HTML
          </Button>
          <Button onClick={() => router.push('/')} variant="outline" className="border-border bg-card hover:bg-muted text-foreground font-semibold">
            Run Another Scan
          </Button>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        <Card className="bg-card border-border shadow-sm flex flex-col justify-center items-center p-6 transition-all hover:shadow-md">
          <div className="relative flex flex-col items-center justify-center w-full min-h-[220px] mt-2">
            <div
              className="w-44 h-44 rounded-full grid place-items-center"
              style={{
                background: `conic-gradient(${score >= 71 ? '#00ff88' : score >= 41 ? '#ffaa00' : '#ff3b3b'} ${score * 3.6}deg, rgba(255,255,255,0.08) ${score * 3.6}deg)`,
              }}
            >
              <div className="w-32 h-32 rounded-full bg-[#0a0a0f] border border-border grid place-items-center">
                <div className="text-center">
                  <p className={`text-4xl font-black font-syne ${metricsColor}`}>{score}</p>
                  <p className="text-[10px] uppercase tracking-[0.15em] text-muted-foreground mt-1">Safety Score</p>
                </div>
              </div>
            </div>
            <div className="mt-3 w-full max-w-[240px]">
              <div className="h-2 rounded-full bg-muted overflow-hidden">
                <div
                  className="h-full rounded-full transition-all duration-700"
                  style={{
                    width: `${Math.max(0, Math.min(100, score))}%`,
                    background: score >= 71 ? '#00ff88' : score >= 41 ? '#ffaa00' : '#ff3b3b',
                  }}
                />
              </div>
              <p className="text-xs text-muted-foreground mt-2 text-center">Target for release readiness: 85+</p>
            </div>
          </div>
        </Card>

        <Card className="bg-card border-border shadow-sm p-6 col-span-1 md:col-span-2 flex flex-col gap-6 transition-all hover:shadow-md">
          <CardTitle className="text-sm text-muted-foreground uppercase tracking-widest font-semibold flex items-center justify-between">
            <span>Risk Distribution</span>
          </CardTitle>
          <div className="flex flex-col md:flex-row items-center gap-8 w-full h-full">
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4 w-full flex-1">
                 <div className="bg-red-500/10 border border-red-500/20 p-4 rounded-lg text-center flex flex-col justify-center">
                    <p className="text-4xl font-black text-red-500">{criticalCount}</p>
                    <p className="text-xs text-red-500/80 uppercase font-semibold mt-2">Critical</p>
                 </div>
                 <div className="bg-orange-500/10 border border-orange-500/20 p-4 rounded-lg text-center flex flex-col justify-center">
                    <p className="text-4xl font-black text-orange-500">{highCount}</p>
                    <p className="text-xs text-orange-500/80 uppercase font-semibold mt-2">High</p>
                 </div>
                 <div className="bg-yellow-500/10 border border-yellow-500/20 p-4 rounded-lg text-center flex flex-col justify-center">
                    <p className="text-4xl font-black text-yellow-500">{mediumCount}</p>
                    <p className="text-xs text-yellow-500/80 uppercase font-semibold mt-2">Medium</p>
                 </div>
                 <div className="bg-blue-500/10 border border-blue-500/20 p-4 rounded-lg text-center flex flex-col justify-center">
                    <p className="text-4xl font-black text-blue-500">{lowCount}</p>
                    <p className="text-xs text-blue-500/80 uppercase font-semibold mt-2">Low</p>
                 </div>
            </div>
            
            {chartData.length > 0 && (
              <div className="w-full md:w-56 flex flex-col items-center justify-center">
                <div className="w-48 h-48">
                  <PieChart width={192} height={192}>
                    <Pie
                      data={chartData}
                      innerRadius={45}
                      outerRadius={70}
                      paddingAngle={3}
                      dataKey="value"
                      stroke="none"
                      cx={96}
                      cy={96}
                    >
                      {chartData.map((entry, index) => (
                        <Cell key={`cell-${index}`} fill={entry.color} />
                      ))}
                    </Pie>
                    <RechartsTooltip
                      contentStyle={{ backgroundColor: 'var(--card)', borderColor: 'var(--border)', color: 'var(--foreground)', borderRadius: '8px' }}
                      itemStyle={{ color: 'var(--foreground)' }}
                    />
                  </PieChart>
                </div>
                <div className="mt-2 text-xs font-semibold flex flex-wrap justify-center gap-2 px-2">
                  <span className="flex items-center gap-1">🔴 Critical: {criticalCount}</span>
                  <span className="flex items-center gap-1">🟠 High: {highCount}</span>
                  <span className="flex items-center gap-1">🟡 Medium: {mediumCount}</span>
                  <span className="flex items-center gap-1">⚪ Low: {lowCount}</span>
                </div>
              </div>
            )}
          </div>
        </Card>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card className="bg-card border-border shadow-sm p-6">
          <CardTitle className="text-sm text-muted-foreground uppercase tracking-widest font-semibold mb-4">
            Severity Impact Index
          </CardTitle>
          <div className="overflow-x-auto">
            <div className="w-full h-[260px] min-w-[320px]">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={severityImpactData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(136,146,164,0.25)" />
                  <XAxis dataKey="severity" stroke="rgb(136,146,164)" />
                  <YAxis stroke="rgb(136,146,164)" />
                  <RechartsTooltip
                    contentStyle={{ backgroundColor: 'var(--card)', borderColor: 'var(--border)', color: 'var(--foreground)', borderRadius: '8px' }}
                    itemStyle={{ color: 'var(--foreground)' }}
                  />
                  <Bar dataKey="impact" radius={[6, 6, 0, 0]}>
                    {severityImpactData.map((entry) => (
                      <Cell key={entry.severity} fill={entry.color} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </Card>

        <Card className="bg-card border-border shadow-sm p-6">
          <CardTitle className="text-sm text-muted-foreground uppercase tracking-widest font-semibold mb-4">
            Top Affected Files
          </CardTitle>
          <div className="overflow-x-auto">
            <div className="w-full h-[260px] min-w-[320px]">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={fileHotspotsData} layout="vertical" margin={{ left: 16, right: 16 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(136,146,164,0.25)" />
                  <XAxis type="number" stroke="rgb(136,146,164)" />
                  <YAxis type="category" dataKey="file" width={190} stroke="rgb(136,146,164)" />
                  <RechartsTooltip
                    contentStyle={{ backgroundColor: 'var(--card)', borderColor: 'var(--border)', color: 'var(--foreground)', borderRadius: '8px' }}
                    itemStyle={{ color: 'var(--foreground)' }}
                  />
                  <Bar dataKey="count" fill="#00d4ff" radius={[0, 6, 6, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </Card>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card className="bg-card border-border shadow-sm p-6">
          <CardTitle className="text-sm text-muted-foreground uppercase tracking-widest font-semibold mb-4">
            Confidence Distribution
          </CardTitle>
          <div className="w-full h-[220px]">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={confidenceTrendData}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(136,146,164,0.2)" />
                <XAxis dataKey="band" stroke="rgb(136,146,164)" />
                <YAxis stroke="rgb(136,146,164)" allowDecimals={false} />
                <RechartsTooltip
                  contentStyle={{ backgroundColor: 'var(--card)', borderColor: 'var(--border)', color: 'var(--foreground)', borderRadius: '8px' }}
                  itemStyle={{ color: 'var(--foreground)' }}
                />
                <Area type="monotone" dataKey="count" stroke="#00d4ff" fill="rgba(0,212,255,0.25)" strokeWidth={2} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card className="bg-card border-border shadow-sm p-6">
          <CardTitle className="text-sm text-muted-foreground uppercase tracking-widest font-semibold mb-4">
            Business Risk Lens
          </CardTitle>
          <div className="w-full h-[220px]">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={businessRiskData}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(136,146,164,0.2)" />
                <XAxis dataKey="risk" stroke="rgb(136,146,164)" />
                <YAxis stroke="rgb(136,146,164)" allowDecimals={false} />
                <RechartsTooltip
                  contentStyle={{ backgroundColor: 'var(--card)', borderColor: 'var(--border)', color: 'var(--foreground)', borderRadius: '8px' }}
                  itemStyle={{ color: 'var(--foreground)' }}
                />
                <Bar dataKey="count" fill="#a78bfa" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      <div className="space-y-4">
        <h2 className="text-2xl font-bold font-syne flex items-center gap-2">
          <ShieldAlert className="w-6 h-6 text-primary"/> Code Diagnostics
        </h2>

        <div className="flex gap-2 mb-6 overflow-x-auto pb-2">
          {['ALL', 'CRITICAL', 'HIGH', 'MEDIUM', 'LOW'].map(lvl => {
             const count = lvl === 'ALL' ? dedupedIssues.length : lvl === 'CRITICAL' ? criticalCount : lvl === 'HIGH' ? highCount : lvl === 'MEDIUM' ? mediumCount : lowCount;
             const active = filterLevel === lvl;
             return (
               <button key={lvl} onClick={() => setFilterLevel(lvl)} className={`px-4 py-1.5 rounded-full text-sm font-semibold capitalize border transition-colors ${active ? 'bg-primary text-primary-foreground border-primary' : 'bg-transparent border-border text-muted-foreground hover:border-primary/50'}`}>
                 {lvl.toLowerCase()} ({count})
               </button>
             )
          })}
        </div>

        {filteredIssues.length === 0 ? (
          <Card className="bg-card border-border shadow-sm p-12 text-center text-muted-foreground">
             <div className="flex flex-col items-center justify-center">
               <ShieldCheck className="w-12 h-12 text-green-500 mb-4" />
               <p className="text-lg">No issues found. LGTM!</p>
             </div>
          </Card>
        ) : (
          <Accordion type="single" collapsible className="w-full space-y-2">
            {filteredIssues.map((issue: any, index: number) => {
              const severity = (issue.severity || '').toString().toUpperCase();
              let badgeColor = 'bg-slate-500/10 text-slate-500 border-slate-500/30';
              if (severity === 'CRITICAL') badgeColor = 'bg-red-500/10 text-red-500 border-red-500/30';
              else if (severity === 'HIGH') badgeColor = 'bg-orange-500/10 text-orange-500 border-orange-500/30';
              else if (severity === 'MEDIUM') badgeColor = 'bg-yellow-500/10 text-yellow-500 border-yellow-500/30';
              else if (severity === 'LOW') badgeColor = 'bg-blue-500/10 text-blue-500 border-blue-500/30';

              return (
              <AccordionItem key={index} value={`item-${index}`} className="bg-card border border-border rounded-lg shadow-sm px-2">
                <AccordionTrigger className="hover:no-underline px-4 py-4 text-left">
                  <div className="flex items-center gap-4 w-full pr-4">
                    <Badge variant="outline" className={badgeColor}>
                      {severity || 'UNKNOWN'}
                    </Badge>
                    <span className="flex-1 font-semibold truncate" title={issue.title}>{issue.title || issue.category || 'Issue'}</span>
                    <span className="text-xs font-mono text-muted-foreground bg-muted px-2 py-1 rounded hidden md:block">
                      {issue.file_path || 'snippet'}{issue.line_number ? `:${issue.line_number}` : ''}
                    </span>
                  </div>
                </AccordionTrigger>
                <AccordionContent className="px-4 pb-4 pt-2 border-t border-border/50">
                  <div className="space-y-4 text-sm text-muted-foreground">
                    <IssueCodeCanvas issue={issue as any} sourceCode={sourceCode} />

                    {issue.fix_suggestion && (
                      <p className="mt-2 text-sm text-green-500 font-medium">→ Fix: {issue.fix_suggestion}</p>
                    )}
                    
                    {issue.vibe_pattern && (
                      <div>
                        <Badge className="mt-2 bg-purple-500/20 text-purple-600 dark:text-purple-400 border border-purple-500/30">🤖 Classic Vibe Coding Pattern</Badge>
                      </div>
                    )}

                    {(issue.impact || issue.remediation) && (
                      <div className="bg-muted/50 border border-border p-4 rounded-md mt-4 space-y-3">
                        {issue.impact && (
                          <div>
                            <p className="font-semibold text-primary mb-1 text-xs uppercase tracking-wider">Impact</p>
                            <p>{issue.impact}</p>
                          </div>
                        )}
                        {issue.remediation && (
                          <div>
                            <p className="font-semibold text-primary mb-1 text-xs uppercase tracking-wider">Remediation</p>
                            <p>{issue.remediation}</p>
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                </AccordionContent>
              </AccordionItem>
            )})}
          </Accordion>
        )}
      </div>
    </div>
  );
}
