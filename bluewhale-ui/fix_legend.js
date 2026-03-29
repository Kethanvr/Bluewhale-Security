const fs = require('fs');

function updateFile(filePath) {
  let code = fs.readFileSync(filePath, 'utf8');

  // We will replace the pie chart container in instant page to include the custom legend
  let legendCode = `
            {chartData.length > 0 && (
              <div className="w-full md:w-56 flex flex-col items-center justify-center">
                <div className="w-48 h-48">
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
                <div className="mt-2 text-xs font-semibold flex flex-wrap justify-center gap-2 px-2">
                  <span className="flex items-center gap-1">🔴 Critical: {criticalCount}</span>
                  <span className="flex items-center gap-1">🟠 High: {highCount}</span>
                  <span className="flex items-center gap-1">🟡 Medium: {mediumCount}</span>
                  <span className="flex items-center gap-1">⚪ Low: {lowCount}</span>
                </div>
              </div>
            )}
`;

  code = code.replace(/\{chartData\.length > 0 && \([\s\S]*?<\/div>\s*\)\}/, legendCode.trim());
  fs.writeFileSync(filePath, code);
}

updateFile('src/app/results/instant/page.tsx');
