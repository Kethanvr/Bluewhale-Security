const fs = require('fs');
let code = fs.readFileSync('src/lib/api.ts', 'utf8');

code = code.replace(
    'export interface Task {',
    'export interface Task {\n  project?: Project;'
);

fs.writeFileSync('src/lib/api.ts', code);
