const fs = require('fs');
const path = './bluewhale-ui/src/app/history/page.tsx';

let code = fs.readFileSync(path, 'utf8');

code = code.replace(
    "import { getRecentTasks, Task } from '@/lib/api';",
    "import { getInstantHistory, InstantAnalysis } from '@/lib/api';"
);

code = code.replace(
    "const [tasks, setTasks] = useState<Task[]>([]);",
    "const [tasks, setTasks] = useState<InstantAnalysis[]>([]);"
);

code = code.replace(
    "getRecentTasks(50).then(data => {",
    "getInstantHistory(50).then(data => {"
);

code = code.replace(
    "} : 'Unknown'}",
    "} : new Date(task.created_at).toLocaleString()}"
);

code = code.replace(
    "{task.started_at ? new Date(task.started_at).toLocaleString() : 'Unknown'}",
    "{task.created_at ? new Date(task.created_at).toLocaleString() : 'Unknown'}"
);

code = code.replace(
    "task.status === 'completed'", 
    "true"
);
code = code.replace(
    "{task.status}", 
    "Completed"
);
code = code.replace(
    "task.status === 'failed'",
    "false"
);
code = code.replace(
    "task.status === 'pending' || task.status === 'running'",
    "false"
);
code = code.replace(
    "onClick={() => router.push(`/results/${task.id}`)}",
    "onClick={() => { sessionStorage.setItem('scanData', task.analysis_result); router.push(`/results/instant`); }}"
);

fs.writeFileSync(path, code);
console.log("History page fixed");
