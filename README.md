# Schema-Aware Conversational UI Codegen POC

Minimal scaffold for a compiler-style pipeline:

1. SQL DDL -> Normalized schema + UI hints
2. Intent planning -> UIPlan
3. Deterministic compilation -> 4 sub-IRs
4. Stub emitter -> TSX/types/api files
5. Live collaboration channel via WebSocket
6. Monaco editor + Sandpack live preview in a three-panel UI

## Structure

- `backend/`: FastAPI API + agent/IR/schema/emitter stubs (managed with `uv` + `uv.lock`)
- `frontend/`: Vite + React + TypeScript + Tailwind app with chat, editor, IR debug, preview

## Backend Quickstart (uv)

```bash
uv sync --project backend --group dev
uv run --project backend uvicorn backend.main:app --reload
```

Backend runs on `http://localhost:8000`.

Key endpoints:
- `GET /health`
- `POST /api/v1/ingest-ddl`
- `POST /api/v1/plan`
- `POST /api/v1/compile`
- `POST /api/v1/emit`
- `POST /api/v1/patch`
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
