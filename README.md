# 🐋 BlueWhale

> Like a blue whale swallowing everything in its path — BlueWhale devours your entire codebase and filters out every vulnerability.

**The AI-powered security scanner built for the vibe coding generation.**

Vibe coding with Cursor, Copilot, and Claude is the new normal. But AI-generated code ships with 2.74× more security vulnerabilities than human-written code — hardcoded secrets, missing auth, SQL injection via f-strings, exposed configs. Nobody catches this at the source. BlueWhale does.

---

## What It Does

BlueWhale scans any codebase — via GitHub URL, local zip upload, or direct paste — runs it through a multi-agent AI pipeline, and returns a **Vibe Security Score** with plain-English vulnerability explanations and one-click fix suggestions.

No CVE jargon. No security researcher complexity. Built for developers who vibe code and need to ship safely.

---

## Features

- **3 input methods** — GitHub URL, local zip/folder upload, paste code
- **Multi-agent pipeline** — Recon Agent maps your stack, Analysis Agent finds the vulns
- **Vibe Security Score** — 0–100 gauge, our signature metric
- **Plain English output** — "Your API key is hardcoded on line 42" not CVE-2024-XXXX
- **AI pattern badges** — flags classic vibe-coding mistakes specifically
- **Fix with AI** — generates corrected code per vulnerability
- **3 model options** — Gemini (default), Claude API, Local Ollama (Privacy Mode)
- **Privacy Mode** — local Ollama means your code never leaves your machine
- **PDF report export** — shareable professional audit report

---

## Tech Stack

| Layer | Technology |
|---|---|
| Frontend | Next.js 14, TypeScript, Tailwind CSS, shadcn/ui |
| Backend | FastAPI, Python, LangGraph, LangChain |
| Database | SQLite (local), PostgreSQL (production) |
| AI Models | Gemini 1.5 Pro, Claude API, Ollama (local) |
| Security Tooling | Semgrep, Gitleaks, Bandit, OSV-Scanner |
| Infra | Docker, DigitalOcean VPS |

---

## Project Structure

```
bluewhale/
├── backend/                          # FastAPI + agent pipeline
│   ├── app/
│   │   ├── agents/                   # Recon + Analysis agents
│   │   ├── api/v1/endpoints/         # REST API routes
│   │   ├── core/                     # Config, settings
│   │   ├── models/                   # SQLAlchemy models
│   │   └── services/
│   │       ├── agent/                # LangGraph agent orchestration
│   │       └── llm/                  # LLM provider wrappers
│   ├── requirements.txt
│   └── env.example
├── bluewhale-ui/                     # Next.js frontend
│   ├── src/
│   │   ├── app/                      # App router pages
│   │   ├── components/               # UI components
│   │   └── lib/                      # API client, utilities
│   └── package.json
└── docker-compose.yml
```

---

## Agent Pipeline

```
Input (GitHub URL / Zip / Paste)
        ↓
  Recon Agent
  — detects tech stack
  — maps entry points
  — builds file tree
        ↓
  Analysis Agent
  — finds vulnerabilities
  — classifies OWASP category
  — flags vibe coding patterns
  — generates plain English descriptions
  — suggests fixes
        ↓
  Report Agent
  — calculates Vibe Security Score
  — prioritizes by severity
  — formats output
        ↓
Output (Dashboard + PDF)
```

---

## Getting Started

### Prerequisites

- Python 3.11+
- Node.js 18+
- A Gemini API key (free at aistudio.google.com)

### Local Setup

**1. Clone and configure backend**

```bash
git clone https://github.com/kethanvr/bluewhale.git
cd bluewhale/backend
cp env.example .env
# Edit .env — add your GEMINI_API_KEY
```

**2. Run backend**

```bash
pip install uv
uv sync
source .venv/bin/activate
uvicorn app.main:app --reload --port 8000
```

Backend API: `http://localhost:8000`
Swagger docs: `http://localhost:8000/docs`

**3. Run frontend**

```bash
cd bluewhale-ui
pnpm install
pnpm dev
```

Frontend: `http://localhost:3000`

### Environment Variables

```env
# Required
LLM_PROVIDER=gemini
LLM_API_KEY=your_gemini_api_key
LLM_MODEL=gemini-1.5-pro

# Database (SQLite for local)
DATABASE_URL=sqlite+aiosqlite:///./bluewhale.db

# Features (MVP defaults)
AGENT_ENABLED=true
SANDBOX_ENABLED=false
RAG_ENABLED=false

# Output language
OUTPUT_LANGUAGE=en
```

### Optional: Local AI (Privacy Mode)

```bash
# Install Ollama
curl -fsSL https://ollama.ai/install.sh | sh

# Pull a code model
ollama pull codellama
# or
ollama pull deepseek-coder

# In .env
LLM_PROVIDER=ollama
OLLAMA_BASE_URL=http://localhost:11434/v1
LLM_MODEL=codellama
```

Your code never leaves your machine in this mode.

---

## Vulnerability Coverage

BlueWhale's Analysis Agent is specifically tuned for AI-generated code patterns:

| Category | Examples |
|---|---|
| Hardcoded Secrets | API keys, tokens, passwords in source files |
| Missing Auth | Unprotected routes, no authorization checks |
| SQL Injection | f-string queries, string concatenation in DB calls |
| Input Validation | No sanitization on user-controlled data |
| Exposed Config | .env committed to repo, config in public files |
| CORS Misconfiguration | Wildcard origins in production |
| Missing Rate Limiting | Auth endpoints with no rate limits |
| IDOR | Insecure direct object references |

---

## Roadmap

- [x] Multi-agent backend (Recon + Analysis)
- [x] GitHub URL + zip upload input
- [x] Gemini + Ollama model support
- [x] SQLite local setup
- [ ] Vibe Security Score dashboard
- [ ] Fix with AI per vulnerability
- [ ] PDF report export
- [ ] Claude API model option
- [ ] VS Code extension
- [ ] CI/CD GitHub Action integration

---

## Why BlueWhale

Most security tools were built for a world where code moved at human speed. Vibe coding changes that. AI can generate, modify, and refactor entire codebases in minutes — security teams aren't equipped for this velocity. BlueWhale is the first security tool built specifically for the vibe coding generation: fast to run, plain English output, and tuned for the exact vulnerability patterns AI coding tools introduce.

---

## Built By

**Team BlueWhale**

Kethan VR — Full-Stack AI & DevOps Engineer · ISE @ CMRIT Bangalore · [kethanvr.me](https://kethanvr.tech)

---

## License

MIT — fork it, ship it, make it yours.

---

*BlueWhale — swallow the codebase, filter the bugs.* 🐋
