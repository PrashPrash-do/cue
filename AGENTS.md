# AGENTS.md

Cue: a Python desktop agent with a FastAPI server and a static web UI.

## Before you finish

Run `ruff check . && python -m unittest` and fix every error.

## Rules

- When a mistake repeats, add a lint rule or test for it, not another line here.
- Do not disable a check to make it pass. Fix the root cause.
- Run the app and check the changed screen or command before calling it done.
- Safety checks in cue/safety.py need a test for every change.
- Never commit API keys, passwords or private documents. Keys go in `.env` or GitHub secrets.
