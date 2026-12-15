'use client';

import { useEffect, useState, use } from 'react';
import { downloadHTMLReport, downloadPDFReport } from '@/lib/export';
import { getBusinessRiskLabel, getConfidenceScore } from '@/lib/finding-intelligence';
import { getTask, getTaskIssues, Task, Issue } from '@/lib/api';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from '@/components/ui/accordion';
import { IssueCodeCanvas } from '@/components/results/IssueCodeCanvas';
import { ShieldAlert, ShieldCheck, Download, Clock, Files, AlertTriangle } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { PieChart, Pie, Cell, Tooltip as RechartsTooltip, BarChart, Bar, XAxis, YAxis, CartesianGrid, ResponsiveContainer, AreaChart, Area } from 'recharts';

export default function ResultsDashboard({ params }: { params: Promise<{ taskId: string }> }) {
  const [task, setTask] = useState<Task | null>(null);
  const [issues, setIssues] = useState<Issue[]>([]);
  const [filterLevel, setFilterLevel] = useState('ALL');
  const { taskId } = use(params);

  useEffect(() => {
    const fetchData = async () => {
      try {
        const taskData = await getTask(taskId);
        setTask(taskData);
        if (taskData.status === 'completed') {
          const issuesData = await getTaskIssues(taskId);
          setIssues(issuesData);
        }
      } catch (err) {
        console.warn(err);
      }
    };
    fetchData();
  }, [taskId]);

  if (!task) return (
    <div className="flex items-center justify-center min-h-[80vh]">
      <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-[#00d4ff]"></div>
    </div>
  );

  const score = task.quality_score ?? 100;
  const metricsColor = score >= 71 ? 'text-[#00ff88]' : score >= 41 ? 'text-[#ffaa00]' : 'text-[#ff2222]';

  const normalizedIssues = issues.map((issue) => ({
    ...issue,
    severity: String(issue.severity || '').toUpperCase(),
  }));

  const seenIssueKeys = new Set<string>();
  const dedupedIssues = normalizedIssues.filter((issue) => {
    const key = [
      issue.severity,
      issue.title || '',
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

  const criticalCount = dedupedIssues.filter((i) => i.severity === 'CRITICAL').length;
  const highCount = dedupedIssues.filter((i) => i.severity === 'HIGH').length;
  const mediumCount = dedupedIssues.filter((i) => i.severity === 'MEDIUM').length;
  const lowCount = dedupedIssues.filter((i) => i.severity === 'LOW').length;

  const filteredIssues = filterLevel === 'ALL'
    ? dedupedIssues
    : dedupedIssues.filter((i) => i.severity === filterLevel);

  const chartData = [
    { name: 'Critical', value: criticalCount, color: '#ef4444' },
    { name: 'High', value: highCount, color: '#f97316' },
    { name: 'Medium', value: mediumCount, color: '#eab308' },
    { name: 'Low', value: lowCount, color: '#3b82f6' },
  ].filter(d => d.value > 0);

  const severityImpactData = [
    { severity: 'Critical', impact: criticalCount * 10, color: '#ef4444' },
    { severity: 'High', impact: highCount * 6, color: '#f97316' },
    { severity: 'Medium', impact: mediumCount * 3, color: '#eab308' },
    { severity: 'Low', impact: lowCount, color: '#3b82f6' },
  ];

  const fileHotspotsData = Object.entries(
    dedupedIssues.reduce((acc: Record<string, number>, issue) => {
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
    { band: '80-100', count: dedupedIssues.filter((i) => getConfidenceScore(i) >= 80).length },
    { band: '65-79', count: dedupedIssues.filter((i) => getConfidenceScore(i) >= 65 && getConfidenceScore(i) < 80).length },
    { band: '0-64', count: dedupedIssues.filter((i) => getConfidenceScore(i) < 65).length },
  ];

  const businessRiskData = Object.entries(
    dedupedIssues.reduce((acc: Record<string, number>, issue) => {
      const label = getBusinessRiskLabel(issue);
      acc[label] = (acc[label] || 0) + 1;
      return acc;
    }, {})
  )
    .map(([risk, count]) => ({ risk: risk.length > 24 ? `${risk.slice(0, 22)}..` : risk, count: Number(count) }))
    .sort((a, b) => b.count - a.count)
    .slice(0, 5);

  let projectName = task.id.slice(0, 8);
  if (task.project) {
    if (task.project.repository_url) {
      try {
        const url = new URL(task.project.repository_url);
        const parts = url.pathname.split('/').filter(Boolean);
        if (parts.length >= 2) projectName = parts[0] + '/' + parts[1];
        else projectName = url.hostname;
      } catch(e) {
        projectName = task.project.name || projectName;
      }
    } else if (task.project.name) {
      projectName = task.project.name;
    }
  }

  const durationStr = task.started_at && task.completed_at 
    ? `${((new Date(task.completed_at).getTime() - new Date(task.started_at).getTime()) / 1000).toFixed(2)}`
    : '-';

  return (
    <div className="max-w-6xl mx-auto p-8 space-y-8">
      {/* Header */}
      <div className="flex flex-col md:flex-row justify-between items-start md:items-center gap-4">
        <div>
          <h1 className="text-3xl font-bold font-syne flex items-center gap-3 text-[#00d4ff]">
            <span className="text-3xl">🐋</span> Analysis Report
          </h1>
          <p className="text-[#8892a4] mt-2 ml-12">
            <span className="text-white tracking-wide font-medium mr-2">{dedupedIssues.length} vulnerabilities found</span>
            | Scan completed in <b>{durationStr}s</b>
          </p>
          <p className="text-[#8892a4] text-sm ml-12 mt-1">Project: {projectName}</p>
        </div>
        <div className="flex gap-2">
          <Button
            variant="outline"
            onClick={() => void downloadPDFReport(projectName, score, dedupedIssues, durationStr + 's')}
            className="border-[#1e1e2e] bg-[#12121a] hover:bg-[#1e1e2e] text-slate-200"
          >
            <Download className="w-4 h-4 mr-2" /> Export PDF
          </Button>
          <Button
            variant="outline"
            onClick={() => downloadHTMLReport(projectName, score, dedupedIssues, durationStr + 's')}
            className="border-[#1e1e2e] bg-[#12121a] hover:bg-[#1e1e2e] text-slate-200"
          >
            <Download className="w-4 h-4 mr-2" /> Export HTML
          </Button>
        </div>
      </div>

      {/* Hero Metrics Row */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        <Card className="bg-[#12121a] border-[#1e1e2e] shadow-sm flex flex-col justify-center items-center p-6 text-center">
          <div className="relative flex flex-col items-center justify-center w-full min-h-[220px] mt-2">
            <div
              className="w-44 h-44 rounded-full grid place-items-center"
              style={{
                background: `conic-gradient(${score >= 71 ? '#00ff88' : score >= 41 ? '#ffaa00' : '#ff3b3b'} ${score * 3.6}deg, rgba(255,255,255,0.08) ${score * 3.6}deg)`,
              }}
            >
              <div className="w-32 h-32 rounded-full bg-[#0a0a0f] border border-[#1e1e2e] grid place-items-center">
                <div className="text-center">
                  <p className={`text-4xl font-black font-syne ${metricsColor}`}>{score}</p>
                  <p className="text-[10px] uppercase tracking-[0.15em] text-[#8892a4] mt-1">Safety Score</p>
                </div>
              </div>
            </div>
            <div className="mt-3 w-full max-w-[240px]">
              <div className="h-2 rounded-full bg-white/10 overflow-hidden">
                <div
                  className="h-full rounded-full transition-all duration-700"
                  style={{
                    width: `${Math.max(0, Math.min(100, score))}%`,
                    background: score >= 71 ? '#00ff88' : score >= 41 ? '#ffaa00' : '#ff3b3b',
                  }}
                />
              </div>
              <p className="text-xs text-[#8892a4] mt-2 text-center">Target for release readiness: 85+</p>
            </div>
          </div>
        </Card>

        <Card className="bg-[#12121a] border-[#1e1e2e] shadow-sm p-6 col-span-1 md:col-span-2 flex flex-col gap-6">
          <CardTitle className="text-sm text-[#8892a4] uppercase tracking-widest font-semibold">Severity Breakdown</CardTitle>
          <div className="flex flex-col md:flex-row items-center gap-8 w-full h-full">
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4 w-full flex-1">
            <div className="bg-[#ff2222]/10 border border-[#ff2222]/20 p-4 rounded-lg flex flex-col justify-center text-center">
              <p className="text-4xl font-black text-[#ff2222]">{criticalCount}</p>
              <p className="text-xs text-[#ff2222]/80 uppercase font-semibold mt-2">Critical</p>
            </div>
            <div className="bg-[#ffaa00]/10 border border-[#ffaa00]/20 p-4 rounded-lg flex flex-col justify-center text-center">
              <p className="text-4xl font-black text-[#ffaa00]">{highCount}</p>
              <p className="text-xs text-[#ffaa00]/80 uppercase font-semibold mt-2">High</p>
            </div>
            <div className="bg-[#ffff00]/10 border border-[#ffff00]/20 p-4 rounded-lg flex flex-col justify-center text-center">
              <p className="text-4xl font-black text-yellow-500">{mediumCount}</p>
              <p className="text-xs text-yellow-500/80 uppercase font-semibold mt-2">Medium</p>
            </div>
            <div className="bg-slate-500/10 border border-slate-500/20 p-4 rounded-lg flex flex-col justify-center text-center">
              <p className="text-4xl font-black text-slate-400">{lowCount}</p>
              <p className="text-xs text-slate-400/80 uppercase font-semibold mt-2">Low</p>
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
        <Card className="bg-[#12121a] border-[#1e1e2e] shadow-sm p-6">
          <CardTitle className="text-sm text-[#8892a4] uppercase tracking-widest font-semibold mb-4">Severity Impact Index</CardTitle>
          <div className="w-full h-[240px]">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={severityImpactData}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(136,146,164,0.25)" />
                <XAxis dataKey="severity" stroke="rgb(136,146,164)" />
                <YAxis stroke="rgb(136,146,164)" />
                <RechartsTooltip contentStyle={{ backgroundColor: 'var(--card)', borderColor: 'var(--border)', color: 'var(--foreground)', borderRadius: '8px' }} itemStyle={{ color: 'var(--foreground)' }} />
                <Bar dataKey="impact" radius={[6, 6, 0, 0]}>
                  {severityImpactData.map((entry) => (
                    <Cell key={entry.severity} fill={entry.color} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card className="bg-[#12121a] border-[#1e1e2e] shadow-sm p-6">
          <CardTitle className="text-sm text-[#8892a4] uppercase tracking-widest font-semibold mb-4">Top Affected Files</CardTitle>
          <div className="w-full h-[240px]">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={fileHotspotsData} layout="vertical" margin={{ left: 16, right: 16 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(136,146,164,0.25)" />
                <XAxis type="number" stroke="rgb(136,146,164)" />
                <YAxis type="category" dataKey="file" width={190} stroke="rgb(136,146,164)" />
                <RechartsTooltip contentStyle={{ backgroundColor: 'var(--card)', borderColor: 'var(--border)', color: 'var(--foreground)', borderRadius: '8px' }} itemStyle={{ color: 'var(--foreground)' }} />
                <Bar dataKey="count" fill="#00d4ff" radius={[0, 6, 6, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card className="bg-[#12121a] border-[#1e1e2e] shadow-sm p-6">
          <CardTitle className="text-sm text-[#8892a4] uppercase tracking-widest font-semibold mb-4">Confidence Distribution</CardTitle>
          <div className="w-full h-[220px]">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={confidenceTrendData}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(136,146,164,0.2)" />
                <XAxis dataKey="band" stroke="rgb(136,146,164)" />
                <YAxis stroke="rgb(136,146,164)" allowDecimals={false} />
                <RechartsTooltip contentStyle={{ backgroundColor: 'var(--card)', borderColor: 'var(--border)', color: 'var(--foreground)', borderRadius: '8px' }} itemStyle={{ color: 'var(--foreground)' }} />
                <Area type="monotone" dataKey="count" stroke="#00d4ff" fill="rgba(0,212,255,0.25)" strokeWidth={2} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card className="bg-[#12121a] border-[#1e1e2e] shadow-sm p-6">
          <CardTitle className="text-sm text-[#8892a4] uppercase tracking-widest font-semibold mb-4">Business Risk Lens</CardTitle>
          <div className="w-full h-[220px]">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={businessRiskData}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(136,146,164,0.2)" />
                <XAxis dataKey="risk" stroke="rgb(136,146,164)" />
                <YAxis stroke="rgb(136,146,164)" allowDecimals={false} />
                <RechartsTooltip contentStyle={{ backgroundColor: 'var(--card)', borderColor: 'var(--border)', color: 'var(--foreground)', borderRadius: '8px' }} itemStyle={{ color: 'var(--foreground)' }} />
                <Bar dataKey="count" fill="#a78bfa" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      {/* Findings */}
      <div className="space-y-4">
        <h2 className="text-2xl font-bold font-syne text-[#00d4ff] flex items-center gap-2">
          <ShieldAlert className="w-6 h-6"/> Identified Vulnerabilities
        </h2>

        <div className="flex gap-2 mb-6 overflow-x-auto pb-2">
          {['ALL', 'CRITICAL', 'HIGH', 'MEDIUM', 'LOW'].map(lvl => {
             const count = lvl === 'ALL' ? dedupedIssues.length : lvl === 'CRITICAL' ? criticalCount : lvl === 'HIGH' ? highCount : lvl === 'MEDIUM' ? mediumCount : lowCount;
             const active = filterLevel === lvl;
             return (
               <button key={lvl} onClick={() => setFilterLevel(lvl)} className={`px-4 py-1.5 rounded-full text-sm font-semibold capitalize border transition-colors ${active ? 'bg-[#00d4ff] text-black border-[#00d4ff]' : 'bg-transparent border-[#1e1e2e] text-[#8892a4] hover:border-[#00d4ff]/50'}`}>
                 {lvl.toLowerCase()} ({count})
               </button>
             )
          })}
        </div>

        {filteredIssues.length === 0 ? (
          <Card className="bg-[#12121a] border-[#1e1e2e]">
            <CardContent className="flex flex-col items-center justify-center p-12 text-center text-[#8892a4]">
              <ShieldCheck className="w-12 h-12 text-[#00ff88] mb-4" />
              <p className="text-lg">No vulnerabilities found for this filter.</p>
            </CardContent>
          </Card>
        ) : (
          <Accordion type="single" collapsible className="w-full space-y-2">
            {filteredIssues.map((issue, i) => (
              <AccordionItem value={`item-${i}`} key={i} className="border border-[#1e1e2e] bg-[#12121a] rounded-lg px-2 shadow-sm">
                <AccordionTrigger className="hover:no-underline px-4 py-4 text-left">
                  <div className="flex items-center gap-4 w-full">
                    <Badge variant="outline" className={`
                      ${issue.severity === 'CRITICAL' ? 'bg-[#ff2222]/10 text-[#ff2222] border-[#ff2222]/30' : ''}
                      ${issue.severity === 'HIGH' ? 'bg-[#ffaa00]/10 text-[#ffaa00] border-[#ffaa00]/30' : ''}
                      ${issue.severity === 'MEDIUM' ? 'bg-[#ffff00]/10 text-yellow-500 border-yellow-500/30' : ''}
                      ${issue.severity === 'LOW' ? 'bg-[#00d4ff]/10 text-[#00d4ff] border-[#00d4ff]/30' : ''}
                    `}>
                      {issue.severity}
                    </Badge>
                    <span className="flex-1 font-semibold text-slate-200 truncate">{issue.title}</span>
                    <span className="text-xs font-mono text-[#8892a4] hidden md:inline-block border border-[#1e1e2e] bg-[#0a0a0f] px-2 py-1 rounded">
                      {issue.file_path}:{issue.line_number}
                    </span>
                  </div>
                </AccordionTrigger>
                <AccordionContent className="px-4 pb-4 pt-2 border-t border-[#1e1e2e]">
                  <div className="space-y-4 text-sm text-slate-300">
                    <IssueCodeCanvas issue={issue as any} />
                    
                    {issue.fix_suggestion && (
                      <p className="mt-2 text-sm text-[#00ff88]">→ Fix: {issue.fix_suggestion}</p>
                    )}
                    
                    {(issue as any).vibe_pattern && (
                      <div>
                        <Badge className="mt-2 bg-purple-500/20 text-purple-400 border border-purple-500/30">🤖 Classic Vibe Coding Pattern</Badge>
                      </div>
                    )}

                    {issue.remediation && (
                      <div className="bg-[#0a0a0f] border border-[#1e1e2e] p-4 rounded-md mt-4">
                        <p className="font-semibold text-[#00d4ff] mb-2 text-xs uppercase">Remediation</p>
                        <p className="text-[#8892a4]">{issue.remediation}</p>
                      </div>
                    )}
                  </div>
                </AccordionContent>
              </AccordionItem>
            ))}
          </Accordion>
        )}
      </div>
    </div>
  );
}
