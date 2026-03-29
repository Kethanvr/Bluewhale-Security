const fs = require('fs');

let code = fs.readFileSync('src/app/results/[taskId]/page.tsx', 'utf8');

// If Recharts is not imported, add it
if (!code.includes('import { PieChart')) {
  code = code.replace(
    "import { Button } from '@/components/ui/button';",
    "import { Button } from '@/components/ui/button';\nimport { PieChart, Pie, Cell, ResponsiveContainer, Tooltip as RechartsTooltip } from 'recharts';"
  );
}

// Add chartData calculation
if (!code.includes('const chartData =')) {
  code = code.replace(
    "const filteredIssues = filterLevel === 'ALL' ? issues : issues.filter(i => i.severity === filterLevel);",
    `const filteredIssues = filterLevel === 'ALL' ? issues : issues.filter(i => i.severity === filterLevel);

  const chartData = [
    { name: 'Critical', value: criticalCount, color: '#ef4444' },
    { name: 'High', value: highCount, color: '#f97316' },
    { name: 'Medium', value: mediumCount, color: '#eab308' },
    { name: 'Low', value: lowCount, color: '#3b82f6' },
  ].filter(d => d.value > 0);`
  );
}

// Update the Severity Breakdown component to include PieChart + legend
code = code.replace(
  '<div className="grid grid-cols-2 md:grid-cols-4 gap-4 w-full h-full">',
  `<div className="flex flex-col md:flex-row items-center gap-8 w-full h-full">
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4 w-full flex-1">`
);

// We replaced the starting div of the 4 boxes, now we need to close it and add PieChart
code = code.replace(
  /<\/div>\s*<\/Card>\s*<\/div>/,
  `</div>
            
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
          </div>
        </Card>
      </div>`
);

fs.writeFileSync('src/app/results/[taskId]/page.tsx', code);
