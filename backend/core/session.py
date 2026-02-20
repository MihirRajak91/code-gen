from __future__ import annotations

from typing import Any


SessionState = dict[str, Any]
_SESSIONS: dict[str, SessionState] = {}


def _default_design_brief() -> dict[str, Any]:
    return {
        "goal": "",
        "screens": [],
        "data_entities": [],
        "core_actions": [],
        "style_direction": "",
        "constraints": [],
        "notes": "",
    }


def get_or_create_session(session_id: str) -> SessionState:
    if session_id not in _SESSIONS:
        _SESSIONS[session_id] = {
            "normalized_schema": None,
            "ui_hints": None,
            "ui_plan": None,
            "ir": None,
            "ir_version": 0,
            "latest_patch_op": None,
            "last_error": None,
            "agent_runs": [],
            "generated_files": {
                "Page.tsx": "",
                "types.ts": "",
                "api.ts": "",
            },
            "generated_support_files": {},
            "design_brief": _default_design_brief(),
            "planning_status": "collecting",
            "missing_fields": ["goal", "screens", "data_entities", "core_actions", "ddl"],
            "ready_to_generate": False,
            "requires_user_approval": True,
            "user_approved": False,
            "conversation_summary": "",
            "recent_turns": [],
            "chat_history": [],
        }
    return _SESSIONS[session_id]


def update_session(session_id: str, **kwargs: Any) -> SessionState:
    session = get_or_create_session(session_id)
    session.update(kwargs)
    return session


def append_agent_runs(session_id: str, runs: list[dict]) -> SessionState:
    session = get_or_create_session(session_id)
    existing = list(session.get("agent_runs") or [])
    existing.extend(runs)
    # Keep session memory bounded.
    session["agent_runs"] = existing[-200:]
    return session


def all_sessions() -> dict[str, SessionState]:
    return _SESSIONS


def reset_planning_state(session_id: str) -> SessionState:
    session = get_or_create_session(session_id)
    session.update(
        {
            "design_brief": _default_design_brief(),
            "planning_status": "collecting",
            "missing_fields": ["goal", "screens", "data_entities", "core_actions", "ddl"],
            "ready_to_generate": False,
            "requires_user_approval": True,
            "user_approved": False,
            "conversation_summary": "",
            "recent_turns": [],
        }
    )
    return session
