const fs = require('fs');
let code = fs.readFileSync('src/app/page.tsx', 'utf8');

const replacement = `{recentTasks.map(task => {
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
                    <div key={task.id} className="flex justify-between items-center p-2 hover:bg-muted rounded-md cursor-pointer transition-colors border border-transparent hover:border-border group" onClick={() => router.push(\`/scan/\${task.id}\`)}>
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
                        <span className={\`text-xs px-2 py-1 rounded-full \${task.status === 'completed' ? 'bg-green-100 text-green-700' : task.status === 'failed' ? 'bg-red-100 text-red-700' : 'bg-primary/10 text-primary'}\`}>
                          {task.quality_score ? \`\${task.quality_score}/100\` : task.status}
                        </span>
                      </div>
                    </div>
                  )})}
`;

code = code.replace(/\{recentTasks\.map\(task => \([\s\S]*?\)\)\}/, replacement);
fs.writeFileSync('src/app/page.tsx', code);
