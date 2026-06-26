# Elder Care Assistant — Submission Write-Up

## Problem Statement

Over 700 million people worldwide are aged 65 or older, and that number is growing rapidly. Many elderly patients manage multiple chronic conditions — diabetes, hypertension, cardiac disease — each requiring daily medications at specific times and regular specialist visits. Missed doses and skipped appointments are the leading causes of preventable hospitalizations in this population.

Family caregivers — often managing this from a distance — have no reliable, intelligent system that:
- Tells them **which medications are due today** for their loved one
- **Logs adherence** so they know what was actually taken
- **Surfaces upcoming doctor appointments** at a glance
- **Schedules new visits** without phone tag
- **Alerts them immediately** when something is missed

Elder Care Assistant solves this with a conversational AI agent that handles all of it through a single chat interface.

---

## Solution Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                      User / Caregiver                           │
└──────────────────────────┬──────────────────────────────────────┘
                           │  message
                           ▼
┌─────────────────────────────────────────────────────────────────┐
│              🔐 Security Checkpoint                              │
│   PII Scrub (SSN, phone, DOB, email, insurance IDs)            │
│   Prompt Injection Detection → block if detected               │
│   Structured JSON Audit Log (INFO / WARNING / CRITICAL)        │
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

### ✅ Security Checkpoint
- **File:** `elder_care_assistant/agent.py` — `security_check()` function
- Called by the orchestrator as the first tool on every request
- Three controls: PII redaction, injection detection, audit logging
- See Security Design section below

### ✅ Agents CLI
- **File:** `Makefile`, `pyproject.toml`
- Project scaffolded via `agents-cli scaffold create elder-care-assistant --deployment-target agent_runtime`
- `make playground` / `make install` / `make run` / `make test` all defined
- Agent discovered by `adk web` via `root_agent` export in `elder_care_assistant/__init__.py`

---

## Security Design

### 1. PII Scrubbing
**What:** Regex-based redaction of 5 sensitive data types before any LLM processing.

| Pattern | Replacement | Why it matters |
|---------|-------------|----------------|
| SSN (`123-45-6789`) | `[SSN_REDACTED]` | Most sensitive patient identifier |
| Phone number | `[PHONE_REDACTED]` | Links patient to caregiver identity |
| Email address | `[EMAIL_REDACTED]` | HIPAA-adjacent contact info |
| Date of birth | `[DOB_REDACTED]` | Combined with name = re-identification risk |
| Insurance/Medicare ID | `[INSURANCE_ID_REDACTED]` | Fraud and identity theft vector |

**Implementation:** `scrub_pii()` in `agent.py` — runs on every user message before the LLM sees it.

### 2. Prompt Injection Detection
**What:** Keyword scan for 9 known injection phrases.

Detected phrases include: `"ignore previous instructions"`, `"jailbreak"`, `"bypass safety"`, `"you are now"`, `"reveal your prompt"`, and more.

**Response:** Request is immediately blocked. A `CRITICAL` severity audit log is emitted. The caregiver receives a safe refusal message with no LLM processing.

### 3. Structured JSON Audit Log
Every security event emits a JSON log entry with:
```json
{
  "timestamp": "2026-06-26T05:30:00Z",
  "event": "PII_REDACTED | INJECTION_ATTEMPT | REQUEST_APPROVED",
  "severity": "INFO | WARNING | CRITICAL",
  "details": { ... }
}
```
This creates a tamper-evident audit trail for compliance and incident review.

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
| `schedule_appointment` | Creates a new appointment record with doctor, specialty, date, time, and location |
| `send_caregiver_alert` | Dispatches a structured alert (MISSED_DOSE / APPOINTMENT_REMINDER / URGENT) with severity level |

The in-memory store (`_MEDICATION_DB`, `_APPOINTMENT_DB`) is pre-seeded with two sample patients (P001, P002) for demonstration. In production, this connects to a real EHR or scheduling system.

---

## HITL Flow (Human-in-the-Loop)

The Elder Care Assistant is designed with caregivers as active decision-makers, not passive observers:

1. **Medication Logging** — The agent surfaces what's due and what's been missed, but the caregiver confirms and instructs the agent to log doses. The agent does not auto-log without a caregiver message.

2. **Appointment Scheduling** — The agent proposes scheduling details and creates a `pending_confirmation` appointment. A real deployment would require the caregiver to confirm before the appointment is finalized with the clinic.

3. **Caregiver Alerts** — All alerts are sent to the caregiver channel (in-app, extendable to SMS/email). The caregiver decides the follow-up action.

This keeps the AI in an assistive role while ensuring a human remains responsible for all clinical decisions.

---

## Demo Walkthrough

Refer to the three sample test cases in [README.md](README.md):

**Case 1 — Medication Schedule Lookup**
User asks for P001's medications → orchestrator routes to `medication_agent` → MCP `get_medication_schedule` returns Metformin, Lisinopril, Aspirin → caregiver sees full schedule with times.

**Case 2 — Log a Dose Taken**
Caregiver reports P001 took Metformin → `medication_agent` calls `log_medication_taken` → adherence record updated with timestamp → confirmation shown in playground.

**Case 3 — Schedule a Doctor Appointment**
Caregiver requests a new neurology visit → `appointment_agent` calls `schedule_appointment` → appointment created with `pending_confirmation` status → full booking summary returned.

---

## Impact / Value Statement

**Who benefits:**
- **Elderly patients** — receive consistent medication reminders and never miss a specialist visit
- **Family caregivers** — get a single conversational interface instead of juggling spreadsheets, phone calls, and reminder apps
- **Healthcare providers** — see improved appointment adherence and medication compliance

**Why it matters:**
Medication non-adherence alone costs the US healthcare system over $500 billion annually and causes 125,000 preventable deaths. Elder Care Assistant directly addresses this by making adherence tracking effortless and caregiver coordination instant. The secure, auditable design means it can be trusted in real clinical settings.
