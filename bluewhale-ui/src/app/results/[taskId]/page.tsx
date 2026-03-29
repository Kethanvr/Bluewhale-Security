'use client';

import { useEffect, useState, use } from 'react';
import { getTask, getTaskIssues, Task, Issue } from '@/lib/api';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from '@/components/ui/accordion';
import { ShieldAlert, ShieldCheck, Download, Clock, Files, AlertTriangle } from 'lucide-react';
import { Button } from '@/components/ui/button';

export default function ResultsDashboard({ params }: { params: Promise<{ taskId: string }> }) {
  const [task, setTask] = useState<Task | null>(null);
  const [issues, setIssues] = useState<Issue[]>([]);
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
        console.error(err);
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
  const metricsColor = score >= 80 ? 'text-[#00ff88]' : score >= 50 ? 'text-[#ffaa00]' : 'text-[#ff2222]';

  return (
    <div className="max-w-6xl mx-auto p-8 space-y-8">
      {/* Header */}
      <div className="flex flex-col md:flex-row justify-between items-start md:items-center gap-4">
        <div>
          <h1 className="text-3xl font-bold font-syne flex items-center gap-3">
            <span className="text-3xl">🐋</span> Report: {task.id.slice(0,8)}...
          </h1>
          <p className="text-[#8892a4] mt-1">Security Scan Completed</p>
        </div>
        <Button variant="outline" className="border-[#1e1e2e] bg-[#12121a] hover:bg-[#1e1e2e] text-slate-200">
          <Download className="w-4 h-4 mr-2" /> Export JSON
        </Button>
      </div>

      {/* Metrics Row */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        <Card className="bg-[#12121a] border-[#1e1e2e] text-center p-6 flex flex-col justify-center items-center">
          <CardTitle className="text-sm text-[#8892a4] mb-2 uppercase tracking-wider">Quality Score</CardTitle>
          <div className={`text-5xl font-black font-syne ${metricsColor}`}>{score}</div>
          <p className="text-xs text-[#8892a4] mt-2">out of 100</p>
        </Card>

        <Card className="bg-[#12121a] border-[#1e1e2e] text-center p-6 flex flex-col justify-center items-center">
          <AlertTriangle className="w-6 h-6 text-[#ffaa00] mb-2" />
          <CardTitle className="text-sm text-[#8892a4] mb-2 uppercase tracking-wider">Issues Found</CardTitle>
          <div className="text-4xl font-black text-white">{issues.length}</div>
        </Card>

        <Card className="bg-[#12121a] border-[#1e1e2e] text-center p-6 flex flex-col justify-center items-center">
          <Files className="w-6 h-6 text-[#00d4ff] mb-2" />
          <CardTitle className="text-sm text-[#8892a4] mb-2 uppercase tracking-wider">Files Scanned</CardTitle>
          <div className="text-4xl font-black text-white">{task.total_files || task.scanned_files || 0}</div>
        </Card>

        <Card className="bg-[#12121a] border-[#1e1e2e] text-center p-6 flex flex-col justify-center items-center">
          <Clock className="w-6 h-6 text-slate-400 mb-2" />
          <CardTitle className="text-sm text-[#8892a4] mb-2 uppercase tracking-wider">Duration</CardTitle>
          <div className="text-2xl font-bold text-white">
            {task.started_at && task.completed_at 
              ? `${((new Date(task.completed_at).getTime() - new Date(task.started_at).getTime()) / 1000).toFixed(1)}s` 
              : '-'}
          </div>
        </Card>
      </div>

      {/* Findings */}
      <div className="space-y-4">
        <h2 className="text-2xl font-bold font-syne text-[#00d4ff] flex items-center gap-2">
          <ShieldAlert className="w-6 h-6"/> Identified Vulnerabilities
        </h2>

        {issues.length === 0 ? (
          <Card className="bg-[#12121a] border-[#1e1e2e]">
            <CardContent className="flex flex-col items-center justify-center p-12 text-center text-[#8892a4]">
              <ShieldCheck className="w-12 h-12 text-[#00ff88] mb-4" />
              <p className="text-lg">No vulnerabilities found. Code is secure!</p>
            </CardContent>
          </Card>
        ) : (
          <Accordion type="single" collapsible className="w-full space-y-2">
            {issues.map((issue, i) => (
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
                    <p>{issue.description}</p>
                    
                    {issue.remediation && (
                      <div className="bg-[#0a0a0f] border border-[#1e1e2e] p-4 rounded-md">
                        <p className="font-semibold text-[#00d4ff] mb-2 text-xs uppercase">Remediation</p>
                        <p className="text-[#8892a4]">{issue.remediation}</p>
                      </div>
                    )}
                    
                    {issue.fix_suggestion && (
                      <div className="bg-[#0a0a0f] border border-[#00ff88]/20 p-4 rounded-md">
                        <p className="font-semibold text-[#00ff88] mb-2 text-xs uppercase">Suggested Fix</p>
                        <pre className="font-mono text-xs overflow-x-auto text-[#00ff88]/80 whitespace-pre-wrap">{issue.fix_suggestion}</pre>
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
