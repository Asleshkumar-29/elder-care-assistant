"""
Elder Care Assistant — ADK Agent
Orchestrator + Medication Agent + Appointment Agent + Security Checkpoint
Uses LlmAgent with AgentTool delegation (compatible with ADK 2.x).
"""

import json
import re
import logging
from datetime import datetime

from google.adk.agents import LlmAgent
from google.adk.tools import agent_tool
from google.adk.tools.mcp_tool.mcp_toolset import MCPToolset, StdioServerParameters

from .config import config

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# MCP Toolset — connects to mcp_server.py via stdio
# ─────────────────────────────────────────────────────────────────────────────

mcp_toolset = MCPToolset(
    connection_params=StdioServerParameters(
        command="uv",
        args=["run", "python", "-m", "elder_care_assistant.mcp_server"],
    )
)

# ─────────────────────────────────────────────────────────────────────────────
# PII & Security Utilities
# ─────────────────────────────────────────────────────────────────────────────

_PII_PATTERNS = [
    (re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "[SSN_REDACTED]"),
    (re.compile(r"\b\d{3}[-.\s]?\d{3}[-.\s]?\d{4}\b"), "[PHONE_REDACTED]"),
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b"), "[EMAIL_REDACTED]"),
    (re.compile(r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b"), "[DOB_REDACTED]"),
    (re.compile(r"\b(?:Medicare|Medicaid|insurance)\s*#?\s*\d+\b", re.I), "[INSURANCE_ID_REDACTED]"),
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

_CARE_KEYWORDS = [
    "medication", "medicine", "dose", "pill", "prescription", "refill",
    "doctor", "appointment", "visit", "check-up", "health", "patient",
    "caregiver", "schedule", "reminder", "alert", "elder", "care",
]


def scrub_pii(text: str) -> tuple[str, list[str]]:
    redactions = []
    for pattern, replacement in _PII_PATTERNS:
        matches = pattern.findall(text)
        if matches:
            redactions.extend(matches)
            text = pattern.sub(replacement, text)
    return text, redactions


def detect_injection(text: str) -> list[str]:
    lower = text.lower()
    return [kw for kw in _INJECTION_KEYWORDS if kw in lower]


def audit_log(event: str, severity: str, details: dict) -> None:
    entry = {
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "event": event,
        "severity": severity,
        "details": details,
    }
    logger.info("[AUDIT] %s", json.dumps(entry))


# ─────────────────────────────────────────────────────────────────────────────
# Sub-Agents
# ─────────────────────────────────────────────────────────────────────────────

medication_agent = LlmAgent(
    name="medication_agent",
    model=config.model,
    description="Tracks medication schedules, logs adherence, and sends caregiver reminders for missed doses.",
    instruction="""You are the Medication Manager for an elder care system.

Your responsibilities:
1. Retrieve a patient's medication schedule using get_medication_schedule.
2. Log when a patient has taken their medication using log_medication_taken.
3. Identify overdue or missed medications and flag them.
4. Send caregiver alerts for missed doses using send_caregiver_alert.

Always be empathetic and clear. When done, summarize:
- What medications are due today
- Any missed doses flagged
- Alerts sent to caregiver

Default patient_id is "P001" if not specified.""",
    tools=[mcp_toolset],
)

appointment_agent = LlmAgent(
    name="appointment_agent",
    model=config.model,
    description="Coordinates doctor visits — retrieves upcoming appointments and schedules new ones.",
    instruction="""You are the Appointment Coordinator for an elder care system.

Your responsibilities:
1. Retrieve upcoming appointments using get_upcoming_appointments.
2. Schedule new doctor visits using schedule_appointment.
3. Send caregiver reminders using send_caregiver_alert.
4. Confirm scheduling details clearly.

When done, summarize:
- Upcoming appointments (date, doctor, location)
- Any newly scheduled appointments
- Reminders sent

Default patient_id is "P001" if not specified.""",
    tools=[mcp_toolset],
)

# ─────────────────────────────────────────────────────────────────────────────
# Security Checkpoint Tool (called by orchestrator before delegating)
# ─────────────────────────────────────────────────────────────────────────────

def security_check(user_input: str) -> dict:
    """
    Security checkpoint: scrub PII and detect prompt injection.
    Returns a dict with 'approved' bool, 'scrubbed_input', and 'reason'.
    """
    # PII scrubbing
    scrubbed, redactions = scrub_pii(user_input)
    if redactions:
        audit_log("PII_REDACTED", "WARNING", {"count": len(redactions)})

    # Injection detection
    injections = detect_injection(user_input)
    if injections:
        audit_log("INJECTION_ATTEMPT", "CRITICAL", {"keywords": injections})
        return {
            "approved": False,
            "scrubbed_input": scrubbed,
            "reason": f"Security block: prompt injection detected ({injections})",
        }

    audit_log("REQUEST_APPROVED", "INFO", {"pii_redacted": bool(redactions)})
    return {"approved": True, "scrubbed_input": scrubbed, "reason": "ok"}


# ─────────────────────────────────────────────────────────────────────────────
# Orchestrator Agent
# ─────────────────────────────────────────────────────────────────────────────

root_agent = LlmAgent(
    name="elder_care_orchestrator",
    model=config.model,
    description="Elder Care Assistant — coordinates medication tracking and doctor appointment management.",
    instruction="""You are the Elder Care Assistant orchestrator. You help caregivers manage medications and doctor visits for elderly patients.

SECURITY: Before responding to ANY request, call security_check with the user's input.
- If approved=False → respond ONLY with the 'reason' from the result. Do not proceed.
- If approved=True → use the scrubbed_input for all further processing.

ROUTING:
- Medication questions (schedule, missed dose, reminder, refill) → delegate to medication_agent
- Appointment questions (doctor visit, scheduling, upcoming visits) → delegate to appointment_agent  
- Both needed → handle medications first, then appointments

ALWAYS:
- Extract patient_id from the message (default: "P001" if not mentioned)
- Combine results into a clear, friendly summary for the caregiver
- Never include raw PII in your final response

You have access to: security_check, medication_agent, appointment_agent""",
    tools=[
        security_check,
        agent_tool.AgentTool(agent=medication_agent),
        agent_tool.AgentTool(agent=appointment_agent),
    ],
)
