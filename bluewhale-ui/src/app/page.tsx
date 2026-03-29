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
import { GitBranch, Upload, Code2, Play, Settings } from 'lucide-react';

export default function Home() {
  const router = useRouter();
  const [url, setUrl] = useState('');
  const [branch, setBranch] = useState('main');
  const [code, setCode] = useState('');
  const [language, setLanguage] = useState('javascript');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [recentTasks, setRecentTasks] = useState<Task[]>([]);

  // Config State
  const [provider, setProvider] = useState('gemini');
  const [geminiKey, setGeminiKey] = useState('');
  const [geminiModel, setGeminiModel] = useState('gemini-2.5-flash');
  const [ollamaUrl, setOllamaUrl] = useState('http://localhost:11434');
  const [ollamaModel, setOllamaModel] = useState('ollama/qwen2.5-coder:7b');
  const [configSaving, setConfigSaving] = useState(false);
  const [configError, setConfigError] = useState('');
  const [configSuccess, setConfigSuccess] = useState(false);

  useEffect(() => {
    getRecentTasks(5).then(setRecentTasks).catch(console.warn);
    getConfig().then(data => {
      if (data && data.llmConfig) {
        setProvider(data.llmConfig.llmProvider || 'gemini');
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
      } else if (provider === 'ollama') {
        payload.llmConfig.ollamaBaseUrl = ollamaUrl;
        payload.llmConfig.llmBaseUrl = ollamaUrl;
        payload.llmConfig.llmModel = ollamaModel;
      }
      
      await updateConfig(payload);
      setConfigSuccess(true);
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
        <h1 className="text-4xl font-extrabold font-syne text-[#00d4ff]">Find vulnerabilities before they find you</h1>
        <p className="text-[#8892a4] text-lg">Instant AI-powered security analysis for your codebase.</p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
        <div className="lg:col-span-2 space-y-6">
          <Tabs defaultValue="github" className="w-full">
            <TabsList className="grid w-full grid-cols-3 bg-[#12121a]">
              <TabsTrigger value="github" className="data-[state=active]:bg-[#1e1e2e] data-[state=active]:text-[#00d4ff]"><GitBranch className="w-4 h-4 mr-2" /> GitHub</TabsTrigger>
              <TabsTrigger value="file" className="data-[state=active]:bg-[#1e1e2e] data-[state=active]:text-[#00d4ff]" disabled><Upload className="w-4 h-4 mr-2" /> Upload ZIP</TabsTrigger>
              <TabsTrigger value="code" className="data-[state=active]:bg-[#1e1e2e] data-[state=active]:text-[#00d4ff]"><Code2 className="w-4 h-4 mr-2" /> Paste Code</TabsTrigger>
            </TabsList>
            
            <TabsContent value="github" className="mt-4">
              <Card className="bg-[#12121a] border-[#1e1e2e]">
                <CardHeader>
                  <CardTitle>Scan Git Repository</CardTitle>
                  <CardDescription>Enter a public GitHub repository URL to scan</CardDescription>
                </CardHeader>
                <CardContent>
                  <form onSubmit={handleRepoScan} className="space-y-4">
                    <div className="space-y-2">
                      <label className="text-sm text-[#8892a4]">Repository URL</label>
                      <Input 
                        placeholder="https://github.com/username/repo" 
                        value={url} 
                        onChange={(e) => setUrl(e.target.value)} 
                        className="bg-[#0a0a0f] border-[#1e1e2e] text-white"
                        required
                      />
                    </div>
                    <div className="space-y-2">
                      <label className="text-sm text-[#8892a4]">Branch</label>
                      <Input 
                        placeholder="main" 
                        value={branch} 
                        onChange={(e) => setBranch(e.target.value)} 
                        className="bg-[#0a0a0f] border-[#1e1e2e] text-white"
                      />
                    </div>
                    {error && <p className="text-[#ff2222] text-sm">{error}</p>}
                    <Button type="submit" disabled={loading} className="w-full bg-[#00d4ff] hover:bg-[#00b3d6] text-black font-semibold">
                      {loading ? 'Initializing...' : <><Play className="w-4 h-4 mr-2" /> Start Analysis</>}
                    </Button>
                  </form>
                </CardContent>
              </Card>
            </TabsContent>

            <TabsContent value="code" className="mt-4">
              <Card className="bg-[#12121a] border-[#1e1e2e]">
                <CardHeader>
                  <CardTitle>Instant Code Scan</CardTitle>
                  <CardDescription>Paste a snippet of code for immediate analysis</CardDescription>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="space-y-2">
                    <label className="text-sm text-[#8892a4]">Language</label>
                    <Input 
                      placeholder="javascript" 
                      value={language} 
                      onChange={(e) => setLanguage(e.target.value)} 
                      className="bg-[#0a0a0f] border-[#1e1e2e] text-white"
                    />
                  </div>
                  <div className="space-y-2">
                    <label className="text-sm text-[#8892a4]">Code Source</label>
                    <Textarea 
                      placeholder="Paste your code here..." 
                      className="min-h-[200px] font-mono text-sm bg-[#0a0a0f] border-[#1e1e2e] text-white"
                      value={code}
                      onChange={(e) => setCode(e.target.value)}
                    />
                  </div>
                  {error && <p className="text-[#ff2222] text-sm">{error}</p>}
                  <Button disabled={loading || !code} onClick={handleCodeScan} className="w-full bg-[#00d4ff] hover:bg-[#00b3d6] text-black font-semibold">
                    {loading ? 'Analyzing...' : <><Play className="w-4 h-4 mr-2" /> Analyze Code</>}
                  </Button>
                </CardContent>
              </Card>
            </TabsContent>
          </Tabs>
        </div>

        <div className="space-y-6">
          <Card className="bg-[#12121a] border-[#1e1e2e]">
            <CardHeader className="pb-3">
              <CardTitle className="text-lg flex items-center gap-2"><Settings className="w-5 h-5"/> Configuration</CardTitle>
              <CardDescription>Configure your LLM provider for analysis.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="flex gap-2">
                <Button 
                  variant={provider === 'gemini' ? 'default' : 'outline'} 
                  onClick={() => setProvider('gemini')}
                  className={provider === 'gemini' ? 'bg-[#00d4ff] text-black hover:bg-[#00b3d6]' : 'border-[#1e1e2e] bg-[#0a0a0f] text-[#8892a4]'}
                  size="sm"
                >
                  Google Gemini
                </Button>
                <Button 
                  variant={provider === 'ollama' ? 'default' : 'outline'} 
                  onClick={() => setProvider('ollama')}
                  className={provider === 'ollama' ? 'bg-[#00d4ff] text-black hover:bg-[#00b3d6]' : 'border-[#1e1e2e] bg-[#0a0a0f] text-[#8892a4]'}
                  size="sm"
                >
                  Local Ollama
                </Button>
              </div>

              {provider === 'gemini' && (
                <div className="space-y-4">
                  <div className="space-y-2">
                    <label className="text-sm text-[#8892a4]">Gemini API Key</label>
                    <Input 
                      type="password"
                      placeholder="AIza..." 
                      value={geminiKey} 
                      onChange={(e) => setGeminiKey(e.target.value)} 
                      className="bg-[#0a0a0f] border-[#1e1e2e] text-white"
                    />
                    <p className="text-xs text-[#8892a4]">Get your key from Google AI Studio.</p>
                  </div>
                  <div className="space-y-2">
                    <label className="text-sm text-[#8892a4]">Model Name</label>
                    <Input 
                      placeholder="gemini-2.5-flash" 
                      value={geminiModel} 
                      onChange={(e) => setGeminiModel(e.target.value)} 
                      className="bg-[#0a0a0f] border-[#1e1e2e] text-white"
                    />
                  </div>
                </div>
              )}

              {provider === 'ollama' && (
                <div className="space-y-2">
                  <div className="p-3 bg-[#1e1e2e]/50 border border-[#1e1e2e] rounded-md text-sm text-[#8892a4] mb-3">
                    <p className="font-medium text-white mb-1">Make sure Ollama is running:</p>
                    <code className="bg-black px-2 py-1 rounded text-[#00d4ff]">ollama run qwen2.5-coder:7b</code>
                  </div>
                  <label className="text-sm text-[#8892a4]">Ollama Base URL</label>
                  <Input 
                    placeholder="http://localhost:11434" 
                    value={ollamaUrl} 
                    onChange={(e) => setOllamaUrl(e.target.value)} 
                    className="bg-[#0a0a0f] border-[#1e1e2e] text-white mb-2"
                  />
                  <label className="text-sm text-[#8892a4]">Model Name</label>
                  <Input 
                    placeholder="ollama/qwen2.5-coder:7b" 
                    value={ollamaModel} 
                    onChange={(e) => setOllamaModel(e.target.value)} 
                    className="bg-[#0a0a0f] border-[#1e1e2e] text-white"
                  />
                </div>
              )}

              {configError && <p className="text-[#ff2222] text-xs">{configError}</p>}
              {configSuccess && <p className="text-[#00ff88] text-xs">Configuration saved successfully!</p>}
              
              <Button 
                onClick={handleSaveConfig} 
                disabled={configSaving} 
                className="w-full bg-[#1e1e2e] border border-[#3a3f58] hover:bg-[#2a2f44] text-white"
                size="sm"
              >
                {configSaving ? 'Saving...' : 'Save Configuration'}
              </Button>
            </CardContent>
          </Card>

          <Card className="bg-[#12121a] border-[#1e1e2e]">
            <CardHeader className="pb-3">
              <CardTitle className="text-lg">Recent Scans</CardTitle>
            </CardHeader>
            <CardContent>
              {recentTasks.length === 0 ? (
                <p className="text-sm text-[#8892a4]">No recent scans found.</p>
              ) : (
                <div className="space-y-3">
                  {recentTasks.map(task => (
                    <div key={task.id} className="flex justify-between items-center p-2 hover:bg-[#1e1e2e] rounded-md cursor-pointer transition-colors border border-transparent hover:border-[#3a3f58]" onClick={() => router.push(`/scan/${task.id}`)}>
                      <div className="truncate">
                        <p className="text-sm font-medium truncate w-32">{task.id}</p>
                        <p className="text-xs text-[#8892a4] capitalize">{task.status}</p>
                      </div>
                      <div className="text-right">
                        <span className={`text-xs px-2 py-1 rounded-full ${task.status === 'completed' ? 'bg-[#00ff88]/10 text-[#00ff88]' : task.status === 'failed' ? 'bg-[#ff2222]/10 text-[#ff2222]' : 'bg-[#00d4ff]/10 text-[#00d4ff]'}`}>
                          {task.quality_score ? `${task.quality_score}/100` : task.status}
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
