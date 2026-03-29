const fs = require('fs');

const path = '/home/kethanvr/Documents/Main-Projects/bluewhale/bluewhale-ui/src/app/page.tsx';
let data = fs.readFileSync(path, 'utf-8');

// Eye icon state
const stateOld = `  const [geminiKey, setGeminiKey] = useState('');`;
const stateNew = `  const [geminiKey, setGeminiKey] = useState('');
  const [showKey, setShowKey] = useState(false);`;
data = data.replace(stateOld, stateNew);

// Eye UI update
const eyeOld = `                    <Input 
                      type="password"
                      placeholder="AIza..." 
                      value={geminiKey} 
                      onChange={(e) => setGeminiKey(e.target.value)} 
                      className="bg-background border-border text-foreground"
                    />`;
const eyeNew = `                    <div className="relative">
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
                    </div>`;
data = data.replace(eyeOld, eyeNew);

// Tabs changes: Upload ZIP -> Upload File, remove disabled
const tabsOld = `<TabsTrigger value="file" className="data-[state=active]:bg-muted data-[state=active]:text-primary" disabled><Upload className="w-4 h-4 mr-2" /> Upload ZIP</TabsTrigger>`;
const tabsNew = `<TabsTrigger value="file" className="data-[state=active]:bg-muted data-[state=active]:text-primary"><Upload className="w-4 h-4 mr-2" /> Single File</TabsTrigger>`;
data = data.replace(tabsOld, tabsNew);

// Code Tab UI: Remove Language, and remove error since File/Code both use it
const codeTabOld = `            <TabsContent value="code" className="mt-4">
              <Card className="bg-card text-card-foreground border-border">
                <CardHeader>
                  <CardTitle>Instant Code Scan</CardTitle>
                  <CardDescription>Paste a snippet of code for immediate analysis</CardDescription>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="space-y-2">
                    <label className="text-sm text-muted-foreground">Language</label>
                    <Input 
                      placeholder="javascript" 
                      value={language} 
                      onChange={(e) => setLanguage(e.target.value)} 
                      className="bg-background border-border text-foreground"
                    />
                  </div>
                  <div className="space-y-2">
                    <label className="text-sm text-muted-foreground">Code Source</label>
                    <Textarea 
                      placeholder="Paste your code here..." 
                      className="min-h-[200px] font-mono text-sm bg-background border-border text-foreground"
                      value={code}
                      onChange={(e) => setCode(e.target.value)}
                    />
                  </div>
                  {error && <p className="text-[#ff2222] text-sm">{error}</p>}
                  <Button disabled={loading || !code} onClick={handleCodeScan} className="w-full bg-primary hover:bg-primary/90 text-primary-foreground font-semibold">
                    {loading ? 'Analyzing...' : <><Play className="w-4 h-4 mr-2" /> Analyze Code</>}
                  </Button>
                </CardContent>
              </Card>
            </TabsContent>`;

const fileUploadAction = `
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
`;
// Let's add handleFileUpload after handleCodeScan definition if it's not there.
if (!data.includes('handleFileUpload')) {
  data = data.replace(`const handleCodeScan = async () => {`, fileUploadAction + `\n  const handleCodeScan = async () => {`);
}

// We will also just completely rewrite the code and file tabs together
const newTabsContent = `            <TabsContent value="code" className="mt-4">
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
                  {error && <p className="text-[#ff2222] text-sm">{error}</p>}
                  <Button disabled={loading || !code} onClick={handleCodeScan} className="w-full bg-primary hover:bg-primary/90 text-primary-foreground font-semibold">
                    {loading ? 'Analyzing...' : <><Play className="w-4 h-4 mr-2" /> Analyze Snippet</>}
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
                      Select File
                    </label>
                    <input id="file-upload" type="file" className="hidden" onChange={handleFileUpload} />
                  </div>
                  {error && <p className="text-[#ff2222] text-sm text-center">{error}</p>}
                  {loading && <p className="text-center text-sm text-muted-foreground animate-pulse">Uploading and Analyzing...</p>}
                </CardContent>
              </Card>
            </TabsContent>
`;

data = data.replace(codeTabOld, newTabsContent);

fs.writeFileSync(path, data);
console.log("Updated functionality");
