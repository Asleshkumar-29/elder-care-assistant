"""
Elder Care Assistant — FastAPI entry point (local educational prototype)

SECURITY NOTICE: This API has NO authentication and uses an in-memory session
store. Bind to 127.0.0.1 for local development only — do NOT expose to the
public internet without adding authentication, TLS, rate limiting, and proper
data protection. Not medical advice or clinical decision support.
"""

import logging

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types as genai_types
from pydantic import BaseModel, Field

from .agent import root_agent, security_check
from .config import config

logger = logging.getLogger(__name__)

app = FastAPI(
    title="Elder Care Assistant (Prototype)",
    description=(
        "Educational prototype for simulated medication tracking and doctor visit "
        "coordination. Not medical advice, diagnosis, or clinical decision support. "
        "No authentication — local use only."
    ),
    version="0.1.0",
)

session_service = InMemorySessionService()
runner = Runner(
    agent=root_agent,
    app_name="elder_care_assistant",
    session_service=session_service,
)


class QueryRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    session_id: str = Field(
        default="default",
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9_-]+$",
    )
    user_id: str = Field(
        default="caregiver",
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9_-]+$",
    )


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "model": config.model,
        "mode": "educational_prototype",
        "simulated_data_only": True,
    }


@app.post("/query")
async def query(payload: QueryRequest):
    # Pre-LLM security checkpoint runs BEFORE anything reaches the ADK runner / Gemini API.
    check = security_check(payload.message, agent_name="fastapi_query")
    if not check["approved"]:
        return JSONResponse(
            status_code=400,
            content={
                "response": check["reason"],
                "session_id": payload.session_id,
                "blocked": True,
                "pii_redacted": check["pii_redacted"],
            },
        )

    scrubbed_message = check["scrubbed_input"]

    try:
        session = await session_service.get_session(
            app_name="elder_care_assistant",
            user_id=payload.user_id,
            session_id=payload.session_id,
        )
        if session is None:
            session = await session_service.create_session(
                app_name="elder_care_assistant",
                user_id=payload.user_id,
                session_id=payload.session_id,
            )

        content = genai_types.Content(
            role="user",
            parts=[genai_types.Part(text=scrubbed_message)],
        )

        response_text = ""
        async for event in runner.run_async(
            user_id=payload.user_id,
            session_id=payload.session_id,
            new_message=content,
        ):
            if event.is_final_response() and event.content:
                for part in event.content.parts:
                    if part.text:
                        response_text += part.text
    except Exception:
        logger.exception("Unhandled error while processing /query request")
        return JSONResponse(
            status_code=500,
            content={
                "error": "Internal error processing request. Please try again later.",
                "session_id": payload.session_id,
            },
        )

    return JSONResponse(
        {
            "response": response_text,
            "session_id": payload.session_id,
            "pii_redacted": check["pii_redacted"],
            "disclaimer": (
                "Educational prototype only — not medical advice. Verify outputs with "
                "official prescriptions, a pharmacist, or a doctor."
            ),
        }
    )
