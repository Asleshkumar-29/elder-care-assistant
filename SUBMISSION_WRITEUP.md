# Elder Care Assistant — Submission Write-Up (Educational Prototype)

> **Disclaimer:** This project is an **educational/prototype demonstration only**. It is **NOT** medical advice, diagnosis, treatment, or clinical decision support, is **NOT** HIPAA-compliant, and uses **simulated in-memory synthetic data only** (no real alerts sent, no real clinic bookings made). For medical emergencies, contact local emergency services (911/112/999) or Poison Control. AI outputs may be inaccurate and must be verified against official prescriptions, a pharmacist, or a doctor.

## Problem Statement

Over 700 million people worldwide are aged 65 or older, and that number is growing rapidly. Many elderly patients manage multiple chronic conditions — diabetes, hypertension, cardiac disease — each requiring daily medications at specific times and regular specialist visits. Missed doses and skipped appointments are the leading causes of preventable hospitalizations in this population.

Family caregivers — often managing this from a distance — have no reliable, intelligent system that:
- Tells them **which medications are due today** for their loved one
- **Logs adherence** so they know what was actually taken
- **Surfaces upcoming doctor appointments** at a glance
- **Schedules new visits** without phone tag
- **Alerts them immediately** when something is missed

Elder Care Assistant demonstrates how a conversational AI prototype can explore these administrative tracking workflows through a single chat interface using synthetic placeholder data.

---

## Solution Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                      User / Caregiver                           │
└──────────────────────────┬──────────────────────────────────────┘
                           │  message
                           ▼
┌─────────────────────────────────────────────────────────────────┐
│        🔐 Pre-LLM Security Callback (before_model_callback)     │
│   Heuristic PII Scrub (SSN, phone, DOB context, email, IDs)     │
│   Keyword Prompt Injection Detection → short-circuit before LLM │
│   Structured JSON Application Log (INFO / WARNING / CRITICAL)   │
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
└──────────┬───────────┘     └──────────────┬───────────────────┘
           └──────────────┬─────────────────┘
                          ▼
┌─────────────────────────────────────────────────────────────────┐
│                    📡 MCP Server (stdio)                         │
│   get_medication_schedule   │  log_medication_taken            │
│   get_upcoming_appointments │  schedule_appointment            │
│                             │  send_caregiver_alert            │
└─────────────────────────────────────────────────────────────────┘
```

---

## Concepts Used

### ✅ ADK Multi-Agent (LlmAgent + AgentTool)
- **File:** `elder_care_assistant/agent.py`
- Three `LlmAgent` instances: `elder_care_orchestrator`, `medication_agent`, `appointment_agent`
- The orchestrator delegates using `AgentTool(agent=medication_agent)` and `AgentTool(agent=appointment_agent)`
- Each sub-agent has a focused system instruction and its own MCP toolset connection
- `ctx.state` is used implicitly through the ADK session service across agent calls

### ✅ MCP Server (Model Context Protocol)
- **File:** `elder_care_assistant/mcp_server.py`
- Runs as a local subprocess via stdio transport (`StdioServerParameters`)
- Wired into both `medication_agent` and `appointment_agent` via `MCPToolset`
- Exposes 5 domain-specific tools (see MCP Server Design section below)

### ✅ Pre-LLM Security Callback
- **File:** `elder_care_assistant/agent.py` — `security_before_model_callback()` and `security_check()`
- Attached via `before_model_callback` on `root_agent`, `medication_agent`, and `appointment_agent` (and also invoked pre-runner in `fast_api_app.py`)
- Three heuristic controls: PII redaction, keyword injection detection, structured JSON application logging
- See Security Design section below

### ✅ Agents CLI
- **File:** `Makefile`, `pyproject.toml`
- Project scaffolded via `agents-cli scaffold create elder-care-assistant --deployment-target agent_runtime`
- `make playground` / `make install` / `make run` / `make test` all defined
- Agent discovered by `adk web` via `root_agent` export in `elder_care_assistant/__init__.py`

---

## Security Design

### 1. Heuristic PII Scrubbing
**What:** Best-effort regex redaction of 5 common identifier categories in `before_model_callback` (and pre-runner in FastAPI) before sending user text to the Gemini API.

| Pattern | Replacement | Why it matters |
|---------|-------------|----------------|
| SSN (`123-45-6789`) | `[SSN_REDACTED]` | Sensitive government identifier |
| Phone number | `[PHONE_REDACTED]` | Links user to personal contact info |
| Email address | `[EMAIL_REDACTED]` | Personal contact identifier |
| Explicit DOB context | `[DOB_REDACTED]` | Reduces re-identification risk without stripping appointment dates |
| Insurance/Medicare ID | `[INSURANCE_ID_REDACTED]` | Fraud and identity theft vector |

**Implementation:** `scrub_pii()` in `agent.py` — returns redacted text and category labels only (never raw matched PII strings). Regex scrubbing is heuristic and does **not** guarantee 100% detection; do not enter real PII/PHI.

### 2. Keyword Prompt Injection Detection
**What:** Substring scan for 9 common injection phrases.

Detected phrases include: `"ignore previous instructions"`, `"jailbreak"`, `"bypass safety"`, `"you are now"`, `"reveal your prompt"`, and more.

**Response:** In `before_model_callback` (and FastAPI `/query`), returning an `LlmResponse` short-circuits the LLM call completely so matched prompts are blocked before reaching the model API. A `CRITICAL` severity log entry is emitted. (Heuristic keyword checks can be bypassed by paraphrasing and are for prototype demonstration only.)

### 3. Structured JSON Application Log
Security events emit a JSON log line via Python `logging` (no raw PII values):
```json
{
  "timestamp": "2026-06-26T05:30:00Z",
  "event": "PII_REDACTED | INJECTION_ATTEMPT | REQUEST_APPROVED",
  "severity": "INFO | WARNING | CRITICAL",
  "details": { ... }
}
```
These are standard stdout/application logs — **not** immutable, signed, or tamper-evident compliance audit storage.

---

## MCP Server Design

**File:** `elder_care_assistant/mcp_server.py`
**Transport:** stdio (local subprocess, no network exposure)
**Used by:** `medication_agent` and `appointment_agent`

| Tool | Purpose |
|------|---------|
| `get_medication_schedule` | Retrieves all medications for a patient with dosing times and conditions treated |
| `log_medication_taken` | Records a confirmed dose with timestamp — updates adherence history |
| `get_upcoming_appointments` | Returns all doctor visits within a configurable look-ahead window (default 14 days) |
| `schedule_appointment` | Records a **simulated** in-memory appointment entry (`simulated_pending_confirmation`); does not book a real clinic visit |
| `send_caregiver_alert` | Logs a **simulated** in-memory alert (`simulated_alert_logged`); sends no real SMS, email, or push notification |

The in-memory store (`_MEDICATION_DB`, `_APPOINTMENT_DB`) is pre-seeded with two synthetic demo records (`P001`, `P002`) and resets on restart.

---

## HITL Flow (Human-in-the-Loop)

The Elder Care Assistant is designed with caregivers as active decision-makers, not passive observers:

1. **Medication Logging** — The agent surfaces what's due and what's been missed, but the caregiver confirms and instructs the agent to log doses. The agent does not auto-log without a caregiver message.

2. **Appointment Scheduling (Simulated)** — The agent creates an in-memory `simulated_pending_confirmation` record. It does not contact any clinic or finalize real bookings.

3. **Caregiver Alerts (Simulated)** — Alerts are logged in memory only (`simulated_in_memory`). No real SMS, email, or push notifications are dispatched.

This keeps the prototype focused on administrative tracking workflows while ensuring users and qualified healthcare professionals remain solely responsible for all health and medical decisions.

---

## Demo Walkthrough

Refer to the three sample test cases in [README.md](README.md):

**Case 1 — Medication Schedule Lookup**
User asks for P001's medications → orchestrator routes to `medication_agent` → MCP `get_medication_schedule` returns Metformin, Lisinopril, Aspirin → caregiver sees full schedule with times.

**Case 2 — Log a Dose Taken**
Caregiver reports P001 took Metformin → `medication_agent` calls `log_medication_taken` → adherence record updated with timestamp → confirmation shown in playground.

**Case 3 — Simulated Appointment Entry**
Caregiver requests a demo neurology visit → `appointment_agent` calls `schedule_appointment` → in-memory record created with `simulated_pending_confirmation` status → full simulated summary returned.

---

## Impact / Value Statement

**Who benefits:**
- **Elderly patients** — receive consistent medication reminders and never miss a specialist visit
- **Family caregivers** — get a single conversational interface instead of juggling spreadsheets, phone calls, and reminder apps
- **Healthcare providers** — see improved appointment adherence and medication compliance

**Why it matters:**
Medication non-adherence is a major public health challenge. This educational prototype explores how conversational agents, MCP tools, and pre-LLM guardrails can support administrative tracking demonstrations. **It is not a medical device, is not clinically validated or HIPAA-compliant, and must not be used in real clinical settings or relied upon for real patient care.**
