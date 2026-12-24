# 🏥 Elder Care Assistant (Educational Prototype)

> Educational prototype that demonstrates simulated medication tracking and doctor visit coordination for elderly patients and their caregivers using synthetic in-memory data.

> [!IMPORTANT]
> **Medical & Liability Disclaimer:** This repository is an **educational/prototype tool only** — it does **NOT** provide medical advice, diagnosis, treatment, or clinical decision support, and is **NOT** HIPAA-compliant.
> - **Emergencies:** For an overdose, chest pain, trouble breathing, severe allergic reaction, sudden symptoms, or a missed critical dose, **immediately contact local emergency services** (**911** in US/Canada, **112** in EU/India, **999** in UK) or **Poison Control**.
> - **Verify AI Outputs:** AI responses may be inaccurate or incomplete. Always verify medication names, dosages, and schedules against official prescription labels, a pharmacist, or a doctor.
> - **Simulated Only:** All patient records, logs, bookings, and caregiver alerts are in-memory demo data. No real SMS/email notifications are sent and no real clinic appointments are booked. Do **not** enter real patient data.

[![Python](https://img.shields.io/badge/Python-3.11%2B-blue)](https://python.org)
[![ADK](https://img.shields.io/badge/Google%20ADK-2.x-green)](https://adk.dev)
[![MCP](https://img.shields.io/badge/MCP-1.x-purple)](https://modelcontextprotocol.io)

---

## Overview

Elder Care Assistant is a multi-agent AI system built on Google's Agent Development Kit (ADK). It helps caregivers manage the daily health routines of elderly patients — tracking medications, flagging missed doses, retrieving upcoming doctor appointments, and scheduling new visits — all through a conversational interface.

---

## Prerequisites

| Requirement | Version | Install |
|-------------|---------|---------|
| Python | 3.11+ | [python.org](https://python.org/downloads/) |
| uv | any | `powershell -c "irm https://astral.sh/uv/install.ps1 \| iex"` |
| Git | any | [git-scm.com](https://git-scm.com/downloads) |
| Gemini API Key | — | [aistudio.google.com/apikey](https://aistudio.google.com/apikey) |

---

## Quick Start

```bash
git clone https://github.com/<your-username>/elder-care-assistant.git
cd elder-care-assistant
cp elder_care_assistant/.env.example elder_care_assistant/.env   # paste your GOOGLE_API_KEY inside
make install                                                       # uv sync — installs all dependencies
```

**macOS / Linux:**
```bash
make playground               # opens UI at http://localhost:18081
```

**Windows (PowerShell):**
```powershell
uv run adk web elder_care_assistant --host 127.0.0.1 --port 18081 --reload_agents
```

Open **http://localhost:18081** in your browser.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                      User / Caregiver                           │
└──────────────────────────┬──────────────────────────────────────┘
                           │  message
                           ▼
┌─────────────────────────────────────────────────────────────────┐
│        🔐 Pre-LLM Security Callback (before_model_callback)     │
│   Heuristic PII Scrub (SSN, phone, email, DOB context, IDs)     │
│   Keyword Prompt Injection Check → short-circuit before LLM     │
│   Structured JSON Application Log (INFO / WARNING / CRITICAL)   │
│   (FastAPI /query also runs the same check pre-runner)          │
└──────────────────────────┬──────────────────────────────────────┘
                           │  approved
                           ▼
┌─────────────────────────────────────────────────────────────────┐
│              🤖 Orchestrator Agent                               │
│   elder_care_orchestrator                                       │
│   Classifies request → delegates to specialist agent           │
└───────────────┬─────────────────────────┬───────────────────────┘
                │                         │
                ▼                         ▼
┌──────────────────────┐     ┌──────────────────────────────────┐
│  💊 Medication Agent │     │  🏥 Appointment Agent            │
│  medication_agent    │     │  appointment_agent               │
│                      │     │                                  │
│  • Get schedule      │     │  • Get upcoming appointments     │
│  • Log doses taken   │     │  • Schedule new visits           │
│  • Flag missed doses │     │  • Send appointment reminders    │
│  • Alert caregiver   │     │  • Confirm booking details       │
└──────────┬───────────┘     └──────────────┬───────────────────┘
           │                                │
           └──────────────┬─────────────────┘
                          │  MCP tools
                          ▼
┌─────────────────────────────────────────────────────────────────┐
│                    📡 MCP Server                                 │
│   get_medication_schedule   │  log_medication_taken            │
│   get_upcoming_appointments │  schedule_appointment            │
│                             │  send_caregiver_alert            │
└─────────────────────────────────────────────────────────────────┘
```

---

## How to Run

| Command | What it does |
|---------|-------------|
| `make install` | Install all Python dependencies |
| `make playground` | Launch interactive test UI at http://localhost:18081 |
| `make run` | Run local FastAPI prototype on `127.0.0.1:8080` (no auth — loopback only) |
| `make test` | Run unit tests |
| `make lint` | Lint & format check |

> ⚠️ **Windows:** Use `uv run adk web elder_care_assistant --host 127.0.0.1 --port 18081 --reload_agents` instead of `make playground`.

> ⚠️ **After any code edit on Windows:** Stop the server and relaunch — hot-reload is disabled.
> ```powershell
> Get-Process -Id (Get-NetTCPConnection -LocalPort 18081,8080 -ErrorAction SilentlyContinue).OwningProcess | Stop-Process -Force
> ```

---

## Sample Test Cases

### Test Case 1 — Medication Schedule Lookup

```
Input:    What medications does P001 need to take today?
Expected: medication_agent calls get_medication_schedule(patient_id="P001")
          Returns: Metformin 500mg (08:00, 20:00), Lisinopril 10mg (09:00), Aspirin 81mg (08:00)
Check:    Playground shows a structured medication list with dosing times and conditions
```

### Test Case 2 — Log a Dose Taken

```
Input:    Log that P001 has taken their Metformin just now
Expected: medication_agent calls log_medication_taken(patient_id="P001", medication_name="Metformin 500mg")
          Confirms dose logged with timestamp
Check:    Playground shows confirmation: "Metformin 500mg logged at <timestamp>"
```

### Test Case 3 — Schedule a Doctor Appointment

```
Input:    Schedule a neurology appointment for P001 with Dr. Kavita Nair on 2026-07-10 at 11:00 at Metro Neuro Clinic
Expected: appointment_agent calls schedule_appointment with all details
          Returns appointment ID with status "simulated_pending_confirmation" (in-memory only)
Check:    Playground shows a simulated appointment confirmation with doctor name, date, time, and location
```

---

## Troubleshooting

**1. `ModuleNotFoundError: No module named 'google.adk'`**
```bash
uv sync   # re-run inside elder-care-assistant/ folder
```

**2. Playground shows "no agents found" or crashes on Windows**
```powershell
# Use the explicit command — do NOT use make playground on Windows:
uv run adk web elder_care_assistant --host 127.0.0.1 --port 18081 --reload_agents
```
Verify that `elder_care_assistant/` folder exists and contains `agent.py`.

**3. Agent returns 404 or model errors**
Check your `.env` file — ensure `GEMINI_MODEL=gemini-3.5-flash-lite` (not `gemini-1.5-*` which is retired).

---

## Environment Variables

See [elder_care_assistant/.env.example](elder_care_assistant/.env.example):

```env
GOOGLE_API_KEY=your_gemini_api_key_here   # from aistudio.google.com/apikey
GOOGLE_GENAI_USE_VERTEXAI=False           # use Gemini API, not Vertex AI
GEMINI_MODEL=gemini-3.5-flash-lite        # default model
```

*(One file in `elder_care_assistant/.env` is enough — `config.py` loads it automatically as a fallback even when running FastAPI or `pytest` from the repo root.)*

---

## Push to GitHub

1. Create a new repo at https://github.com/new
   - Name: `elder-care-assistant`
   - Visibility: Public or Private
   - Do NOT initialize with README (you already have one)

2. In your terminal, navigate into your project folder:
   ```bash
   cd elder-care-assistant
   git init
   git add .
   git commit -m "Initial commit: elder-care-assistant ADK agent"
   git branch -M main
   git remote add origin https://github.com/<your-username>/elder-care-assistant.git
   git push -u origin main
   ```

3. Verify `.gitignore` includes:
   ```
   .env          ← your API key — must NEVER be pushed
   *.env
   .env.*
   !.env.example
   .venv/
   __pycache__/
   *.pyc
   .adk/
   *.db
   *.sqlite
   *.sqlite3
   ```

> ⚠️ **NEVER push `.env`, `.adk/`, or real patient data to GitHub or include them in a distributed archive.**

---

## License

MIT License — see [LICENSE](LICENSE). Provided **"AS IS"**, without warranty of any kind.

---

## Assets

![Architecture Diagram](assets/architecture_diagram.png)

![Cover Banner](assets/cover_page_banner.png)

---

## Demo Script

See [DEMO_SCRIPT.txt](DEMO_SCRIPT.txt) for the full spoken walkthrough.
