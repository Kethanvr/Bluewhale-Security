const fs = require('fs');

const content = `'use client';

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { getRecentTasks, Task } from '@/lib/api';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { History, Shield, ArrowRight } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';

export default function HistoryPage() {
  const router = useRouter();
  const [tasks, setTasks] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    getRecentTasks(50).then(data => {
      setTasks(data);
      setLoading(false);
    }).catch(err => {
      console.warn("Could not fetch tasks", err);
      setLoading(false);
    });
  }, []);

  return (
    <div className="max-w-6xl mx-auto p-8 space-y-8 animate-in fade-in slide-in-from-bottom-4 duration-500">
      <div className="space-y-2 mb-10">
        <h1 className="text-4xl font-extrabold font-syne text-[#00d4ff] flex items-center gap-3">
          <History className="w-8 h-8" /> Scan History
        </h1>
        <p className="text-[#8892a4] text-lg">Review past vulnerability scans and reports.</p>
      </div>

      <Card className="bg-[#12121a] border-[#1e1e2e]">
        <CardContent className="p-0">
          {loading ? (
            <div className="flex justify-center p-12">
              <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-[#00d4ff]"></div>
            </div>
          ) : tasks.length === 0 ? (
            <div className="p-12 text-center text-[#8892a4]">No previous scans found.</div>
          ) : (
            <Table>
              <TableHeader className="bg-[#0a0a0f]">
                <TableRow className="border-[#1e1e2e] hover:bg-transparent">
                  <TableHead className="text-[#8892a4]">Date</TableHead>
                  <TableHead className="text-[#8892a4]">Task ID</TableHead>
                  <TableHead className="text-[#8892a4]">Status</TableHead>
                  <TableHead className="text-[#8892a4] text-right">Score</TableHead>
                  <TableHead className="text-[#8892a4]"></TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {tasks.map(task => {
                  let statusColor = 'border-[#00d4ff]/30 text-[#00d4ff]';
                  if (task.status === 'completed') statusColor = 'border-[#00ff88]/30 text-[#00ff88]';
                  if (task.status === 'failed') statusColor = 'border-[#ff2222]/30 text-[#ff2222]';

                  return (
                    <TableRow key={task.id} className="border-[#1e1e2e] hover:bg-[#1e1e2e]/50 cursor-pointer" onClick={() => router.push('/results/' + task.id)}>
                      <TableCell className="text-slate-300">
                        {task.started_at ? new Date(task.started_at).toLocaleString() : task.completed_at ? new Date(task.completed_at).toLocaleString() : 'Unknown'}
                      </TableCell>
                      <TableCell className="font-mono text-xs text-[#8892a4]">{task.id}</TableCell>
                      <TableCell>
                        <Badge variant="outline" className={"capitalize " + statusColor}>
                          {task.status}
                        </Badge>
                      </TableCell>
                      <TableCell className="text-right font-syne font-bold text-lg">
                        {task.quality_score !== undefined && task.quality_score !== null ? (
                          <span className={task.quality_score >= 80 ? 'text-[#00ff88]' : task.quality_score >= 50 ? 'text-[#ffaa00]' : 'text-[#ff2222]'}>
                            {task.quality_score}
                          </span>
                        ) : '-'}
                      </TableCell>
                      <TableCell className="text-right">
                        <Button variant="ghost" size="sm" className="text-[#00d4ff] hover:text-[#00b3d6] hover:bg-[#00d4ff]/10">
                          View <ArrowRight className="w-4 h-4 ml-2" />
                        </Button>
                      </TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}`;

fs.writeFileSync('src/app/history/page.tsx', content);
