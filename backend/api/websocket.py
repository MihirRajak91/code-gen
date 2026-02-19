from __future__ import annotations

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from backend.core.session import get_or_create_session


router = APIRouter()


@router.websocket("/ws/chat")
async def websocket_chat(websocket: WebSocket, session_id: str) -> None:
    await websocket.accept()
    get_or_create_session(session_id)

    try:
        while True:
            message = await websocket.receive_json()
            content = str(message.get("content", ""))

            await websocket.send_json(
                {"type": "agent_status", "agent": "orchestrator", "data": {"status": "thinking"}}
            )
            await websocket.send_json({"type": "token", "agent": "orchestrator", "data": content[:40]})
            await websocket.send_json({"type": "done", "agent": "orchestrator", "data": {"ok": True}})
    except WebSocketDisconnect:
        return
    except Exception as exc:
        await websocket.send_json({"type": "error", "agent": "orchestrator", "data": str(exc)})
