"""
Elder Care Assistant — MCP Server (stdio transport)
Exposes 5 domain tools: medication schedule, adherence logging,
appointment retrieval, appointment scheduling, and caregiver alerts.
"""

import json
import asyncio
from datetime import datetime, timedelta
from typing import Any

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp import types

# ─────────────────────────────────────────────────────────────────────────────
# In-memory data store (replace with DB in production)
# ─────────────────────────────────────────────────────────────────────────────

_MEDICATION_DB: dict[str, list[dict]] = {
    "P001": [
        {"name": "Metformin 500mg", "schedule": "08:00, 20:00", "condition": "Diabetes", "last_taken": None},
        {"name": "Lisinopril 10mg", "schedule": "09:00", "condition": "Hypertension", "last_taken": None},
        {"name": "Aspirin 81mg", "schedule": "08:00", "condition": "Cardiac", "last_taken": None},
    ],
    "P002": [
        {"name": "Atorvastatin 20mg", "schedule": "21:00", "condition": "Cholesterol", "last_taken": None},
        {"name": "Amlodipine 5mg", "schedule": "08:00", "condition": "Hypertension", "last_taken": None},
    ],
}

_ADHERENCE_LOG: list[dict] = []

_APPOINTMENT_DB: dict[str, list[dict]] = {
    "P001": [
        {
            "id": "APT001",
            "doctor": "Dr. Priya Sharma",
            "specialty": "Cardiology",
            "date": (datetime.now() + timedelta(days=3)).strftime("%Y-%m-%d"),
            "time": "10:30",
            "location": "City Heart Clinic",
            "status": "confirmed",
        },
        {
            "id": "APT002",
            "doctor": "Dr. Rajan Mehta",
            "specialty": "Endocrinology",
            "date": (datetime.now() + timedelta(days=10)).strftime("%Y-%m-%d"),
            "time": "14:00",
            "location": "Diabetes Care Center",
            "status": "confirmed",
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
            "status": "pending",
        }
    ],
}

_ALERT_LOG: list[dict] = []

# ─────────────────────────────────────────────────────────────────────────────
# MCP Server Setup
# ─────────────────────────────────────────────────────────────────────────────

server = Server("elder-care-mcp")


@server.list_tools()
async def list_tools() -> list[types.Tool]:
    return [
        types.Tool(
            name="get_medication_schedule",
            description="Retrieve the full medication schedule for a patient, including drug names, dosing times, and conditions treated.",
            inputSchema={
                "type": "object",
                "properties": {
                    "patient_id": {"type": "string", "description": "Patient identifier (e.g., P001)"},
                },
                "required": ["patient_id"],
            },
        ),
        types.Tool(
            name="log_medication_taken",
            description="Record that a patient has taken a specific medication at a given time.",
            inputSchema={
                "type": "object",
                "properties": {
                    "patient_id": {"type": "string", "description": "Patient identifier"},
                    "medication_name": {"type": "string", "description": "Name of the medication taken"},
                    "taken_at": {"type": "string", "description": "ISO timestamp when taken (defaults to now if omitted)"},
                },
                "required": ["patient_id", "medication_name"],
            },
        ),
        types.Tool(
            name="get_upcoming_appointments",
            description="Retrieve all upcoming doctor appointments for a patient, sorted by date.",
            inputSchema={
                "type": "object",
                "properties": {
                    "patient_id": {"type": "string", "description": "Patient identifier"},
                    "days_ahead": {"type": "integer", "description": "Number of days to look ahead (default: 14)"},
                },
                "required": ["patient_id"],
            },
        ),
        types.Tool(
            name="schedule_appointment",
            description="Schedule a new doctor appointment for a patient.",
            inputSchema={
                "type": "object",
                "properties": {
                    "patient_id": {"type": "string", "description": "Patient identifier"},
                    "doctor": {"type": "string", "description": "Doctor's full name"},
                    "specialty": {"type": "string", "description": "Medical specialty"},
                    "date": {"type": "string", "description": "Appointment date (YYYY-MM-DD)"},
                    "time": {"type": "string", "description": "Appointment time (HH:MM)"},
                    "location": {"type": "string", "description": "Clinic or hospital name"},
                },
                "required": ["patient_id", "doctor", "specialty", "date", "time", "location"],
            },
        ),
        types.Tool(
            name="send_caregiver_alert",
            description="Send an alert notification to the caregiver for a patient event (missed dose, upcoming appointment, etc.).",
            inputSchema={
                "type": "object",
                "properties": {
                    "patient_id": {"type": "string", "description": "Patient identifier"},
                    "alert_type": {
                        "type": "string",
                        "enum": ["MISSED_DOSE", "APPOINTMENT_REMINDER", "HEALTH_UPDATE", "URGENT"],
                        "description": "Type of alert",
                    },
                    "message": {"type": "string", "description": "Alert message content"},
                    "severity": {
                        "type": "string",
                        "enum": ["INFO", "WARNING", "CRITICAL"],
                        "description": "Alert severity level",
                    },
                },
                "required": ["patient_id", "alert_type", "message", "severity"],
            },
        ),
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict[str, Any]) -> list[types.TextContent]:

    if name == "get_medication_schedule":
        patient_id = arguments["patient_id"]
        meds = _MEDICATION_DB.get(patient_id, [])
        if not meds:
            result = {"status": "not_found", "patient_id": patient_id, "medications": []}
        else:
            result = {
                "status": "ok",
                "patient_id": patient_id,
                "medication_count": len(meds),
                "medications": meds,
            }
        return [types.TextContent(type="text", text=json.dumps(result, indent=2))]

    elif name == "log_medication_taken":
        patient_id = arguments["patient_id"]
        med_name = arguments["medication_name"]
        taken_at = arguments.get("taken_at", datetime.utcnow().isoformat() + "Z")

        # Update in-memory schedule
        meds = _MEDICATION_DB.get(patient_id, [])
        updated = False
        for med in meds:
            if med_name.lower() in med["name"].lower():
                med["last_taken"] = taken_at
                updated = True
                break

        log_entry = {
            "patient_id": patient_id,
            "medication": med_name,
            "taken_at": taken_at,
            "logged_at": datetime.utcnow().isoformat() + "Z",
        }
        _ADHERENCE_LOG.append(log_entry)

        result = {
            "status": "logged" if updated else "medication_not_found",
            "entry": log_entry,
        }
        return [types.TextContent(type="text", text=json.dumps(result, indent=2))]

    elif name == "get_upcoming_appointments":
        patient_id = arguments["patient_id"]
        days_ahead = arguments.get("days_ahead", 14)
        cutoff = datetime.now() + timedelta(days=days_ahead)

        appointments = _APPOINTMENT_DB.get(patient_id, [])
        upcoming = [
            apt for apt in appointments
            if datetime.strptime(apt["date"], "%Y-%m-%d") <= cutoff
        ]
        upcoming.sort(key=lambda x: x["date"])

        result = {
            "status": "ok",
            "patient_id": patient_id,
            "days_ahead": days_ahead,
            "appointment_count": len(upcoming),
            "appointments": upcoming,
        }
        return [types.TextContent(type="text", text=json.dumps(result, indent=2))]

    elif name == "schedule_appointment":
        patient_id = arguments["patient_id"]
        apt_id = f"APT{len(_APPOINTMENT_DB.get(patient_id, [])) + 100:03d}"
        new_apt = {
            "id": apt_id,
            "doctor": arguments["doctor"],
            "specialty": arguments["specialty"],
            "date": arguments["date"],
            "time": arguments["time"],
            "location": arguments["location"],
            "status": "pending_confirmation",
            "created_at": datetime.utcnow().isoformat() + "Z",
        }
        if patient_id not in _APPOINTMENT_DB:
            _APPOINTMENT_DB[patient_id] = []
        _APPOINTMENT_DB[patient_id].append(new_apt)

        result = {"status": "scheduled", "appointment": new_apt}
        return [types.TextContent(type="text", text=json.dumps(result, indent=2))]

    elif name == "send_caregiver_alert":
        alert = {
            "id": f"ALT{len(_ALERT_LOG) + 1:04d}",
            "patient_id": arguments["patient_id"],
            "alert_type": arguments["alert_type"],
            "message": arguments["message"],
            "severity": arguments["severity"],
            "sent_at": datetime.utcnow().isoformat() + "Z",
            "channel": "in-app",  # extend to SMS/email in production
        }
        _ALERT_LOG.append(alert)

        result = {"status": "alert_sent", "alert": alert}
        return [types.TextContent(type="text", text=json.dumps(result, indent=2))]

    else:
        return [types.TextContent(type="text", text=json.dumps({"error": f"Unknown tool: {name}"}))]


# ─────────────────────────────────────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────────────────────────────────────

async def main():
    async with stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream,
            write_stream,
            server.create_initialization_options(),
        )


if __name__ == "__main__":
    asyncio.run(main())
