---
name: elder-care-assistant
description: Educational multi-agent prototype built on Google's ADK and MCP that demonstrates simulated medication tracking, dose logging, and appointment coordination using in-memory demo data. Not medical advice.
---

# Elder Care Assistant (Educational Prototype)

A multi-agent prototype built on Google's Agent Development Kit (ADK) and Model Context Protocol (MCP) demonstrating how to track simulated medication schedules, log demo adherence entries, and coordinate mock doctor appointments through a conversational interface.

> **Important Medical & Liability Disclaimer:** This project is an **educational/prototype software tool** and does **NOT** provide medical advice, diagnosis, treatment, or clinical decision support. It is **NOT** a substitute for a licensed physician, pharmacist, nurse, or emergency medical services.
>
> - **Emergencies:** For an overdose, chest pain, trouble breathing, severe allergic reaction, sudden symptoms, or a missed critical dose, **immediately contact local emergency services** (e.g., **911** in the US/Canada, **112** in the EU/India, **999** in the UK) or **Poison Control**.
> - **AI Accuracy Warning:** AI-generated outputs may be inaccurate or incomplete. Always verify medication names, dosages, and schedules against official prescription labels, a pharmacist, or a doctor before acting.
> - **Simulated Data Only:** All patient records (`P001`, `P002`), medication logs, appointments, and caregiver alerts are stored in memory only and reset on restart. **No real alerts are sent and no real clinic appointments are booked.**

## Requirements

- Python `3.11+`
- [`uv`](https://docs.astral.sh/uv/) installed
- A Google Gemini API key (configured locally via `.env` — never commit or share it)

## Setup

1. Install dependencies:

```bash
uv sync
```

2. Create your local environment file from the placeholder template:

**macOS / Linux:**
```bash
cp elder_care_assistant/.env.example elder_care_assistant/.env
```

**Windows (PowerShell):**
```powershell
Copy-Item elder_care_assistant\.env.example elder_care_assistant\.env
```

3. Edit `elder_care_assistant/.env` and set your own `GOOGLE_API_KEY` (default model: `gemini-3.5-flash-lite`).

```env
GOOGLE_API_KEY=your_gemini_api_key_here
GOOGLE_GENAI_USE_VERTEXAI=False
GEMINI_MODEL=gemini-3.5-flash-lite
```

*(One file in `elder_care_assistant/.env` is enough — `config.py` loads it automatically as a fallback even when running FastAPI or `pytest` from the repository root.)*

## How to Run

### Interactive ADK Playground

**macOS / Linux:**
```bash
make playground
```

**Windows (PowerShell):**
```powershell
uv run adk web elder_care_assistant --host 127.0.0.1 --port 18081 --reload_agents
```

Open `http://127.0.0.1:18081` in your browser.

### Local FastAPI Server (Loopback Only, No Authentication)

```bash
uv run uvicorn elder_care_assistant.fast_api_app:app --host 127.0.0.1 --port 8080
```

Endpoints:
- `GET /health`
- `POST /query` with JSON body `{"message": "...", "session_id": "demo-1", "user_id": "caregiver"}`

### Tests & Lint

```bash
uv run pytest tests/ -v
uv run ruff check elder_care_assistant/
```

## Example Prompts

- `"What medications does P001 need to take today?"`
- `"Log that P001 took Metformin 500mg just now."`
- `"Show upcoming appointments for P001."`
- `"Schedule a neurology appointment for P001 with Dr. Kavita Nair on 2026-07-10 at 11:00 at Metro Neuro Clinic."`

## Known Prototype Limitations

- **No real notifications or bookings:** `send_caregiver_alert` and `schedule_appointment` only append to in-memory Python lists.
- **No persistence or auth:** In-memory demo store resets on restart; FastAPI has no authentication, rate limiting, or TLS and must only run on `127.0.0.1`.
- **Not HIPAA / regulatory compliant:** Do **not** enter real patient health information (PHI) or real personally identifiable information (PII).
- **Pre-LLM heuristic controls:** Regex PII scrubbing and keyword-based injection detection run in `before_model_callback` (and before `runner.run_async` in FastAPI), but heuristic filters cannot guarantee 100% detection of novel phrasings or unstructured PII.
- **Demo default patient:** Omitting `patient_id` defaults to synthetic demo record `P001`.
- **License:** Distributed under the [MIT License](LICENSE) `"AS IS"` without warranty of any kind.
