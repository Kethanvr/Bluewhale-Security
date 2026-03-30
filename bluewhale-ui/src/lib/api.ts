export const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

export interface Project {
  id?: string;
  name: string;
  repository_url?: string;
  source_type: "repository" | "local_directory" | "raw_code";
  repository_type?: "github" | "gitlab" | "bitbucket";
  default_branch?: string;
}

export interface Task {
  project?: Project;
  id: string;
  status: "pending" | "running" | "completed" | "failed";
  quality_score?: number;
  scanned_files?: number;
  total_files?: number;
  progress?: any;
  error_message?: string;
  started_at?: string;
  completed_at?: string;
}

export interface Issue {
  id?: string;
  file_path: string;
  line_number: number;
  severity: "CRITICAL" | "HIGH" | "MEDIUM" | "LOW";
  issue_type?: string;
  type?: string;
  category: string;
  title: string;
  description: string;
  fix_suggestion?: string;
  suggestion?: string;
  remediation?: string;
  impact?: string;
  code_snippet?: string;
  ai_explanation?: string;
}

export async function createProject(data: Partial<Project>) {
  const res = await fetch(`${API_BASE}/projects/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
  if (!res.ok) throw new Error("Failed to create project");
  return res.json();
}

export async function startScan(projectId: string) {
  const res = await fetch(`${API_BASE}/projects/${projectId}/scan`, {
    method: "POST",
    headers: { "Content-Type": "application/json" }
  });
  if (!res.ok) throw new Error("Failed to start scan");
  return res.json();
}

export async function getTask(taskId: string): Promise<Task> {
  const res = await fetch(`${API_BASE}/tasks/${taskId}`);
  if (!res.ok) throw new Error("Failed to get task");
  return res.json();
}

export async function getTaskIssues(taskId: string): Promise<Issue[]> {
  const res = await fetch(`${API_BASE}/tasks/${taskId}/issues`);
  if (!res.ok) throw new Error("Failed to get issues");
  return res.json();
}

export async function getRecentTasks(limit = 10): Promise<Task[]> {
  try {
    const res = await fetch(`${API_BASE}/tasks/?limit=${limit}`);
    if (!res.ok) throw new Error("Failed to fetch recent tasks");
    return res.json();
  } catch (error) {
    console.warn("Could not fetch recent tasks via API, backend may be down.");
    return [];
  }
}

export async function scanInstantContext(code: string, language: string) {
  const res = await fetch(`${API_BASE}/scan/instant`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ code, language }),
  });
  if (!res.ok) {
    let detail = "Failed to run instant scan";
    try {
      const payload = await res.json();
      if (payload?.detail) {
        detail = String(payload.detail);
      }
    } catch {
      // Ignore non-JSON error body
    }

    if (res.status === 429 || /rate limit|quota/i.test(detail)) {
      throw new Error("Rate limit reached. Please wait 30-60 seconds and retry, or switch to a paid Gemini key.");
    }

    throw new Error(detail);
  }
  return res.json();
}

export async function getConfig() {
  try {
    const res = await fetch(`${API_BASE}/config/me`);
    if (!res.ok) throw new Error("Failed to fetch config");
    return res.json();
  } catch (error) {
    console.warn("Could not fetch config via API, backend may be down.");
    return null;
  }
}

export async function updateConfig(data: any) {
  const res = await fetch(`${API_BASE}/config/me`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
  if (!res.ok) throw new Error("Failed to update config");
  return res.json();
}

export interface InstantAnalysis {
  id: string;
  language: string;
  issues_count: number;
  quality_score: number;
  analysis_time: number;
  analysis_result?: string;
  created_at: string;
}

export async function getInstantHistory(limit = 20): Promise<InstantAnalysis[]> {
  try {
    const res = await fetch(`${API_BASE}/scan/instant/history?limit=${limit}`);
    if (!res.ok) throw new Error("Failed to fetch instant history");
    return res.json();
  } catch (error) {
    console.warn("Could not fetch instant history.");
    return [];
  }
}
