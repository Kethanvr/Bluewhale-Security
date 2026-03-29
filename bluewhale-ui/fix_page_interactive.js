const fs = require('fs');

const path = '/home/kethanvr/Documents/Main-Projects/bluewhale/bluewhale-ui/src/app/page.tsx';
let data = fs.readFileSync(path, 'utf-8');

// 1. Add some new state variables to track animated scan progress.
const stateOld = `  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');`;

const stateNew = `  const [loading, setLoading] = useState(false);
  const [loadingStep, setLoadingStep] = useState(0);
  const [error, setError] = useState('');`;

data = data.replace(stateOld, stateNew);

// 2. We need a way to animate loading steps
const effectOld = `  useEffect(() => {
    getRecentTasks(5).then(setRecentTasks).catch(console.warn);`;

const effectNew = `  useEffect(() => {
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
    getRecentTasks(5).then(setRecentTasks).catch(console.warn);`;

data = data.replace(effectOld, effectNew);

// 3. We'll replace the entire Tabs element with a Loading screen when 'loading' is true
const tabStart = `<Tabs defaultValue="github" className="w-full">`;
// Wait, replacing the whole Tabs element safely via script could be tricky. Better to find it.

const toFind = `<Tabs defaultValue="github" className="w-full">`;
let insertion = `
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
                <p className="text-sm text-muted-foreground animate-pulse">This operation usually takes 10 to 30 seconds.</p>
              </div>
              <div className="w-full max-w-md bg-muted rounded-full h-2 mt-4 overflow-hidden">
                <div 
                  className="bg-primary h-2 rounded-full transition-all duration-1000 ease-in-out" 
                  style={{ width: \`\${(loadingStep + 1) * 20}%\` }}
                ></div>
              </div>
            </Card>
          ) : (
            <Tabs defaultValue="github" className="w-full">
`;

data = data.replace(toFind, insertion);

// Then we must close that boolean condition after the Tabs component ends.
// Let's find: `            </TabsContent>\n          </Tabs>`
const tabEnd = `            </TabsContent>
          </Tabs>`;
const tabEndNew = `            </TabsContent>
          </Tabs>
          )}`;

data = data.replace(tabEnd, tabEndNew);

fs.writeFileSync(path, data);
