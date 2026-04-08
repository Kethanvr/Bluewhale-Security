'use client';

import { useEffect, useState } from 'react';
import { Settings, Eye, EyeOff } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/dialog';
import { getConfig, updateConfig } from '@/lib/api';

const DEFAULT_DAILY_TOKEN_BUDGET = 1_000_000;

const parseEnvModelList = (value: string | undefined, fallback: string[]) => {
  if (!value || !value.trim()) {
    return fallback;
  }
  return value
    .split(',')
    .map((item) => item.trim())
    .filter(Boolean);
};

const GEMINI_MODELS = parseEnvModelList(process.env.NEXT_PUBLIC_GEMINI_MODELS, [
  'gemini-2.5-flash',
  'gemini-2.5-pro',
  'gemini-2.0-flash',
]);

const OLLAMA_DEFAULT_MODEL = (process.env.NEXT_PUBLIC_OLLAMA_DEFAULT_MODEL || 'ollama/gemma3n:latest').trim();

const OLLAMA_MODELS = [
  OLLAMA_DEFAULT_MODEL,
  ...parseEnvModelList(process.env.NEXT_PUBLIC_OLLAMA_MODELS, [
  'ollama/gemma3n:latest',
  'ollama/qwen2.5-coder:7b',
  'ollama/llama3.1:8b',
  'ollama/deepseek-coder:6.7b',
  ]).filter((model) => model !== OLLAMA_DEFAULT_MODEL),
];

const DISABLE_LOCAL_LLM = process.env.NODE_ENV === 'production' || process.env.NEXT_PUBLIC_DISABLE_LOCAL_LLM === 'true';

export default function SettingsDialog() {
  const [open, setOpen] = useState(false);
  const [provider, setProvider] = useState('gemini');
  const [geminiKey, setGeminiKey] = useState('');
  const [showKey, setShowKey] = useState(false);
  const [geminiModel, setGeminiModel] = useState('gemini-2.5-flash');
  const [ollamaUrl, setOllamaUrl] = useState('http://localhost:11434');
  const [ollamaModel, setOllamaModel] = useState(OLLAMA_MODELS[0]);
  const [tokenBudget, setTokenBudget] = useState(String(DEFAULT_DAILY_TOKEN_BUDGET));

  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState('');
  const [saveSuccess, setSaveSuccess] = useState(false);

  useEffect(() => {
    if (!open) {
      return;
    }

    getConfig()
      .then((data) => {
        if (data?.llmConfig) {
          const selectedProvider = data.llmConfig.llmProvider || 'gemini';
          const selectedModel = data.llmConfig.llmModel || '';
          const safeProvider = DISABLE_LOCAL_LLM && selectedProvider === 'ollama' ? 'gemini' : selectedProvider;

          setProvider(safeProvider);
          setGeminiKey(data.llmConfig.geminiApiKey || '');
          setGeminiModel(
            safeProvider === 'gemini'
              ? (selectedModel && !selectedModel.startsWith('ollama/') ? selectedModel : GEMINI_MODELS[0])
              : GEMINI_MODELS[0]
          );
          setOllamaUrl(data.llmConfig.ollamaBaseUrl || 'http://localhost:11434');
          setOllamaModel(
            safeProvider === 'ollama'
              ? (selectedModel && selectedModel.startsWith('ollama/') ? selectedModel : OLLAMA_MODELS[0])
              : OLLAMA_MODELS[0]
          );

          if (DISABLE_LOCAL_LLM && selectedProvider === 'ollama') {
            setSaveError('Local Ollama is disabled in production. Provider switched to Gemini.');
          }
        }
      })
      .catch((err) => {
        console.warn('Could not load config', err);
      });

    const storedBudget = localStorage.getItem('bw_token_free_tier_budget');
    if (storedBudget && !Number.isNaN(Number(storedBudget))) {
      setTokenBudget(storedBudget);
    }
  }, [open]);

  const handleSave = async () => {
    setSaving(true);
    setSaveError('');
    setSaveSuccess(false);

    try {
      if (DISABLE_LOCAL_LLM && provider === 'ollama') {
        setSaveError('Local Ollama is disabled in production. Please select Gemini.');
        setSaving(false);
        return;
      }

      const payload: any = {
        llmConfig: {
          llmProvider: provider,
        },
      };

      if (provider === 'gemini') {
        payload.llmConfig.geminiApiKey = geminiKey;
        payload.llmConfig.llmApiKey = geminiKey;
        payload.llmConfig.llmModel = geminiModel;
        payload.llmConfig.llmBaseUrl = '';
        payload.llmConfig.ollamaBaseUrl = '';
      } else {
        payload.llmConfig.ollamaBaseUrl = ollamaUrl;
        payload.llmConfig.llmBaseUrl = ollamaUrl;
        payload.llmConfig.llmModel = ollamaModel;
        payload.llmConfig.geminiApiKey = '';
        payload.llmConfig.llmApiKey = '';
      }

      await updateConfig(payload);

      const budgetValue = Number(tokenBudget);
      if (!Number.isNaN(budgetValue) && budgetValue > 0) {
        localStorage.setItem('bw_token_free_tier_budget', String(Math.floor(budgetValue)));
      }

      setSaveSuccess(true);
      setTimeout(() => {
        setSaveSuccess(false);
        setOpen(false);
      }, 900);
    } catch (err: any) {
      setSaveError(err?.message || 'Failed to save configuration');
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <button
          type="button"
          className="w-full flex items-center space-x-3 px-3 py-2 rounded-lg hover:bg-muted text-muted-foreground hover:text-foreground transition-colors"
        >
          <Settings className="w-5 h-5" />
          <span>Settings</span>
        </button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-lg bg-[#12121a] border-[#1e1e2e] text-slate-100">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2 text-[#00d4ff]">
            <Settings className="w-5 h-5" /> Security Settings
          </DialogTitle>
          <DialogDescription className="text-[#8892a4]">
            Configure LLM provider and free-tier token budget.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          <div className="flex gap-2">
            <Button
              type="button"
              variant={provider === 'gemini' ? 'default' : 'outline'}
              onClick={() => setProvider('gemini')}
              className={provider === 'gemini' ? 'bg-[#00d4ff] text-black hover:bg-[#00bde6]' : 'border-[#1e1e2e] bg-[#0a0a0f] text-[#8892a4]'}
              size="sm"
            >
              Google Gemini
            </Button>
            <Button
              type="button"
              variant={provider === 'ollama' ? 'default' : 'outline'}
              disabled={DISABLE_LOCAL_LLM}
              onClick={() => setProvider('ollama')}
              className={provider === 'ollama' ? 'bg-[#00d4ff] text-black hover:bg-[#00bde6]' : 'border-[#1e1e2e] bg-[#0a0a0f] text-[#8892a4]'}
              size="sm"
            >
              {DISABLE_LOCAL_LLM ? 'Local Ollama (Disabled in Prod)' : 'Local Ollama'}
            </Button>
          </div>

          {DISABLE_LOCAL_LLM && (
            <p className="text-xs text-amber-300 bg-amber-500/10 border border-amber-500/30 rounded px-3 py-2">
              Production policy: Local LLM providers are disabled for security and deployment consistency.
            </p>
          )}

          {provider === 'gemini' && (
            <div className="space-y-3">
              <div className="space-y-1.5">
                <label className="text-sm text-[#8892a4]">Gemini API Key</label>
                <div className="relative">
                  <Input
                    type={showKey ? 'text' : 'password'}
                    placeholder="AIza..."
                    value={geminiKey}
                    onChange={(e) => setGeminiKey(e.target.value)}
                    className="bg-[#0a0a0f] border-[#1e1e2e] text-slate-100 pr-10"
                  />
                  <button
                    type="button"
                    onClick={() => setShowKey((v) => !v)}
                    className="absolute right-3 top-1/2 -translate-y-1/2 text-[#8892a4] hover:text-slate-200"
                  >
                    {showKey ? <EyeOff size={16} /> : <Eye size={16} />}
                  </button>
                </div>
              </div>
              <div className="space-y-1.5">
                <label className="text-sm text-[#8892a4]">Model Name</label>
                <Select value={geminiModel} onValueChange={setGeminiModel}>
                  <SelectTrigger className="w-full bg-[#0a0a0f] border-[#1e1e2e] text-slate-100">
                    <SelectValue placeholder="Select Gemini model" />
                  </SelectTrigger>
                  <SelectContent>
                    {GEMINI_MODELS.map((model) => (
                      <SelectItem key={model} value={model}>{model}</SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            </div>
          )}

          {provider === 'ollama' && (
            <div className="space-y-3">
              <div className="space-y-1.5">
                <label className="text-sm text-[#8892a4]">Ollama Base URL</label>
                <Input
                  placeholder="http://localhost:11434"
                  value={ollamaUrl}
                  onChange={(e) => setOllamaUrl(e.target.value)}
                  className="bg-[#0a0a0f] border-[#1e1e2e] text-slate-100"
                />
              </div>
              <div className="space-y-1.5">
                <label className="text-sm text-[#8892a4]">Model Name</label>
                <Select value={ollamaModel} onValueChange={setOllamaModel}>
                  <SelectTrigger className="w-full bg-[#0a0a0f] border-[#1e1e2e] text-slate-100">
                    <SelectValue placeholder="Select Ollama model" />
                  </SelectTrigger>
                  <SelectContent>
                    {OLLAMA_MODELS.map((model) => (
                      <SelectItem key={model} value={model}>{model}</SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            </div>
          )}

          <div className="space-y-1.5">
            <label className="text-sm text-[#8892a4]">Free Tier Daily Token Budget</label>
            <Input
              type="number"
              min="1"
              value={tokenBudget}
              onChange={(e) => setTokenBudget(e.target.value)}
              className="bg-[#0a0a0f] border-[#1e1e2e] text-slate-100"
            />
            <p className="text-xs text-[#8892a4]">
              Used/left values on dashboard are estimated from scans.
            </p>
          </div>

          {saveError && <p className="text-red-400 text-xs">{saveError}</p>}
          {saveSuccess && <p className="text-emerald-400 text-xs">Settings saved successfully.</p>}
        </div>

        <DialogFooter>
          <Button
            type="button"
            onClick={handleSave}
            disabled={saving}
            className="bg-[#00d4ff] text-black hover:bg-[#00bde6]"
          >
            {saving ? 'Saving...' : 'Save Settings'}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}