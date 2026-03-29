const fs = require('fs');

const path = '/home/kethanvr/Documents/Main-Projects/bluewhale/bluewhale-ui/src/app/page.tsx';
let data = fs.readFileSync(path, 'utf-8');

data = data.replace(
  "import { createProject, startScan, getRecentTasks, scanInstantContext, Task } from '@/lib/api';",
  "import { createProject, startScan, getRecentTasks, scanInstantContext, Task, getConfig, updateConfig } from '@/lib/api';"
);

// Inject state vars
const stateInsertion = `  const [recentTasks, setRecentTasks] = useState<Task[]>([]);

  // Config State
  const [provider, setProvider] = useState('gemini');
  const [geminiKey, setGeminiKey] = useState('');
  const [ollamaUrl, setOllamaUrl] = useState('http://localhost:11434');
  const [configSaving, setConfigSaving] = useState(false);
  const [configError, setConfigError] = useState('');
  const [configSuccess, setConfigSuccess] = useState(false);`;

data = data.replace("  const [recentTasks, setRecentTasks] = useState<Task[]>([]);", stateInsertion);

// Inject useEffect logic
const useEffectReplacement = `  useEffect(() => {
    getRecentTasks(5).then(setRecentTasks).catch(console.warn);
    getConfig().then(data => {
      if (data && data.llmConfig) {
        setProvider(data.llmConfig.llmProvider || 'gemini');
        if (data.llmConfig.geminiApiKey) setGeminiKey(data.llmConfig.geminiApiKey);
        if (data.llmConfig.ollamaBaseUrl) setOllamaUrl(data.llmConfig.ollamaBaseUrl);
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
      } else if (provider === 'ollama') {
        payload.llmConfig.ollamaBaseUrl = ollamaUrl;
        payload.llmConfig.llmBaseUrl = ollamaUrl;
      }
      
      await updateConfig(payload);
      setConfigSuccess(true);
      setTimeout(() => setConfigSuccess(false), 3000);
    } catch (e: any) {
      setConfigError(e.message);
    } finally {
      setConfigSaving(false);
    }
  };`;

data = data.replace(/  useEffect\(\(\) => \{.+?\}, \[\]\);/s, useEffectReplacement);

// Replace the UI piece for Config
const oldCard = `          <Card className="bg-[#12121a] border-[#1e1e2e]">
            <CardHeader className="pb-3">
              <CardTitle className="text-lg flex items-center gap-2"><Settings className="w-5 h-5"/> Configuration</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="p-3 bg-[#0a0a0f] rounded-md border border-[#1e1e2e]">
                <p className="text-sm font-medium mb-1">LLM Engine</p>
                <p className="text-xs text-[#8892a4]">Currently configured via backend environment.</p>
                <div className="mt-2 flex gap-2">
                  <span className="px-2 py-1 text-xs bg-[#1e1e2e] text-[#00d4ff] rounded border border-[#00d4ff]/30">Gemini</span>
                  <span className="px-2 py-1 text-xs bg-[#1e1e2e] text-[#8892a4] rounded border border-[#1e1e2e]">Ollama</span>
                </div>
              </div>
            </CardContent>
          </Card>`;

const newCard = `          <Card className="bg-[#12121a] border-[#1e1e2e]">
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
              )}

              {provider === 'ollama' && (
                <div className="space-y-2">
                  <div className="p-3 bg-[#1e1e2e]/50 border border-[#1e1e2e] rounded-md text-sm text-[#8892a4] mb-3">
                    <p className="font-medium text-white mb-1">Make sure Ollama is running:</p>
                    <code className="bg-black px-2 py-1 rounded text-[#00d4ff]">ollama run llama3</code>
                  </div>
                  <label className="text-sm text-[#8892a4]">Ollama Base URL</label>
                  <Input 
                    placeholder="http://localhost:11434" 
                    value={ollamaUrl} 
                    onChange={(e) => setOllamaUrl(e.target.value)} 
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
          </Card>`;

data = data.replace(oldCard, newCard);

fs.writeFileSync(path, data);
console.log("Replaced config card");
