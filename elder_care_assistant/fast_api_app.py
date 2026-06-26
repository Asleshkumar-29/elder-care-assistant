"""
Elder Care Assistant — FastAPI entry point (ambient / event-driven mode)
"""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types as genai_types

from .agent import root_agent
from .config import config

app = FastAPI(
    title="Elder Care Assistant",
    description="AI concierge for medication tracking and doctor visit coordination",
    version="0.1.0",
)

session_service = InMemorySessionService()
runner = Runner(
    agent=root_agent,
    app_name="elder_care_assistant",
    session_service=session_service,
)


@app.get("/health")
async def health():
    return {"status": "ok", "model": config.model}


@app.post("/query")
async def query(request: Request):
    body = await request.json()
    user_message = body.get("message", "")
    session_id = body.get("session_id", "default")

    session = await session_service.get_session(
        app_name="elder_care_assistant",
        user_id="caregiver",
        session_id=session_id,
    )
    if session is None:
        session = await session_service.create_session(
            app_name="elder_care_assistant",
            user_id="caregiver",
            session_id=session_id,
        )

    content = genai_types.Content(
        role="user",
        parts=[genai_types.Part(text=user_message)],
    )

    response_text = ""
    async for event in runner.run_async(
        user_id="caregiver",
        session_id=session_id,
        new_message=content,
    ):
        if event.is_final_response() and event.content:
            for part in event.content.parts:
                if part.text:
                    response_text += part.text

    return JSONResponse({"response": response_text, "session_id": session_id})
