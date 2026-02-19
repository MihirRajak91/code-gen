# Schema-Aware Conversational UI Codegen POC

Minimal scaffold for a compiler-style pipeline:

1. SQL DDL -> Normalized schema + UI hints
2. Intent planning -> UIPlan
3. Deterministic compilation -> 4 sub-IRs
4. Stub emitter -> TSX/types/api files
5. Live collaboration channel via WebSocket
6. Monaco editor + Sandpack live preview in a three-panel UI

## Structure

- `backend/`: FastAPI API + LangGraph-based agent orchestration + IR/schema/emitter modules (managed with `uv` + `uv.lock`)
- `frontend/`: Vite + React + TypeScript + Tailwind app with chat, editor, IR debug, preview

## Backend Quickstart (uv)

```bash
uv sync --project backend --group dev
uv run --project backend uvicorn backend.main:app --reload
```

Backend runs on `http://localhost:8000`.

Set env vars for model calls:

```bash
LLM_PROVIDER=openai
OPENAI_API_KEY=<your_key>
DEFAULT_MODEL=gpt-4.1-mini
ORCHESTRATOR_MODEL=gpt-4.1-mini
SCHEMA_ANALYST_MODEL=gpt-4.1-mini
PLANNER_MODEL=gpt-4.1-mini
CRITIC_MODEL=gpt-4.1-mini
IR_COMPILER_MODEL=gpt-4.1-mini
EMITTER_MODEL=gpt-4.1-mini
PATCH_CLASSIFIER_MODEL=gpt-4.1-mini
```

Notes:
- If `OPENAI_API_KEY` is missing, backend falls back to deterministic stub responses.
- You can set `LLM_PROVIDER=anthropic` with `ANTHROPIC_API_KEY` if needed.
- To force stub mode per-agent, use model names ending in `-stub`.

Logging config (records every request + agent step):

```bash
LOG_LEVEL=INFO
LOG_FORMAT=json
LOG_FILE=backend/logs/app.log
LOG_MAX_BYTES=5242880
LOG_BACKUP_COUNT=5
```

- Console and `LOG_FILE` both receive structured events.
- HTTP logs include `request_id` and duration.
- Agent logs include session id, step name, and trace metadata.

Key endpoints:
- `GET /health`
- `GET /api/v1/agents`
- `GET /api/v1/session/{session_id}/agent-runs`
- `POST /api/v1/classify-intent`
- `POST /api/v1/ingest-ddl`
- `POST /api/v1/plan`
- `POST /api/v1/compile`
- `POST /api/v1/emit`
- `POST /api/v1/patch`
- `POST /api/v1/run-turn`
- `WS /ws/chat?session_id=<id>`

## Frontend Quickstart

```bash
cd frontend
npm install
npm run dev
```

Frontend runs on `http://localhost:5173` by default.

## Validation

Backend tests:

```bash
uv run --project backend pytest -q backend/tests
```

Frontend checks:

```bash
cd frontend
npm run typecheck
npm run build
```

## POC Limitations

- No auth
- No Postgres/Redis persistence
- No Docker sandbox runtime
- In-memory session state only
- Placeholder agent intelligence (deterministic stubs)
