'use client';

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { getRecentTasks, getInstantHistory, InstantAnalysis, Task } from '@/lib/api';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { History, ArrowRight } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';

type HistoryRow = {
  id: string;
  type: 'repository' | 'instant';
  date: string;
  source: string;
  status: string;
  score: number | null;
  issues: number;
  task?: Task;
  instant?: InstantAnalysis;
};

export default function HistoryPage() {
  const router = useRouter();
  const [rows, setRows] = useState<HistoryRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [typeFilter, setTypeFilter] = useState<'ALL' | 'repository' | 'instant'>('ALL');

  useEffect(() => {
    const fetchHistory = async () => {
      try {
        const [tasks, instantEntries] = await Promise.all([
          getRecentTasks(50),
          getInstantHistory(50),
        ]);

        const taskRows: HistoryRow[] = tasks.map(task => ({
          id: task.id,
          type: 'repository',
          date: task.started_at || task.completed_at || '',
          source: task.project?.name || task.project?.repository_url || 'Repository Scan',
          status: task.status,
          score: typeof task.quality_score === 'number' ? task.quality_score : null,
          issues: typeof (task as any).issues_count === 'number' ? (task as any).issues_count : 0,
          task,
        }));

        const instantRows: HistoryRow[] = instantEntries.map(entry => ({
          id: entry.id,
          type: 'instant',
          date: entry.created_at,
          source: `Instant (${entry.language || 'code'})`,
          status: 'completed',
          score: typeof entry.quality_score === 'number' ? entry.quality_score : null,
          issues: typeof entry.issues_count === 'number' ? entry.issues_count : 0,
          instant: entry,
        }));

        const merged = [...taskRows, ...instantRows].sort((a, b) => {
          const at = a.date ? new Date(a.date).getTime() : 0;
          const bt = b.date ? new Date(b.date).getTime() : 0;
          return bt - at;
        });

        setRows(merged);
      } catch (err) {
        console.warn('Could not fetch history', err);
      } finally {
        setLoading(false);
      }
    };

    void fetchHistory();
  }, []);

  const visibleRows = typeFilter === 'ALL' ? rows : rows.filter(r => r.type === typeFilter);

  const openHistoryItem = (row: HistoryRow) => {
    if (row.type === 'repository') {
      router.push(`/results/${row.id}`);
      return;
    }

    try {
      const parsed = row.instant?.analysis_result ? JSON.parse(row.instant.analysis_result) : {};
      const payload = {
        quality_score: row.instant?.quality_score ?? 0,
        analysis_time: row.instant?.analysis_time ?? 0,
        issues: Array.isArray(parsed?.issues) ? parsed.issues : [],
        source_code: '',
        language: row.instant?.language || 'unknown',
      };
      sessionStorage.setItem('instant_scan', JSON.stringify(payload));
      router.push('/results/instant');
    } catch (err) {
      console.warn('Could not open instant history item', err);
    }
  };

  const formatISTDateTime = (value: string) => {
    try {
      return new Date(value).toLocaleString([], {
        dateStyle: 'medium',
        timeStyle: 'medium',
      });
    } catch {
      return 'Unknown';
    }
  };

  return (
    <div className="max-w-6xl mx-auto p-8 space-y-8 animate-in fade-in slide-in-from-bottom-4 duration-500">
      <div className="space-y-2 mb-10">
        <h1 className="text-4xl font-extrabold font-syne text-[#00d4ff] flex items-center gap-3">
          <History className="w-8 h-8" /> Scan History
        </h1>
        <p className="text-[#8892a4] text-lg">Review past vulnerability scans and reports.</p>
      </div>

      <Card className="bg-[#12121a] border-[#1e1e2e]">
        <CardHeader>
          <CardTitle className="text-slate-100 text-lg">Recent Scans</CardTitle>
          <div className="flex gap-2 mt-3">
            {[
              { key: 'ALL', label: `All (${rows.length})` },
              { key: 'repository', label: `Repository (${rows.filter(r => r.type === 'repository').length})` },
              { key: 'instant', label: `Instant (${rows.filter(r => r.type === 'instant').length})` },
            ].map(item => {
              const active = typeFilter === item.key;
              return (
                <button
                  key={item.key}
                  type="button"
                  onClick={() => setTypeFilter(item.key as 'ALL' | 'repository' | 'instant')}
                  className={`px-3 py-1.5 rounded-full text-xs font-semibold border transition-colors ${active ? 'bg-[#00d4ff] text-black border-[#00d4ff]' : 'bg-transparent border-[#1e1e2e] text-[#8892a4] hover:border-[#00d4ff]/40'}`}
                >
                  {item.label}
                </button>
              );
            })}
          </div>
        </CardHeader>
        <CardContent className="p-0">
          {loading ? (
            <div className="flex justify-center p-12">
              <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-[#00d4ff]"></div>
            </div>
          ) : visibleRows.length === 0 ? (
            <div className="p-12 text-center text-[#8892a4]">No previous scans found for this filter.</div>
          ) : (
            <Table>
              <TableHeader className="bg-[#0a0a0f]">
                <TableRow className="border-[#1e1e2e] hover:bg-transparent">
                  <TableHead className="text-[#8892a4]">Date</TableHead>
                  <TableHead className="text-[#8892a4]">Type</TableHead>
                  <TableHead className="text-[#8892a4]">Source</TableHead>
                  <TableHead className="text-[#8892a4]">Status</TableHead>
                  <TableHead className="text-[#8892a4] text-right">Issues</TableHead>
                  <TableHead className="text-[#8892a4] text-right">Score</TableHead>
                  <TableHead className="text-[#8892a4]"></TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {visibleRows.map(row => {
                  let statusColor = 'border-[#00d4ff]/30 text-[#00d4ff]';
                  if (row.status === 'completed') statusColor = 'border-[#00ff88]/30 text-[#00ff88]';
                  if (row.status === 'failed') statusColor = 'border-[#ff2222]/30 text-[#ff2222]';

                  return (
                    <TableRow key={`${row.type}-${row.id}`} className="border-[#1e1e2e] hover:bg-[#1e1e2e]/50 cursor-pointer" onClick={() => openHistoryItem(row)}>
                      <TableCell className="text-slate-300">
                        {row.date ? formatISTDateTime(row.date) : 'Unknown'}
                      </TableCell>
                      <TableCell>
                        <Badge variant="outline" className={row.type === 'instant' ? 'border-[#ffaa00]/30 text-[#ffaa00]' : 'border-[#00d4ff]/30 text-[#00d4ff]'}>
                          {row.type === 'instant' ? 'Instant' : 'Repository'}
                        </Badge>
                      </TableCell>
                      <TableCell className="font-mono text-xs text-[#8892a4] max-w-[300px] truncate" title={row.source}>{row.source}</TableCell>
                      <TableCell>
                        <Badge variant="outline" className={`capitalize ${statusColor}`}>
                          {row.status}
                        </Badge>
                      </TableCell>
                      <TableCell className="text-right text-slate-300">{row.issues}</TableCell>
                      <TableCell className="text-right font-syne font-bold text-lg">
                        {row.score !== undefined && row.score !== null ? (
                          <span className={row.score >= 80 ? 'text-[#00ff88]' : row.score >= 50 ? 'text-[#ffaa00]' : 'text-[#ff2222]'}>
                            {row.score}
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
}