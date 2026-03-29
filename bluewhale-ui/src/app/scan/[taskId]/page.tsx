'use client';

import { useEffect, useState, use } from 'react';
import { useRouter } from 'next/navigation';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Progress } from '@/components/ui/progress';
import { getTask, Task } from '@/lib/api';
import { Shield } from 'lucide-react';

export default function ScanProgress({ params }: { params: Promise<{ taskId: string }> }) {
  const router = useRouter();
  const [task, setTask] = useState<Task | null>(null);
  const [messageIndex, setMessageIndex] = useState(0);
  const { taskId } = use(params);

  const rotatingMessages = [
    'BlueWhale is hunting deep security flaws in your codebase.',
    'Hardening your repository with enterprise-grade AI analysis.',
    'You are building safer software. We are proud to power this run.',
    'Scanning dependencies, auth flows, and risky code paths in real-time.',
    'Security confidence is loading. Stay with us for your final report.',
  ];

  useEffect(() => {
    const fetchProgress = async () => {
      try {
        const data = await getTask(taskId);
        setTask(data);

        if (data.status === 'completed' || data.status === 'failed') {
          router.push(`/results/${taskId}`);
        }
      } catch (err) {
        console.warn(err);
      }
    };

    fetchProgress();
    const interval = setInterval(fetchProgress, 2000);
    return () => clearInterval(interval);
  }, [taskId, router]);

  useEffect(() => {
    const timer = setInterval(() => {
      setMessageIndex((prev) => (prev + 1) % rotatingMessages.length);
    }, 2600);
    return () => clearInterval(timer);
  }, [rotatingMessages.length]);

  const progressPercent = task?.status === 'running' 
    ? ((task?.scanned_files || 0) / (task?.total_files || 1)) * 100 
    : task?.status === 'completed' ? 100 : task?.status === 'failed' ? 100 : 0;

  const elapsedSeconds = task?.started_at
    ? Math.max(0, Math.round((Date.now() - new Date(task.started_at).getTime()) / 1000))
    : 0;
  const detectedIssues = typeof (task as any)?.issues_count === 'number' ? (task as any).issues_count : 0;
  const qualityScore = typeof task?.quality_score === 'number' ? Math.round(task.quality_score) : null;

  return (
    <div className="flex flex-col items-center justify-center p-8 space-y-8 h-full min-h-[80vh]">
      <div className="text-center space-y-4">
        <h1 className="text-4xl font-extrabold text-[#00d4ff] font-syne mb-2">Analyzing Project 🐋</h1>
        <p className="text-[#8892a4] text-lg">Scanning code for vulnerabilities...</p>
        <p className="text-[#00d4ff] text-sm font-semibold min-h-6 transition-all duration-500">{rotatingMessages[messageIndex]}</p>
      </div>

      <Card className="w-full max-w-2xl bg-[#12121a] border-[#1e1e2e]">
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Shield className="w-5 h-5 text-[#00d4ff] animate-pulse"/> 
            Scan Progress
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-6">
          <div className="space-y-2">
            <div className="flex justify-between text-sm">
              <span className="font-semibold text-slate-300">Analysis Engine</span>
              <span className="text-[#00d4ff]">{task?.scanned_files || 0} / {task?.total_files || '?'}</span>
            </div>
            <Progress value={progressPercent} className="h-2 bg-[#1e1e2e]" />
            <p className="text-xs text-[#8892a4]">{task?.status === 'running' ? `Analyzing file ${task?.scanned_files || 0} of ${task?.total_files || '?'}...` : task?.status || 'Initializing...'}</p>
          </div>

          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            <div className="rounded-md border border-[#1e1e2e] bg-[#0a0a0f] p-3">
              <p className="text-[10px] uppercase tracking-wider text-[#8892a4]">Status</p>
              <p className="text-sm font-semibold text-slate-100 capitalize">{task?.status || 'pending'}</p>
            </div>
            <div className="rounded-md border border-[#1e1e2e] bg-[#0a0a0f] p-3">
              <p className="text-[10px] uppercase tracking-wider text-[#8892a4]">Elapsed</p>
              <p className="text-sm font-semibold text-slate-100">{elapsedSeconds}s</p>
            </div>
            <div className="rounded-md border border-[#1e1e2e] bg-[#0a0a0f] p-3">
              <p className="text-[10px] uppercase tracking-wider text-[#8892a4]">Issues Found</p>
              <p className="text-sm font-semibold text-[#ffaa00]">{detectedIssues}</p>
            </div>
            <div className="rounded-md border border-[#1e1e2e] bg-[#0a0a0f] p-3">
              <p className="text-[10px] uppercase tracking-wider text-[#8892a4]">Quality Score</p>
              <p className="text-sm font-semibold text-[#00ff88]">{qualityScore !== null ? qualityScore : 'N/A'}</p>
            </div>
          </div>

          <div className="flex justify-center pt-4">
            <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-[#00d4ff]"></div>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
