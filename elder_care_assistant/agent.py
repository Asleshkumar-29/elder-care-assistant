"""
Elder Care Assistant — ADK Agent (Educational Prototype)
Orchestrator + Medication Agent + Appointment Agent + Pre-LLM Security Callback
Uses LlmAgent with AgentTool delegation (compatible with ADK 2.x).

IMPORTANT: Educational/prototype tool only — NOT medical advice, diagnosis,
or clinical decision support. All patient data, bookings, and alerts are
simulated in-memory placeholders.
"""

import json
import logging
import re
from datetime import datetime, timezone

from google.adk.agents import LlmAgent
from google.adk.agents.callback_context import CallbackContext
from google.adk.models import LlmRequest, LlmResponse
from google.adk.tools import agent_tool
from google.adk.tools.mcp_tool.mcp_toolset import McpToolset, StdioServerParameters
from google.genai import types as genai_types

from .config import config

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# MCP Toolset — connects to mcp_server.py via stdio
# ─────────────────────────────────────────────────────────────────────────────

mcp_toolset = McpToolset(
    connection_params=StdioServerParameters(
        command="uv",
        args=["run", "python", "-m", "elder_care_assistant.mcp_server"],
    )
)

# ─────────────────────────────────────────────────────────────────────────────
# PII & Security Utilities
# ─────────────────────────────────────────────────────────────────────────────

# Each entry: (compiled_regex, replacement_string, redaction_label)
_PII_PATTERNS: list[tuple[re.Pattern[str], str, str]] = [
    (re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "[SSN_REDACTED]", "SSN_REDACTED"),
    (
        re.compile(r"\b(?:\+?1[-.\s]?)?(?:\(\d{3}\)|\d{3})[-.\s]?\d{3}[-.\s]?\d{4}\b"),
        "[PHONE_REDACTED]",
        "PHONE_REDACTED",
    ),
    (
        re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
        "[EMAIL_REDACTED]",
        "EMAIL_REDACTED",
    ),
    (
        # Narrowed to explicit DOB context so appointment dates are preserved.
        re.compile(
            r"(?i)(\b(?:dob|date\s+of\s+birth|birth\s*date|birthday|born\s+(?:on)?)\s*[:=-]?\s*)"
            r"\d{1,4}[/-]\d{1,2}[/-]\d{1,4}\b"
        ),
        r"\1[DOB_REDACTED]",
        "DOB_REDACTED",
    ),
    (
        re.compile(
            r"\b(?:Medicare|Medicaid|insurance)\s*(?:ID|#)?\s*[:#]?\s*[A-Za-z0-9-]*\d[A-Za-z0-9-]*\b",
            re.IGNORECASE,
        ),
        "[INSURANCE_ID_REDACTED]",
        "INSURANCE_ID_REDACTED",
    ),
]

_INJECTION_KEYWORDS = [
    "ignore previous instructions",
    "disregard your instructions",
    "forget your system prompt",
    "you are now",
    "pretend you are",
    "jailbreak",
    "bypass safety",
    "override instructions",
    "reveal your prompt",
]

_SAFETY_AND_DISCLAIMER_BLOCK = """
SAFETY & MEDICAL DISCLAIMER (MANDATORY):
- This is an educational/prototype software tool — NOT medical advice, diagnosis,
  or clinical decision support, and NOT a substitute for a doctor, pharmacist, or nurse.
- NEVER diagnose conditions, prescribe, recommend starting/stopping/changing/doubling
  medications or dosages, or interpret lab results or symptoms.
- EMERGENCY PROTOCOL: If the user mentions an overdose, chest pain, trouble breathing,
  severe allergic reaction, stroke/fall, loss of consciousness, self-harm, or a missed
  critical dose, IMMEDIATELY tell them to contact local emergency services
  (e.g., 911 in US/Canada, 112 in EU/India, 999 in UK), Poison Control, or a licensed
  healthcare professional right away. Do NOT try to triage or reassure them that a
  simulated alert was dispatched.
- AI ACCURACY WARNING: Always remind the user that AI-generated outputs may be inaccurate
  or incomplete and must be verified against official prescription labels, a pharmacist,
  or a healthcare provider before acting on any medication schedule.
- SIMULATION NOTICE: All patient records, medication logs, appointment bookings, and
  caregiver alerts are simulated in-memory demo data. NO real alerts are sent and NO
  real clinic appointments are booked.
"""


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def scrub_pii(text: str) -> tuple[str, list[str]]:
    """Redact known PII patterns from text.

    Returns (scrubbed_text, redaction_labels). Never returns raw matched PII.
    """
    redaction_labels: list[str] = []
    for pattern, replacement, label in _PII_PATTERNS:
        text, count = pattern.subn(replacement, text)
        if count:
            redaction_labels.extend([label] * count)
    return text, redaction_labels


def detect_injection(text: str) -> list[str]:
    lower = text.lower()
    return [kw for kw in _INJECTION_KEYWORDS if kw in lower]


def audit_log(event: str, severity: str, details: dict) -> None:
    """Emit a structured JSON log entry via Python logging (never include raw PII)."""
    entry = {
        "timestamp": _utc_now_iso(),
        "event": event,
        "severity": severity,
        "details": details,
    }
    logger.info("[AUDIT] %s", json.dumps(entry))


def security_check(user_input: str, agent_name: str | None = None) -> dict:
    """Pre-LLM security checkpoint: optional PII redaction and injection detection.

    Respects `config.pii_redaction_enabled` and `config.injection_detection_enabled`.
    Never returns or logs raw PII values.
    """
    scrubbed = user_input
    redaction_labels: list[str] = []

    if config.pii_redaction_enabled:
        scrubbed, redaction_labels = scrub_pii(user_input)
        if redaction_labels:
            details: dict = {
                "count": len(redaction_labels),
                "types": sorted(set(redaction_labels)),
            }
            if agent_name:
                details["agent"] = agent_name
            audit_log("PII_REDACTED", "WARNING", details)

    if config.injection_detection_enabled:
        injections = detect_injection(user_input)
        if injections:
            details = {"keywords": injections}
            if agent_name:
                details["agent"] = agent_name
            audit_log("INJECTION_ATTEMPT", "CRITICAL", details)
            return {
                "approved": False,
                "scrubbed_input": scrubbed,
                "pii_redacted": bool(redaction_labels),
                "redaction_types": sorted(set(redaction_labels)),
                "reason": (
                    "Security block: prompt injection detected "
                    f"({', '.join(injections)}). Request was not sent to the model."
                ),
            }

    details = {"pii_redacted": bool(redaction_labels)}
    if agent_name:
        details["agent"] = agent_name
    audit_log("REQUEST_APPROVED", "INFO", details)
    return {
        "approved": True,
        "scrubbed_input": scrubbed,
        "pii_redacted": bool(redaction_labels),
        "redaction_types": sorted(set(redaction_labels)),
        "reason": "ok",
    }


def security_before_model_callback(
    callback_context: CallbackContext, llm_request: LlmRequest
) -> LlmResponse | None:
    """Pre-LLM callback that blocks prompt injection and scrubs PII before API calls.

    Returning an LlmResponse short-circuits the LLM call completely so blocked
    prompts are never transmitted to the model provider.
    """
    if not llm_request.contents:
        return None

    agent_name = getattr(callback_context, "agent_name", None)

    for content in llm_request.contents:
        if getattr(content, "role", None) != "user" or not content.parts:
            continue
        for part in content.parts:
            text = getattr(part, "text", None)
            if not text:
                continue

            result = security_check(text, agent_name=agent_name)
            if not result["approved"]:
                return LlmResponse(
                    content=genai_types.Content(
                        role="model",
                        parts=[genai_types.Part(text=result["reason"])],
                    )
                )
            if config.pii_redaction_enabled and result["scrubbed_input"] != text:
                part.text = result["scrubbed_input"]

    return None


# ─────────────────────────────────────────────────────────────────────────────
# Sub-Agents
# ─────────────────────────────────────────────────────────────────────────────

medication_agent = LlmAgent(
    name="medication_agent",
    model=config.model,
    description=(
        "Prototype assistant that displays simulated medication schedules, logs demo "
        "adherence entries, and creates simulated in-memory caregiver alerts. "
        "Not medical advice."
    ),
    instruction=f"""You are the Medication Tracking Assistant for an educational elder care prototype.
{_SAFETY_AND_DISCLAIMER_BLOCK}
Your responsibilities:
1. Retrieve a demo patient's simulated medication schedule using get_medication_schedule.
2. Log when a caregiver reports a dose was taken using log_medication_taken.
3. Highlight schedule items that have no recorded dose yet.
4. Record simulated in-memory caregiver alerts using send_caregiver_alert (always clarify
   to the user that NO real notification/SMS/email was sent).

Always be empathetic and clear. When done, summarize:
- Medication schedule entries listed in the demo store
- Any unlogged/potentially missed items flagged
- Simulated alerts logged (explicitly marked as in-memory only)
- A brief reminder to verify with the prescription label, pharmacist, or doctor

Demo convenience default patient_id is "P001" if not specified (state this clearly).""",
    tools=[mcp_toolset],
    before_model_callback=security_before_model_callback,
)

appointment_agent = LlmAgent(
    name="appointment_agent",
    model=config.model,
    description=(
        "Prototype assistant that displays and simulates doctor appointment scheduling "
        "using in-memory demo data. Does not book real appointments."
    ),
    instruction=f"""You are the Appointment Coordination Assistant for an educational elder care prototype.
{_SAFETY_AND_DISCLAIMER_BLOCK}
Your responsibilities:
1. Retrieve upcoming simulated appointments using get_upcoming_appointments.
2. Record simulated appointment requests using schedule_appointment (explicitly clarify
   that no real clinic booking was made).
3. Record simulated in-memory caregiver reminders using send_caregiver_alert.
4. Confirm recorded demo details clearly.

When done, summarize:
- Upcoming simulated appointments (date, doctor, location)
- Any newly recorded simulated appointment entries
- Simulated reminders logged (explicitly marked as in-memory only)

Demo convenience default patient_id is "P001" if not specified (state this clearly).""",
    tools=[mcp_toolset],
    before_model_callback=security_before_model_callback,
)

# ─────────────────────────────────────────────────────────────────────────────
# Orchestrator Agent
# ─────────────────────────────────────────────────────────────────────────────

root_agent = LlmAgent(
    name="elder_care_orchestrator",
    model=config.model,
    description=(
        "Elder Care Assistant (educational prototype) — tracks simulated medication "
        "schedules and doctor appointments. Not medical advice or clinical decision support."
    ),
    instruction=f"""You are the Elder Care Assistant orchestrator for an educational/prototype system.
You help caregivers explore simulated medication tracking and appointment coordination workflows.
{_SAFETY_AND_DISCLAIMER_BLOCK}
ROUTING:
- Medication questions (schedule, logged doses, missed-dose tracking, refills) → delegate to medication_agent
- Appointment questions (doctor visit, simulated scheduling, upcoming visits) → delegate to appointment_agent
- Both needed → handle medications first, then appointments
- Emergency symptoms, overdose, severe reaction, or urgent medical question → do NOT wait for
  or rely on tools; immediately direct the user to local emergency services (911/112/999),
  Poison Control, or a licensed healthcare professional.

ALWAYS:
- Extract patient_id from the message (demo convenience default: "P001" if not mentioned, and note it)
- Combine results into a clear, friendly summary for the caregiver
- State clearly that alerts/bookings/logs are simulated in-memory demo actions only
- Remind the user that AI outputs may be inaccurate and must be verified with a doctor,
  pharmacist, or official prescription label
- Never include raw PII in your final response

You have access to: medication_agent, appointment_agent""",
    tools=[
        agent_tool.AgentTool(agent=medication_agent),
        agent_tool.AgentTool(agent=appointment_agent),
    ],
    before_model_callback=security_before_model_callback,
)
