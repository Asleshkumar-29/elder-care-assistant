.PHONY: install playground run test lint

install:
	uv sync

# Windows users: run this instead of `make playground`:
#   uv run adk web elder_care_assistant --host 127.0.0.1 --port 18081 --reload_agents
playground:
	uv run adk web elder_care_assistant --host 127.0.0.1 --port 18081 --reload_agents

run:
	uv run uvicorn elder_care_assistant.fast_api_app:app --host 0.0.0.0 --port 8080 --reload

test:
	uv run pytest tests/ -v

lint:
	uv run ruff check elder_care_assistant/
	uv run ruff format --check elder_care_assistant/
