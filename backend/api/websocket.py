from __future__ import annotations

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from backend.agents.base import AgentContext
from backend.agents.orchestrator import OrchestratorAgent
from backend.core.logging import get_logger, log_event
from backend.core.session import get_or_create_session


router = APIRouter()
orchestrator = OrchestratorAgent()
logger = get_logger("websocket")


@router.websocket("/ws/chat")
async def websocket_chat(websocket: WebSocket, session_id: str) -> None:
    await websocket.accept()
    get_or_create_session(session_id)
    log_event(logger, "ws_connected", session_id=session_id)

    try:
        while True:
            message = await websocket.receive_json()
            content = str(message.get("content", ""))
            preview = " ".join(content.split())
            preview = preview if len(preview) <= 120 else f"{preview[:120]}..."
            log_event(
                logger,
                "ws_message_received",
                session_id=session_id,
                content_chars=len(content),
                content_preview=preview,
            )

            await websocket.send_json(
                {"type": "agent_status", "agent": "orchestrator", "data": {"status": "thinking"}}
            )
            context = AgentContext(session_id=session_id, prompt=content)
            token_count = 0
            async for token in orchestrator.stream(context):
                token_count += 1
                await websocket.send_json({"type": "token", "agent": "orchestrator", "data": token})

            intent = orchestrator.classify_intent(content)
            await websocket.send_json(
                {
                    "type": "done",
                    "agent": "orchestrator",
                    "data": {"ok": True, "intent": intent},
                }
            )
            log_event(
                logger,
                "ws_message_processed",
                session_id=session_id,
                token_count=token_count,
                intent=intent,
            )
    except WebSocketDisconnect:
        log_event(logger, "ws_disconnected", session_id=session_id)
        return
    except Exception as exc:
        log_event(logger, "ws_error", session_id=session_id, error=str(exc))
        await websocket.send_json({"type": "error", "agent": "orchestrator", "data": str(exc)})
