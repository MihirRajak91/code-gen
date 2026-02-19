from __future__ import annotations

from typing import Any


SessionState = dict[str, Any]
_SESSIONS: dict[str, SessionState] = {}


def get_or_create_session(session_id: str) -> SessionState:
    if session_id not in _SESSIONS:
        _SESSIONS[session_id] = {
            "normalized_schema": None,
            "ui_hints": None,
            "ui_plan": None,
            "ir": None,
            "generated_files": {
                "Page.tsx": "",
                "types.ts": "",
                "api.ts": "",
            },
            "chat_history": [],
        }
    return _SESSIONS[session_id]


def update_session(session_id: str, **kwargs: Any) -> SessionState:
    session = get_or_create_session(session_id)
    session.update(kwargs)
    return session


def all_sessions() -> dict[str, SessionState]:
    return _SESSIONS
