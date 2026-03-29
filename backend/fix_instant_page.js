const fs = require('fs');
const path = '/home/kethanvr/Documents/Main-Projects/bluewhale/bluewhale-ui/src/app/results/instant/page.tsx';

let content = `
'use client';

import { useEffect, useState } from 'react';
import { Card, CardContent, CardTitle, CardHeader, CardDescription } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from '@/components/ui/accordion';
import { ShieldAlert, ShieldCheck, Shield, Bug, ArrowLeft } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Issue } from '@/lib/api';
import { useRouter } from 'next/navigation';
import { PieChart, Pie, Cell, ResponsiveContainer, Tooltip as RechartsTooltip, Legend } from 'recharts';

export default function InstantResults() {
  const router = useRouter();
  const [data, setData] = useState<{ quality_score: number, issues: any[], analysis_time: number } | null>(null);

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
  const metricsColor = score >= 80 ? 'text-green-500' : score >= 50 ? 'text-orange-500' : 'text-red-500';
  
  // Clean up data points
  const issues = Array.isArray(data.issues) ? data.issues : (data as any).findings || [];
  
  // Calculate stats
  const criticalCount = issues.filter(i => (i.severity || '').toString().toUpperCase() === 'CRITICAL').length;
  const highCount = issues.filter(i => (i.severity || '').toString().toUpperCase() === 'HIGH').length;
  const mediumCount = issues.filter(i => (i.severity || '').toString().toUpperCase() === 'MEDIUM').length;
  const lowCount = issues.filter(i => (i.severity || '').toString().toUpperCase() === 'LOW').length;

  const chartData = [
    { name: 'Critical', value: criticalCount, color: '#ef4444' }, // red-500
    { name: 'High', value: highCount, color: '#f97316' },     // orange-500
    { name: 'Medium', value: mediumCount, color: '#eab308' }, // yellow-500
    { name: 'Low', value: lowCount, color: '#3b82f6' },       // blue-500
  ].filter(d => d.value > 0);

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
          <p className="text-muted-foreground mt-2 ml-14">Scan completed successfully in <b>{(data.analysis_time || 0).toFixed(2)}s</b></p>
        </div>
        <Button onClick={() => router.push('/')} variant="outline" className="border-border bg-card hover:bg-muted text-foreground font-semibold">
          Run Another Scan
        </Button>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        <Card className="bg-card border-border shadow-sm flex flex-col justify-center items-center p-6 transition-all hover:shadow-md">
          <CardTitle className="text-sm text-muted-foreground mb-4 uppercase tracking-widest font-semibold flex items-center gap-2">
            <Shield className="w-4 h-4"/> Security Score
          </CardTitle>
          <div className="relative flex items-center justify-center w-32 h-32">
            <svg className="w-full h-full transform -rotate-90">
              <circle cx="64" cy="64" r="56" stroke="currentColor" strokeWidth="12" fill="transparent" className="text-muted/30" />
              <circle cx="64" cy="64" r="56" stroke="currentColor" strokeWidth="12" fill="transparent" 
                strokeDasharray={351.8} strokeDashoffset={351.8 - (351.8 * score) / 100} 
                className={\`\${metricsColor} transition-all duration-1000 ease-out\`} 
              />
            </svg>
            <div className="absolute flex flex-col items-center justify-center">
              <span className={\`text-4xl font-black font-syne \${metricsColor}\`}>{score}</span>
            </div>
          </div>
        </Card>

        <Card className="bg-card border-border shadow-sm p-6 col-span-1 md:col-span-2 flex flex-col md:flex-row items-center gap-8 transition-all hover:shadow-md">
          <div className="flex-1 space-y-4 w-full">
            <CardTitle className="text-sm text-muted-foreground uppercase tracking-widest font-semibold">Risk Distribution</CardTitle>
            {chartData.length > 0 ? (
               <div className="grid grid-cols-2 gap-4">
                 <div className="bg-red-500/10 border border-red-500/20 p-4 rounded-lg text-center">
                    <p className="text-3xl font-bold text-red-500">{criticalCount}</p>
                    <p className="text-xs text-red-500/80 uppercase font-semibold mt-1">Critical</p>
                 </div>
                 <div className="bg-orange-500/10 border border-orange-500/20 p-4 rounded-lg text-center">
                    <p className="text-3xl font-bold text-orange-500">{highCount}</p>
                    <p className="text-xs text-orange-500/80 uppercase font-semibold mt-1">High</p>
                 </div>
               </div>
            ) : (
                <div className="bg-green-500/10 border border-green-500/20 p-6 rounded-lg flex items-center justify-center gap-3">
                   <ShieldCheck className="w-8 h-8 text-green-500" />
                   <div className="text-left">
                     <p className="font-bold text-green-600">Zero Issues Found</p>
                     <p className="text-xs text-green-600/80">Code passes all checks</p>
                   </div>
                </div>
            )}
          </div>
          
          {chartData.length > 0 && (
            <div className="w-full md:w-48 h-48">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={chartData}
                    innerRadius={45}
                    outerRadius={70}
                    paddingAngle={3}
                    dataKey="value"
                    stroke="none"
                  >
                    {chartData.map((entry, index) => (
                      <Cell key={\`cell-\${index}\`} fill={entry.color} />
                    ))}
                  </Pie>
                  <RechartsTooltip 
                    contentStyle={{ backgroundColor: 'var(--card)', borderColor: 'var(--border)', color: 'var(--foreground)', borderRadius: '8px' }}
                    itemStyle={{ color: 'var(--foreground)' }}
                  />
                </PieChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>
      </div>

      <div className="space-y-6 mt-8">
        <h2 className="text-2xl font-bold font-syne text-foreground flex items-center gap-3 border-b border-border pb-4">
          <ShieldAlert className="w-6 h-6 text-primary"/> Detailed Findings
        </h2>

        {issues.length === 0 ? (
          <Card className="bg-card border-border shadow-sm">
            <CardContent className="flex flex-col items-center justify-center p-16 text-center text-muted-foreground">
              <div className="p-6 bg-green-500/10 rounded-full mb-6">
                 <ShieldCheck className="w-16 h-16 text-green-500" />
              </div>
              <h3 className="text-2xl font-bold text-foreground mb-2">Clean Codebase</h3>
              <p className="text-lg">No errors, logic flaws, or security vulnerabilities were detected.</p>
            </CardContent>
          </Card>
        ) : (
          <Accordion type="multiple" defaultValue={["item-0"]} className="w-full space-y-3">
            {issues.map((issue, i) => (
              <AccordionItem value={\`item-\${i}\`} key={i} className="border border-border bg-card rounded-xl px-2 shadow-sm overflow-hidden data-[state=open]:border-primary/30 transition-all">
                <AccordionTrigger className="hover:no-underline px-4 py-5 text-left">
                  <div className="flex items-center gap-4 w-full pr-4">
                    <Badge variant="outline" className={\`
                      px-3 py-1 text-xs font-bold font-mono tracking-widest
                      \${issue.severity?.toUpperCase() === 'CRITICAL' ? 'bg-red-500/10 text-red-600 border-red-500/30' : ''}
                      \${issue.severity?.toUpperCase() === 'HIGH' ? 'bg-orange-500/10 text-orange-600 border-orange-500/30' : ''}
                      \${issue.severity?.toUpperCase() === 'MEDIUM' ? 'bg-yellow-500/10 text-yellow-600 border-yellow-500/30' : ''}
                      \${issue.severity?.toUpperCase() === 'LOW' ? 'bg-blue-500/10 text-blue-600 border-blue-500/30' : ''}
                    \`}>
                      {issue.severity?.toUpperCase() || 'INFO'}
                    </Badge>
                    <span className="flex-1 font-semibold text-foreground text-lg truncate pr-4">{issue.title || issue.category || 'Issue Found'}</span>
                    {(issue.line_number || issue.line) && (
                      <span className="text-xs font-mono text-muted-foreground bg-muted px-2 py-1 rounded-md border border-border shrink-0">
                        Line: {issue.line_number || issue.line}
                      </span>
                    )}
                  </div>
                </AccordionTrigger>
                <AccordionContent className="px-6 pb-6 pt-4 bg-muted/20 border-t border-border mt-2">
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                    <div className="space-y-4">
                       <div>
                          <p className="text-xs font-semibold uppercase tracking-wider text-muted-foreground mb-2">Description</p>
                          <p className="text-sm text-foreground leading-relaxed bg-card p-4 rounded-lg border border-border/50">{issue.description}</p>
                       </div>
                    </div>
                    <div className="space-y-4">
                      {(issue.remediation || issue.fix_suggestion) && (
                        <div>
                           <p className="text-xs font-semibold uppercase tracking-wider text-green-600 mb-2 flex items-center gap-1">
                             <ShieldCheck className="w-3 h-3" /> Recommended Fix
                           </p>
                           <div className="bg-green-500/5 border border-green-500/20 p-4 rounded-lg">
                             <p className="text-sm font-mono text-green-700/90 whitespace-pre-wrap">{issue.remediation || issue.fix_suggestion}</p>
                           </div>
                        </div>
                      )}
                      {issue.file_path && (
                         <div>
                            <p className="text-xs font-semibold uppercase tracking-wider text-muted-foreground mb-2">Location</p>
                            <p className="text-xs font-mono bg-card px-3 py-2 rounded-md border border-border/50 text-muted-foreground break-all">
                              {issue.file_path}
                            </p>
                         </div>
                      )}
                    </div>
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
`;

fs.writeFileSync(path, content.trim());
