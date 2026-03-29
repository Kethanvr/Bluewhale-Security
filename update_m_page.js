const fs = require('fs');

const path = '/home/kethanvr/Documents/Main-Projects/bluewhale/bluewhale-ui/src/app/page.tsx';
let data = fs.readFileSync(path, 'utf-8');

// 1. Add llmModel states
const stateOld = `  const [geminiKey, setGeminiKey] = useState('');
  const [ollamaUrl, setOllamaUrl] = useState('http://localhost:11434');`;
const stateNew = `  const [geminiKey, setGeminiKey] = useState('');
  const [geminiModel, setGeminiModel] = useState('gemini-2.5-flash');
  const [ollamaUrl, setOllamaUrl] = useState('http://localhost:11434');
  const [ollamaModel, setOllamaModel] = useState('ollama/qwen2.5-coder:7b');`;
data = data.replace(stateOld, stateNew);

// 2. Add llmModel fetch assignment
const fetchOld = `        setProvider(data.llmConfig.llmProvider || 'gemini');
        if (data.llmConfig.geminiApiKey) setGeminiKey(data.llmConfig.geminiApiKey);
        if (data.llmConfig.ollamaBaseUrl) setOllamaUrl(data.llmConfig.ollamaBaseUrl);`;
const fetchNew = `        setProvider(data.llmConfig.llmProvider || 'gemini');
        if (data.llmConfig.geminiApiKey) setGeminiKey(data.llmConfig.geminiApiKey);
        if (data.llmConfig.ollamaBaseUrl) setOllamaUrl(data.llmConfig.ollamaBaseUrl);
        if (data.llmConfig.llmProvider === 'gemini' && data.llmConfig.llmModel) setGeminiModel(data.llmConfig.llmModel);
        if (data.llmConfig.llmProvider === 'ollama' && data.llmConfig.llmModel) setOllamaModel(data.llmConfig.llmModel);`;
data = data.replace(fetchOld, fetchNew);

// 3. Add llmModel update assignment
const updateOld = `      if (provider === 'gemini') {
        payload.llmConfig.geminiApiKey = geminiKey;
        payload.llmConfig.llmApiKey = geminiKey;
      } else if (provider === 'ollama') {
        payload.llmConfig.ollamaBaseUrl = ollamaUrl;
        payload.llmConfig.llmBaseUrl = ollamaUrl;
      }`;
const updateNew = `      if (provider === 'gemini') {
        payload.llmConfig.geminiApiKey = geminiKey;
        payload.llmConfig.llmApiKey = geminiKey;
        payload.llmConfig.llmModel = geminiModel;
      } else if (provider === 'ollama') {
        payload.llmConfig.ollamaBaseUrl = ollamaUrl;
        payload.llmConfig.llmBaseUrl = ollamaUrl;
        payload.llmConfig.llmModel = ollamaModel;
      }`;
data = data.replace(updateOld, updateNew);

// 4. Update UI for Gemini model
const uiGeminiOld = `                  <p className="text-xs text-[#8892a4]">Get your key from Google AI Studio.</p>
                </div>
              )}`;
const uiGeminiNew = `                  <p className="text-xs text-[#8892a4]">Get your key from Google AI Studio.</p>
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
              )}`;
data = data.replace(uiGeminiOld, uiGeminiNew);

// 5. Update UI for Ollama model and instruction text
const uiOllamaOld = `                    <p className="font-medium text-white mb-1">Make sure Ollama is running:</p>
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
              )}`;
const uiOllamaNew = `                    <p className="font-medium text-white mb-1">Make sure Ollama is running:</p>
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
              )}`;
data = data.replace(uiOllamaOld, uiOllamaNew);


fs.writeFileSync(path, data);
console.log('updated page.tsx');
