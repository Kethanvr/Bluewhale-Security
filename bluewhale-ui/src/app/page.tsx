'use client';

import { useState, useEffect } from 'react';
import { useRouter } from 'next/navigation';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import { Textarea } from '@/components/ui/textarea';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { createProject, startScan, getRecentTasks, scanInstantContext, Task, getConfig, updateConfig } from '@/lib/api';
import { GitBranch, Upload, Code2, Play, Settings, Eye, EyeOff, FileText } from 'lucide-react';

export default function Home() {
  const router = useRouter();
  const [url, setUrl] = useState('');
  const [branch, setBranch] = useState('main');
  const [code, setCode] = useState('');
  const [language, setLanguage] = useState('javascript');
  const [loading, setLoading] = useState(false);
  const [loadingStep, setLoadingStep] = useState(0);
  const [error, setError] = useState('');
  const [recentTasks, setRecentTasks] = useState<Task[]>([]);

  // Config State
  const [provider, setProvider] = useState('gemini');
  const [savedProvider, setSavedProvider] = useState('gemini');
  const [geminiKey, setGeminiKey] = useState('');
  const [showKey, setShowKey] = useState(false);
  const [geminiModel, setGeminiModel] = useState('gemini-2.5-flash');
  const [ollamaUrl, setOllamaUrl] = useState('http://localhost:11434');
  const [ollamaModel, setOllamaModel] = useState('ollama/qwen2.5-coder:7b');
  const [configSaving, setConfigSaving] = useState(false);
  const [configError, setConfigError] = useState('');
  const [configSuccess, setConfigSuccess] = useState(false);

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
    getRecentTasks(5).then(setRecentTasks).catch(console.warn);
    getConfig().then(data => {
      if (data && data.llmConfig) {
        setProvider(data.llmConfig.llmProvider || 'gemini');
        setSavedProvider(data.llmConfig.llmProvider || 'gemini');
        setSavedProvider(data.llmConfig.llmProvider || 'gemini');
        if (data.llmConfig.geminiApiKey) setGeminiKey(data.llmConfig.geminiApiKey);
        if (data.llmConfig.ollamaBaseUrl) setOllamaUrl(data.llmConfig.ollamaBaseUrl);
        if (data.llmConfig.llmProvider === 'gemini' && data.llmConfig.llmModel) setGeminiModel(data.llmConfig.llmModel);
        if (data.llmConfig.llmProvider === 'ollama' && data.llmConfig.llmModel) setOllamaModel(data.llmConfig.llmModel);
      }
    }).catch(console.warn);
  }, []);

  const handleSaveConfig = async () => {
    setConfigSaving(true);
    setConfigError('');
    setConfigSuccess(false);
    try {
      const payload: any = {
        llmConfig: { llmProvider: provider }
      };
      if (provider === 'gemini') {
        payload.llmConfig.geminiApiKey = geminiKey;
        payload.llmConfig.llmApiKey = geminiKey;
        payload.llmConfig.llmModel = geminiModel;
        // explicitly clear base url to prevent litellm proxying gemini calls
        payload.llmConfig.llmBaseUrl = "";
        payload.llmConfig.ollamaBaseUrl = "";
      } else if (provider === 'ollama') {
        payload.llmConfig.ollamaBaseUrl = ollamaUrl;
        payload.llmConfig.llmBaseUrl = ollamaUrl;
        payload.llmConfig.llmModel = ollamaModel;
        // explicitly clear gemini key when using ollama
        payload.llmConfig.geminiApiKey = "";
        payload.llmConfig.llmApiKey = "";
      }
      
      await updateConfig(payload);
      setConfigSuccess(true);
      setSavedProvider(provider);
      setSavedProvider(provider);
      setTimeout(() => setConfigSuccess(false), 3000);
    } catch (e: any) {
      setConfigError(e.message);
    } finally {
      setConfigSaving(false);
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
        sessionStorage.setItem('instant_scan', JSON.stringify(result));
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
      // For instant scan, we might redirect to a generic result page or store in state
      // We will pass the data via state or query to a new route, but for now fallback logic:
      sessionStorage.setItem('instant_scan', JSON.stringify(result));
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
              {provider !== savedProvider && <span className="text-[#ffaa00] ml-2">(Unsaved changes in configuration tab)</span>}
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
              <CardTitle className="text-lg flex items-center gap-2"><Settings className="w-5 h-5"/> Configuration</CardTitle>
              <CardDescription>Configure your LLM provider for analysis.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="flex gap-2">
                <Button 
                  variant={provider === 'gemini' ? 'default' : 'outline'} 
                  onClick={() => setProvider('gemini')}
                  className={provider === 'gemini' ? 'bg-primary text-primary-foreground hover:bg-primary/90' : 'border-border bg-background text-muted-foreground'}
                  size="sm"
                >
                  Google Gemini
                </Button>
                <Button 
                  variant={provider === 'ollama' ? 'default' : 'outline'} 
                  onClick={() => setProvider('ollama')}
                  className={provider === 'ollama' ? 'bg-primary text-primary-foreground hover:bg-primary/90' : 'border-border bg-background text-muted-foreground'}
                  size="sm"
                >
                  Local Ollama
                </Button>
              </div>

              {provider === 'gemini' && (
                <div className="space-y-4">
                  <div className="space-y-2">
                    <label className="text-sm text-muted-foreground">Gemini API Key</label>
                    <div className="relative">
                      <Input 
                        type={showKey ? "text" : "password"}
                        placeholder="AIza..." 
                        value={geminiKey} 
                        onChange={(e) => setGeminiKey(e.target.value)} 
                        className="bg-background border-border text-foreground pr-10"
                      />
                      <button 
                        type="button" 
                        onClick={() => setShowKey(!showKey)} 
                        className="absolute right-3 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground"
                      >
                        {showKey ? <EyeOff size={16} /> : <Eye size={16} />}
                      </button>
                    </div>
                    <p className="text-xs text-muted-foreground">Get your key from Google AI Studio.</p>
                  </div>
                  <div className="space-y-2">
                    <label className="text-sm text-muted-foreground">Model Name</label>
                    <Input 
                      placeholder="gemini-2.5-flash" 
                      value={geminiModel} 
                      onChange={(e) => setGeminiModel(e.target.value)} 
                      className="bg-background border-border text-foreground"
                    />
                  </div>
                </div>
              )}

              {provider === 'ollama' && (
                <div className="space-y-2">
                  <div className="p-3 bg-muted/50 border border-border rounded-md text-sm text-muted-foreground mb-3">
                    <p className="font-medium text-foreground mb-1">Make sure Ollama is running:</p>
                    <code className="bg-black px-2 py-1 rounded text-primary">ollama run qwen2.5-coder:7b</code>
                  </div>
                  <label className="text-sm text-muted-foreground">Ollama Base URL</label>
                  <Input 
                    placeholder="http://localhost:11434" 
                    value={ollamaUrl} 
                    onChange={(e) => setOllamaUrl(e.target.value)} 
                    className="bg-background border-border text-foreground mb-2"
                  />
                  <label className="text-sm text-muted-foreground">Model Name</label>
                  <Input 
                    placeholder="ollama/qwen2.5-coder:7b" 
                    value={ollamaModel} 
                    onChange={(e) => setOllamaModel(e.target.value)} 
                    className="bg-background border-border text-foreground"
                  />
                </div>
              )}

              {configError && <p className="text-red-600 text-xs">{configError}</p>}
              {configSuccess && <p className="text-green-600 text-xs">Configuration saved successfully!</p>}
              
              <Button 
                onClick={handleSaveConfig} 
                disabled={configSaving} 
                className="w-full bg-muted border border-border hover:bg-muted/80 text-foreground"
                size="sm"
              >
                {configSaving ? 'Saving...' : 'Save Configuration'}
              </Button>
            </CardContent>
          </Card>

          <Card className="bg-card text-card-foreground border-border">
            <CardHeader className="pb-3">
              <CardTitle className="text-lg">Recent Scans</CardTitle>
            </CardHeader>
            <CardContent>
              {recentTasks.length === 0 ? (
                <p className="text-sm text-muted-foreground">No recent scans found.</p>
              ) : (
                <div className="space-y-3">
                  {recentTasks.map(task => {
                    let taskName = task.id.split('-')[0];
                    if (task.project) {
                      if (task.project.repository_url) {
                        try {
                          const url = new URL(task.project.repository_url);
                          const parts = url.pathname.split('/').filter(Boolean);
                          if (parts.length >= 2) taskName = parts[0] + '/' + parts[1];
                          else taskName = url.hostname;
                        } catch (e) {
                          taskName = task.project.name || taskName;
                        }
                      } else if (task.project.name) {
                        taskName = task.project.name;
                      }
                    }

                    return (
                    <div key={task.id} className="flex justify-between items-center p-2 hover:bg-muted rounded-md cursor-pointer transition-colors border border-transparent hover:border-border group" onClick={() => router.push(`/scan/${task.id}`)}>
                      <div className="truncate flex-1 pr-2">
                        <p className="text-sm font-medium truncate" title={task.id}>{taskName}</p>
                        <div className="flex items-center gap-2">
                          <p className="text-xs text-muted-foreground capitalize">{task.status}</p>
                          {task.status === 'failed' && task.error_message && (
                            <p className="text-xs text-red-500 truncate" title={task.error_message}>- {task.error_message}</p>
                          )}
                        </div>
                      </div>
                      <div className="text-right shrink-0">
                        <span className={`text-xs px-2 py-1 rounded-full ${task.status === 'completed' ? 'bg-green-100 text-green-700' : task.status === 'failed' ? 'bg-red-100 text-red-700' : 'bg-primary/10 text-primary'}`}>
                          {task.quality_score ? `${task.quality_score}/100` : task.status}
                        </span>
                      </div>
                    </div>
                  )})}

                </div>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
