'use client';

import { useEffect, useState } from 'react';
import { Card, CardContent, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from '@/components/ui/accordion';
import { ShieldAlert, ShieldCheck } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Issue } from '@/lib/api';
import { useRouter } from 'next/navigation';

export default function InstantResults() {
  const router = useRouter();
  const [data, setData] = useState<{ quality_score: number, issues: Issue[], analysis_time: number } | null>(null);

  useEffect(() => {
    const stored = sessionStorage.getItem('instant_scan');
    if (stored) {
      setData(JSON.parse(stored));
    } else {
      router.push('/');
    }
  }, [router]);

  if (!data) return null;

  const score = data.quality_score;
  const metricsColor = score >= 80 ? 'text-[#00ff88]' : score >= 50 ? 'text-[#ffaa00]' : 'text-[#ff2222]';

  return (
    <div className="max-w-6xl mx-auto p-8 space-y-8">
      <div className="flex justify-between items-center">
        <div>
          <h1 className="text-3xl font-bold font-syne flex items-center gap-3">
            <span className="text-3xl">🐋</span> Instant Code Analysis
          </h1>
          <p className="text-[#8892a4] mt-1">Scan completed in {data.analysis_time.toFixed(2)}s</p>
        </div>
        <Button onClick={() => router.push('/')} variant="outline" className="border-[#1e1e2e] bg-[#12121a] hover:bg-[#1e1e2e] text-slate-200">
          New Scan
        </Button>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <Card className="bg-[#12121a] border-[#1e1e2e] text-center p-6 flex flex-col justify-center items-center">
          <CardTitle className="text-sm text-[#8892a4] mb-2 uppercase tracking-wider">Quality Score</CardTitle>
          <div className={`text-5xl font-black font-syne ${metricsColor}`}>{score}</div>
        </Card>
        <Card className="bg-[#12121a] border-[#1e1e2e] text-center p-6 flex flex-col justify-center items-center col-span-2">
          <CardTitle className="text-sm text-[#8892a4] mb-2 uppercase tracking-wider">Summary</CardTitle>
          <div className="text-lg text-slate-200">
            Found <span className="font-bold text-[#ff2222]">{data.issues.filter(i => i.severity === 'CRITICAL').length} Critical</span>, <span className="font-bold text-[#ffaa00]">{data.issues.filter(i => i.severity === 'HIGH').length} High</span> vulnerabilities.
          </div>
        </Card>
      </div>

      <div className="space-y-4">
        <h2 className="text-2xl font-bold font-syne text-[#00d4ff] flex items-center gap-2">
          <ShieldAlert className="w-6 h-6"/> Identified Vulnerabilities
        </h2>

        {data.issues.length === 0 ? (
          <Card className="bg-[#12121a] border-[#1e1e2e]">
            <CardContent className="flex flex-col items-center justify-center p-12 text-center text-[#8892a4]">
              <ShieldCheck className="w-12 h-12 text-[#00ff88] mb-4" />
              <p className="text-lg">No vulnerabilities found. Code is secure!</p>
            </CardContent>
          </Card>
        ) : (
          <Accordion type="single" collapsible className="w-full space-y-2">
            {data.issues.map((issue, i) => (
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
                    <span className="text-xs font-mono text-[#8892a4] border border-[#1e1e2e] bg-[#0a0a0f] px-2 py-1 rounded">
                      Line: {issue.line_number}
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
