'use client';

import { useState, useEffect } from 'react';
import { useRouter } from 'next/navigation';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import { Textarea } from '@/components/ui/textarea';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { createProject, startScan, getRecentTasks, scanInstantContext, Task, getConfig, getInstantHistory, InstantAnalysis } from '@/lib/api';
import { GitBranch, Upload, Code2, Play, Activity, FileText } from 'lucide-react';

const DEFAULT_DAILY_TOKEN_BUDGET = 1_000_000;

function getISTDateKey() {
  return new Date().toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' });
}

type RecentScanItem = {
  id: string;
  type: 'repository' | 'instant';
  status: string;
  score: number | null;
  source: string;
  errorMessage?: string;
  date: string;
  task?: Task;
  instant?: InstantAnalysis;
};

function formatISTDateTime(value?: string) {
  if (!value) return 'Unknown';
  return new Date(value).toLocaleString('en-IN', {
    timeZone: 'Asia/Kolkata',
    dateStyle: 'medium',
    timeStyle: 'short',
  });
}

export default function Home() {
  const router = useRouter();
  const [url, setUrl] = useState('');
  const [branch, setBranch] = useState('main');
  const [code, setCode] = useState('');
  const [language, setLanguage] = useState('javascript');
  const [loading, setLoading] = useState(false);
  const [loadingStep, setLoadingStep] = useState(0);
  const [error, setError] = useState('');
  const [recentScans, setRecentScans] = useState<RecentScanItem[]>([]);
  const [savedProvider, setSavedProvider] = useState('gemini');
  const [estimatedTokenUsed, setEstimatedTokenUsed] = useState(0);
  const [tokenBudget, setTokenBudget] = useState(DEFAULT_DAILY_TOKEN_BUDGET);

  useEffect(() => {
    let interval: NodeJS.Timeout;
    if (loading) {
      setLoadingStep(0);
      interval = setInterval(() => {
        setLoadingStep(prev => (prev < 4 ? prev + 1 : prev));
      }, 2500);
    }
    return () => clearInterval(interval);
  }, [loading]);

  useEffect(() => {
    Promise.all([getRecentTasks(5), getConfig(), getInstantHistory(100)])
      .then(([tasks, config, instantHistory]) => {
        const taskItems: RecentScanItem[] = tasks.map((task) => ({
          id: task.id,
          type: 'repository',
          status: task.status,
          score: typeof task.quality_score === 'number' ? task.quality_score : null,
          source: task.project?.name || task.project?.repository_url || task.id,
          errorMessage: task.error_message,
          date: task.started_at || task.completed_at || '',
          task,
        }));

        const instantItems: RecentScanItem[] = instantHistory.slice(0, 20).map((item) => ({
          id: item.id,
          type: 'instant',
          status: 'completed',
          score: typeof item.quality_score === 'number' ? item.quality_score : null,
          source: `Instant (${item.language || 'code'})`,
          date: item.created_at,
          instant: item,
        }));

        const merged = [...taskItems, ...instantItems]
          .sort((a, b) => new Date(b.date || 0).getTime() - new Date(a.date || 0).getTime())
          .slice(0, 8);

        setRecentScans(merged);
        if (config?.llmConfig?.llmProvider) {
          setSavedProvider(config.llmConfig.llmProvider);
        }

        const historyEstimate = instantHistory.reduce((acc, item) => {
          const outputChars = (item.analysis_result || '').length;
          return acc + Math.round(outputChars / 4);
        }, 0);

        const dayKey = getISTDateKey();
        const localBucketKey = `bw_token_used_${dayKey}`;
        const localEstimate = Number(localStorage.getItem(localBucketKey) || '0');
        setEstimatedTokenUsed(Math.max(historyEstimate, localEstimate));

        const storedBudget = Number(localStorage.getItem('bw_token_free_tier_budget') || DEFAULT_DAILY_TOKEN_BUDGET);
        if (!Number.isNaN(storedBudget) && storedBudget > 0) {
          setTokenBudget(storedBudget);
        }
      })
      .catch(console.warn);
  }, []);

  const addEstimatedTokenUsage = (inputChars: number, outputChars: number) => {
    const estimated = Math.max(1, Math.round((inputChars + outputChars) / 4));
    const dayKey = getISTDateKey();
    const bucketKey = `bw_token_used_${dayKey}`;
    const current = Number(localStorage.getItem(bucketKey) || '0');
    const next = current + estimated;
    localStorage.setItem(bucketKey, String(next));
    setEstimatedTokenUsed((prev) => Math.max(prev, next));
  };

  const openRecentScan = (scan: RecentScanItem) => {
    if (scan.type === 'repository') {
      router.push(`/results/${scan.id}`);
      return;
    }

    try {
      const parsed = scan.instant?.analysis_result ? JSON.parse(scan.instant.analysis_result) : {};
      const payload = {
        quality_score: scan.instant?.quality_score ?? 0,
        analysis_time: scan.instant?.analysis_time ?? 0,
        issues: Array.isArray(parsed?.issues) ? parsed.issues : [],
        source_code: '',
        language: scan.instant?.language || 'unknown',
      };
      sessionStorage.setItem('instant_scan', JSON.stringify(payload));
      router.push('/results/instant');
    } catch (e) {
      console.warn('Could not open instant scan', e);
    }
  };

  const handleRepoScan = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!url) return;
    setLoading(true);
    setError('');

    try {
      const project = await createProject({
        name: url.split('/').pop() || 'new-project',
        source_type: 'repository',
        repository_url: url,
        repository_type: 'github',
        default_branch: branch,
      });

      const task = await startScan(project.id!);
      router.push(`/scan/${task.task_id || task.id}`); // Depending on backend response
    } catch (err: any) {
      setError(err.message || 'Error occurred');
      setLoading(false);
    }
  };

  
  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = async (event) => {
      const text = event.target?.result as string;
      // Re-use logic for instant scan
      setLoading(true);
      setError('');
      try {
        const result = await scanInstantContext(text, file.name.split('.').pop() || 'unknown');
        const payload = {
          ...result,
          source_code: text,
          language: file.name.split('.').pop() || 'unknown',
        };
        addEstimatedTokenUsage(text.length, JSON.stringify(result).length);
        sessionStorage.setItem('instant_scan', JSON.stringify(payload));
        router.push('/results/instant');
      } catch (err: any) {
        setError(err.message || 'Error occurred during scan');
      } finally {
        setLoading(false);
      }
    };
    reader.readAsText(file);
  };

  const handleCodeScan = async () => {
    if (!code) return;
    setLoading(true);
    setError('');

    try {
      const result = await scanInstantContext(code, language);
      const payload = {
        ...result,
        source_code: code,
        language,
      };
      addEstimatedTokenUsage(code.length, JSON.stringify(result).length);
      // For instant scan, we might redirect to a generic result page or store in state
      // We will pass the data via state or query to a new route, but for now fallback logic:
      sessionStorage.setItem('instant_scan', JSON.stringify(payload));
      router.push(`/results/instant`); 
    } catch (err: any) {
      setError(err.message || 'Error occurred');
      setLoading(false);
    }
  };

  return (
    <div className="max-w-6xl mx-auto p-8 space-y-8">
      <div className="space-y-2 mt-4 mb-10">
        <h1 className="text-4xl font-extrabold font-syne text-primary">Find vulnerabilities before they find you</h1>
        <p className="text-muted-foreground text-lg">Instant AI-powered security analysis for your codebase.</p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
        <div className="lg:col-span-2 space-y-6">
          
          {loading ? (
            <Card className="bg-card text-card-foreground border-border min-h-[400px] flex flex-col items-center justify-center p-8 space-y-6">
              <div className="relative w-24 h-24 flex items-center justify-center">
                <div className="absolute inset-0 border-t-2 border-primary rounded-full animate-spin"></div>
                <div className="absolute inset-2 border-r-2 border-primary/50 rounded-full animate-spin" style={{ animationDirection: 'reverse', animationDuration: '1.5s' }}></div>
                <Code2 className="w-8 h-8 text-primary animate-pulse" />
              </div>
              <div className="text-center space-y-2">
                <h3 className="text-xl font-bold font-syne text-foreground tracking-wide">
                  {loadingStep === 0 && "Parsing source code..."}
                  {loadingStep === 1 && "Constructing AST mapping..."}
                  {loadingStep === 2 && "Analyzing context against security rules..."}
                  {loadingStep === 3 && "Running LLM vulnerability checks..."}
                  {loadingStep === 4 && "Finalizing report..."}
                </h3>
                <p className="text-sm text-muted-foreground animate-pulse">This operation usually takes 1-3 minutes depending on model...</p>
              </div>
              <div className="w-full max-w-md bg-muted rounded-full h-2 mt-4 overflow-hidden">
                <div 
                  className="bg-primary h-2 rounded-full transition-all duration-1000 ease-in-out" 
                  style={{ width: `${(loadingStep + 1) * 20}%` }}
                ></div>
              </div>
            </Card>
          ) : (
            <Tabs defaultValue="github" className="w-full">

            <TabsList className="grid w-full grid-cols-3 bg-card text-card-foreground">
              <TabsTrigger value="github" className="data-[state=active]:bg-muted data-[state=active]:text-primary"><GitBranch className="w-4 h-4 mr-2" /> GitHub</TabsTrigger>
              <TabsTrigger value="file" className="data-[state=active]:bg-muted data-[state=active]:text-primary"><Upload className="w-4 h-4 mr-2" /> Single File</TabsTrigger>
              <TabsTrigger value="code" className="data-[state=active]:bg-muted data-[state=active]:text-primary"><Code2 className="w-4 h-4 mr-2" /> Paste Code</TabsTrigger>
            </TabsList>
            
            <TabsContent value="github" className="mt-4">
              <Card className="bg-card text-card-foreground border-border">
                <CardHeader>
                  <CardTitle>Scan Git Repository</CardTitle>
                  <CardDescription>Enter a public GitHub repository URL to scan</CardDescription>
                </CardHeader>
                <CardContent>
                  <form onSubmit={handleRepoScan} className="space-y-4">
                    <div className="space-y-2">
                      <label className="text-sm text-muted-foreground">Repository URL</label>
                      <Input 
                        placeholder="https://github.com/username/repo" 
                        value={url} 
                        onChange={(e) => setUrl(e.target.value)} 
                        className="bg-background border-border text-foreground"
                        required
                      />
                    </div>
                    <div className="space-y-2">
                      <label className="text-sm text-muted-foreground">Branch</label>
                      <Input 
                        placeholder="main" 
                        value={branch} 
                        onChange={(e) => setBranch(e.target.value)} 
                        className="bg-background border-border text-foreground"
                      />
                    </div>
                    {error && <p className="text-red-600 text-sm">{error}</p>}
                    <p className="text-xs text-muted-foreground text-center mb-4">
              Using active LLM provider: <span className="text-[#00d4ff] uppercase font-bold">{savedProvider}</span>
            </p>
            <Button type="submit" disabled={loading} className="w-full bg-primary hover:bg-primary/90 text-primary-foreground font-semibold">
                      {loading ? 'Initializing...' : <><Play className="w-4 h-4 mr-2" /> Start Security Scan</>}
                    </Button>
                  </form>
                </CardContent>
              </Card>
            </TabsContent>

            <TabsContent value="code" className="mt-4">
              <Card className="bg-card text-card-foreground border-border">
                <CardHeader>
                  <CardTitle>Instant Code Scan</CardTitle>
                  <CardDescription>Paste any code snippet for immediate universal analysis</CardDescription>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="space-y-2">
                    <Textarea 
                      placeholder="Paste your code here irrespective of language..." 
                      className="min-h-[200px] font-mono text-sm bg-background border-border text-foreground"
                      value={code}
                      onChange={(e) => setCode(e.target.value)}
                    />
                  </div>
                  {error && <p className="text-red-600 text-sm">{error}</p>}
                  <Button disabled={loading || !code} onClick={handleCodeScan} className="w-full bg-primary hover:bg-primary/90 text-primary-foreground font-semibold">
                    {loading ? 'Analyzing...' : <><Play className="w-4 h-4 mr-2" /> Start Security Scan</>}
                  </Button>
                </CardContent>
              </Card>
            </TabsContent>

            <TabsContent value="file" className="mt-4">
              <Card className="bg-card text-card-foreground border-border">
                <CardHeader>
                  <CardTitle>Upload File</CardTitle>
                  <CardDescription>Select a single source code file for immediate risk assessment</CardDescription>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="border-2 border-dashed border-border rounded-lg p-10 flex flex-col items-center justify-center text-center space-y-4 bg-muted/30">
                    <div className="p-3 bg-muted rounded-full">
                      <FileText className="w-8 h-8 text-primary" />
                    </div>
                    <div className="space-y-1">
                      <p className="font-medium">Click to upload a file</p>
                      <p className="text-xs text-muted-foreground">Any text-based code file works.</p>
                    </div>
                    <label htmlFor="file-upload" className="cursor-pointer inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring disabled:pointer-events-none disabled:opacity-50 bg-primary text-primary-foreground shadow hover:bg-primary/90 h-9 px-4 py-2">
                      Start Security Scan
                    </label>
                    <input id="file-upload" type="file" className="hidden" onChange={handleFileUpload} />
                  </div>
                  {error && <p className="text-red-600 text-sm text-center">{error}</p>}
                  {loading && <p className="text-center text-sm text-muted-foreground animate-pulse">Uploading and Analyzing...</p>}
                </CardContent>
              </Card>
            </TabsContent>

          </Tabs>
          )}
        </div>

        <div className="space-y-6">
          <Card className="bg-card text-card-foreground border-border">
            <CardHeader className="pb-3">
              <CardTitle className="text-lg flex items-center gap-2"><Activity className="w-5 h-5"/> API Token Usage</CardTitle>
              <CardDescription>Estimated daily usage in IST timezone.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid grid-cols-2 gap-3">
                <div className="rounded-lg border border-[#1e1e2e] bg-[#0a0a0f] p-3">
                  <p className="text-xs uppercase tracking-wider text-[#8892a4]">Used</p>
                  <p className="text-2xl font-bold text-[#00d4ff]">{estimatedTokenUsed.toLocaleString('en-IN')}</p>
                </div>
                <div className="rounded-lg border border-[#1e1e2e] bg-[#0a0a0f] p-3">
                  <p className="text-xs uppercase tracking-wider text-[#8892a4]">Left</p>
                  <p className="text-2xl font-bold text-[#00ff88]">{Math.max(0, tokenBudget - estimatedTokenUsed).toLocaleString('en-IN')}</p>
                </div>
              </div>
              <p className="text-xs text-[#8892a4]">
                Active provider: <span className="uppercase text-[#00d4ff] font-semibold">{savedProvider}</span><br/>
                Open <span className="text-slate-100">Settings</span> from sidebar to change provider and daily budget.
              </p>
            </CardContent>
          </Card>

          <Card className="bg-card text-card-foreground border-border">
            <CardHeader className="pb-3">
              <CardTitle className="text-lg">Recent Scans</CardTitle>
            </CardHeader>
            <CardContent>
              {recentScans.length === 0 ? (
                <p className="text-sm text-muted-foreground">No recent scans found.</p>
              ) : (
                <div className="space-y-3">
                  {recentScans.map((scan) => {
                    const scoreText = scan.score !== null ? `${Math.round(scan.score)}/100` : scan.status;
                    const scoreClass = scan.status === 'completed'
                      ? 'bg-green-100 text-green-700'
                      : scan.status === 'failed'
                        ? 'bg-red-100 text-red-700'
                        : 'bg-primary/10 text-primary';

                    return (
                    <div key={`${scan.type}-${scan.id}`} className="flex justify-between items-center p-2 hover:bg-muted rounded-md cursor-pointer transition-colors border border-transparent hover:border-border group" onClick={() => openRecentScan(scan)}>
                      <div className="truncate flex-1 pr-2">
                        <div className="flex items-center gap-2">
                          <p className="text-sm font-medium truncate" title={scan.id}>{scan.source}</p>
                          <span className={`text-[10px] px-1.5 py-0.5 rounded border ${scan.type === 'instant' ? 'border-[#ffaa00]/30 text-[#ffaa00]' : 'border-[#00d4ff]/30 text-[#00d4ff]'}`}>
                            {scan.type === 'instant' ? 'INSTANT' : 'REPOSITORY'}
                          </span>
                        </div>
                        <div className="flex items-center gap-2">
                          <p className="text-xs text-muted-foreground capitalize">{scan.status}</p>
                          <p className="text-xs text-muted-foreground">{formatISTDateTime(scan.date)}</p>
                          {scan.status === 'failed' && scan.errorMessage && (
                            <p className="text-xs text-red-500 truncate" title={scan.errorMessage}>- {scan.errorMessage}</p>
                          )}
                        </div>
                      </div>
                      <div className="text-right shrink-0">
                        <span className={`text-xs px-2 py-1 rounded-full ${scoreClass}`}>
                          {scoreText}
                        </span>
                      </div>
                    </div>
                  );})}

                </div>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
