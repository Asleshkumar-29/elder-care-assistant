"""
Elder Care Assistant — MCP Server (stdio transport, educational prototype)
Exposes 5 domain tools backed by an in-memory synthetic demo store:
medication schedule, adherence logging, appointment retrieval,
simulated appointment scheduling, and simulated caregiver alerts.

IMPORTANT: Educational prototype ONLY — not medical advice, not HIPAA-compliant,
no real notifications are sent, and no real clinic appointments are booked.
"""

import asyncio
import json
from datetime import datetime, timedelta, timezone
from typing import Any

from mcp import types
from mcp.server import Server
from mcp.server.stdio import stdio_server

# ─────────────────────────────────────────────────────────────────────────────
# In-memory synthetic demo store (resets on restart; NOT real patient data)
# ─────────────────────────────────────────────────────────────────────────────

_ALLOWED_ALERT_TYPES = {
    "MISSED_DOSE",
    "APPOINTMENT_REMINDER",
    "HEALTH_UPDATE",
    "URGENT",
}
_ALLOWED_SEVERITIES = {"INFO", "WARNING", "CRITICAL"}

_MEDICATION_DB: dict[str, list[dict[str, Any]]] = {
    "P001": [
        {
            "name": "Metformin 500mg",
            "schedule": "08:00, 20:00",
            "condition": "Diabetes",
            "last_taken": None,
        },
        {
            "name": "Lisinopril 10mg",
            "schedule": "09:00",
            "condition": "Hypertension",
            "last_taken": None,
        },
        {
            "name": "Aspirin 81mg",
            "schedule": "08:00",
            "condition": "Cardiac",
            "last_taken": None,
        },
    ],
    "P002": [
        {
            "name": "Atorvastatin 20mg",
            "schedule": "21:00",
            "condition": "Cholesterol",
            "last_taken": None,
        },
        {
            "name": "Amlodipine 5mg",
            "schedule": "08:00",
            "condition": "Hypertension",
            "last_taken": None,
        },
    ],
}

_ADHERENCE_LOG: list[dict[str, Any]] = []

_APPOINTMENT_DB: dict[str, list[dict[str, Any]]] = {
    "P001": [
        {
            "id": "APT001",
            "doctor": "Dr. Priya Sharma",
            "specialty": "Cardiology",
            "date": (datetime.now() + timedelta(days=3)).strftime("%Y-%m-%d"),
            "time": "10:30",
            "location": "City Heart Clinic",
            "status": "simulated_confirmed",
        },
        {
            "id": "APT002",
            "doctor": "Dr. Rajan Mehta",
            "specialty": "Endocrinology",
            "date": (datetime.now() + timedelta(days=10)).strftime("%Y-%m-%d"),
            "time": "14:00",
            "location": "Diabetes Care Center",
            "status": "simulated_confirmed",
        },
    ],
    "P002": [
        {
            "id": "APT003",
            "doctor": "Dr. Anita Verma",
            "specialty": "General Practitioner",
            "date": (datetime.now() + timedelta(days=5)).strftime("%Y-%m-%d"),
            "time": "11:00",
            "location": "Community Health Clinic",
            "status": "simulated_pending",
        }
    ],
}

_ALERT_LOG: list[dict[str, Any]] = []


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _json_response(payload: dict[str, Any]) -> list[types.TextContent]:
    return [types.TextContent(type="text", text=json.dumps(payload, indent=2))]


def _require_str(arguments: dict[str, Any], key: str, max_len: int = 200) -> str:
    value = arguments.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"'{key}' must be a non-empty string.")
    cleaned = value.strip()
    if len(cleaned) > max_len:
        raise ValueError(f"'{key}' exceeds maximum length of {max_len} characters.")
    return cleaned


def _match_medication(
    meds: list[dict[str, Any]], query: str
) -> tuple[dict[str, Any] | None, list[str]]:
    """Match a medication safely: exact full name first, else unique exact drug-name token."""
    norm = query.strip().lower()
    if len(norm) < 2:
        return None, []

    for med in meds:
        if med["name"].lower() == norm:
            return med, []

    first_word_matches = [med for med in meds if med["name"].lower().split()[0] == norm]
    if len(first_word_matches) == 1:
        return first_word_matches[0], []
    if len(first_word_matches) > 1:
        return None, [m["name"] for m in first_word_matches]

    return None, []


# ─────────────────────────────────────────────────────────────────────────────
# MCP Server Setup
# ─────────────────────────────────────────────────────────────────────────────

server = Server("elder-care-mcp")


@server.list_tools()
async def list_tools() -> list[types.Tool]:
    return [
        types.Tool(
            name="get_medication_schedule",
            description=(
                "Retrieve the simulated demo medication schedule for a patient "
                "(educational prototype only — not medical advice; verify against official prescriptions)."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "patient_id": {
                        "type": "string",
                        "description": "Demo patient identifier (e.g., P001)",
                    },
                },
                "required": ["patient_id"],
            },
        ),
        types.Tool(
            name="log_medication_taken",
            description=(
                "Record a simulated in-memory adherence entry indicating a caregiver reported "
                "a medication was taken (educational prototype only; resets on restart)."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "patient_id": {
                        "type": "string",
                        "description": "Demo patient identifier",
                    },
                    "medication_name": {
                        "type": "string",
                        "description": "Exact or unambiguous medication name",
                    },
                    "taken_at": {
                        "type": "string",
                        "description": "Optional ISO-8601 timestamp when taken (defaults to current UTC time)",
                    },
                },
                "required": ["patient_id", "medication_name"],
            },
        ),
        types.Tool(
            name="get_upcoming_appointments",
            description=(
                "Retrieve upcoming simulated demo appointments for a patient, sorted by date "
                "(excludes past dates; educational prototype only)."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "patient_id": {
                        "type": "string",
                        "description": "Demo patient identifier",
                    },
                    "days_ahead": {
                        "type": "integer",
                        "description": "Number of days ahead to include (0-365, default: 14)",
                    },
                },
                "required": ["patient_id"],
            },
        ),
        types.Tool(
            name="schedule_appointment",
            description=(
                "Create a simulated in-memory appointment request record. "
                "Does NOT book a real clinic or doctor appointment."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "patient_id": {
                        "type": "string",
                        "description": "Demo patient identifier",
                    },
                    "doctor": {
                        "type": "string",
                        "description": "Doctor's full name (fictional in demos)",
                    },
                    "specialty": {"type": "string", "description": "Medical specialty"},
                    "date": {
                        "type": "string",
                        "description": "Appointment date (YYYY-MM-DD)",
                    },
                    "time": {
                        "type": "string",
                        "description": "Appointment time (HH:MM, 24-hour)",
                    },
                    "location": {
                        "type": "string",
                        "description": "Clinic or hospital name (fictional in demos)",
                    },
                },
                "required": [
                    "patient_id",
                    "doctor",
                    "specialty",
                    "date",
                    "time",
                    "location",
                ],
            },
        ),
        types.Tool(
            name="send_caregiver_alert",
            description=(
                "Log a simulated in-memory caregiver alert record. "
                "NO real SMS, email, or push notification is sent. "
                "For medical emergencies, users must contact local emergency services (911/112/999)."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "patient_id": {
                        "type": "string",
                        "description": "Demo patient identifier",
                    },
                    "alert_type": {
                        "type": "string",
                        "enum": sorted(_ALLOWED_ALERT_TYPES),
                        "description": "Type of simulated alert",
                    },
                    "message": {
                        "type": "string",
                        "description": "Alert message content",
                    },
                    "severity": {
                        "type": "string",
                        "enum": sorted(_ALLOWED_SEVERITIES),
                        "description": "Alert severity level",
                    },
                },
                "required": ["patient_id", "alert_type", "message", "severity"],
            },
        ),
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict[str, Any]) -> list[types.TextContent]:
    args = arguments or {}
    try:
        if name == "get_medication_schedule":
            patient_id = _require_str(args, "patient_id", max_len=64)
            meds = _MEDICATION_DB.get(patient_id, [])
            if not meds:
                return _json_response(
                    {
                        "status": "not_found",
                        "simulated": True,
                        "patient_id": patient_id,
                        "medications": [],
                    }
                )
            return _json_response(
                {
                    "status": "ok",
                    "simulated": True,
                    "patient_id": patient_id,
                    "medication_count": len(meds),
                    "medications": meds,
                    "note": "Simulated demo data only — verify all schedules with a prescription label, pharmacist, or doctor.",
                }
            )

        elif name == "log_medication_taken":
            patient_id = _require_str(args, "patient_id", max_len=64)
            med_name = _require_str(args, "medication_name", max_len=120)
            taken_at_raw = args.get("taken_at")
            if taken_at_raw is None:
                taken_at = _utc_now_iso()
            else:
                taken_at = _require_str(args, "taken_at", max_len=64)
                # Basic ISO-8601 sanity check
                datetime.fromisoformat(taken_at.replace("Z", "+00:00"))

            meds = _MEDICATION_DB.get(patient_id)
            if not meds:
                return _json_response(
                    {
                        "status": "patient_not_found",
                        "simulated": True,
                        "patient_id": patient_id,
                    }
                )

            matched_med, ambiguous = _match_medication(meds, med_name)
            if ambiguous:
                return _json_response(
                    {
                        "status": "ambiguous_medication",
                        "simulated": True,
                        "patient_id": patient_id,
                        "matches": ambiguous,
                        "error": "Multiple medications matched. Please specify the exact medication name.",
                    }
                )
            if matched_med is None:
                return _json_response(
                    {
                        "status": "medication_not_found",
                        "simulated": True,
                        "patient_id": patient_id,
                        "medication_name": med_name,
                    }
                )

            matched_med["last_taken"] = taken_at
            log_entry = {
                "patient_id": patient_id,
                "medication": matched_med["name"],
                "taken_at": taken_at,
                "logged_at": _utc_now_iso(),
            }
            _ADHERENCE_LOG.append(log_entry)

            return _json_response(
                {
                    "status": "simulated_logged",
                    "simulated": True,
                    "entry": log_entry,
                    "note": "Simulated in-memory log entry only — resets when the server restarts.",
                }
            )

        elif name == "get_upcoming_appointments":
            patient_id = _require_str(args, "patient_id", max_len=64)
            days_ahead = args.get("days_ahead", 14)
            if (
                not isinstance(days_ahead, int)
                or isinstance(days_ahead, bool)
                or not (0 <= days_ahead <= 365)
            ):
                raise ValueError("'days_ahead' must be an integer between 0 and 365.")

            today = datetime.now().date()
            cutoff = today + timedelta(days=days_ahead)

            appointments = _APPOINTMENT_DB.get(patient_id, [])
            upcoming = []
            for apt in appointments:
                try:
                    apt_date = datetime.strptime(apt["date"], "%Y-%m-%d").date()
                except (KeyError, ValueError, TypeError):
                    continue
                if today <= apt_date <= cutoff:
                    upcoming.append(apt)
            upcoming.sort(key=lambda x: (x["date"], x.get("time", "")))

            return _json_response(
                {
                    "status": "ok",
                    "simulated": True,
                    "patient_id": patient_id,
                    "days_ahead": days_ahead,
                    "appointment_count": len(upcoming),
                    "appointments": upcoming,
                    "note": "Simulated demo appointments only — not connected to any clinic EHR or calendar.",
                }
            )

        elif name == "schedule_appointment":
            patient_id = _require_str(args, "patient_id", max_len=64)
            doctor = _require_str(args, "doctor", max_len=120)
            specialty = _require_str(args, "specialty", max_len=120)
            date_str = _require_str(args, "date", max_len=10)
            time_str = _require_str(args, "time", max_len=5)
            location = _require_str(args, "location", max_len=160)

            datetime.strptime(date_str, "%Y-%m-%d")
            datetime.strptime(time_str, "%H:%M")

            existing = _APPOINTMENT_DB.setdefault(patient_id, [])
            apt_id = f"APT{len(existing) + 100:03d}"
            new_apt = {
                "id": apt_id,
                "doctor": doctor,
                "specialty": specialty,
                "date": date_str,
                "time": time_str,
                "location": location,
                "status": "simulated_pending_confirmation",
                "created_at": _utc_now_iso(),
            }
            existing.append(new_apt)

            return _json_response(
                {
                    "status": "simulated_pending_confirmation",
                    "simulated": True,
                    "appointment": new_apt,
                    "note": "Simulated in-memory record only — no real clinic appointment was booked.",
                }
            )

        elif name == "send_caregiver_alert":
            patient_id = _require_str(args, "patient_id", max_len=64)
            alert_type = _require_str(args, "alert_type", max_len=40)
            severity = _require_str(args, "severity", max_len=20)
            message = _require_str(args, "message", max_len=1000)

            if alert_type not in _ALLOWED_ALERT_TYPES:
                raise ValueError(
                    f"'alert_type' must be one of {sorted(_ALLOWED_ALERT_TYPES)}."
                )
            if severity not in _ALLOWED_SEVERITIES:
                raise ValueError(
                    f"'severity' must be one of {sorted(_ALLOWED_SEVERITIES)}."
                )

            alert = {
                "id": f"ALT{len(_ALERT_LOG) + 1:04d}",
                "patient_id": patient_id,
                "alert_type": alert_type,
                "message": message,
                "severity": severity,
                "sent_at": _utc_now_iso(),
                "channel": "simulated_in_memory",
            }
            _ALERT_LOG.append(alert)

            return _json_response(
                {
                    "status": "simulated_alert_logged",
                    "simulated": True,
                    "alert": alert,
                    "note": (
                        "Simulated in-memory log only — NO real SMS, email, or push notification "
                        "was sent. For emergencies, contact local emergency services (911/112/999)."
                    ),
                }
            )

        else:
            return _json_response({"status": "error", "error": f"Unknown tool: {name}"})

    except ValueError as exc:
        return _json_response({"status": "error", "error": str(exc)})


# ─────────────────────────────────────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────────────────────────────────────


async def main() -> None:
    async with stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream,
            write_stream,
            server.create_initialization_options(),
        )


if __name__ == "__main__":
    asyncio.run(main())
