from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.agents.orchestrator import OrchestratorAgent
from backend.core.logging import get_logger, log_event
from backend.core.session import append_agent_runs, get_or_create_session, update_session


router = APIRouter()
orchestrator = OrchestratorAgent()
logger = get_logger("routes")


def _preview(value: str, limit: int = 120) -> str:
    compact = " ".join(value.split())
    return compact if len(compact) <= limit else f"{compact[:limit]}..."


def _trace_steps(trace: list[dict] | None) -> list[str]:
    if not trace:
        return []
    return [str(item.get("step")) for item in trace if isinstance(item, dict) and item.get("step")]


class IngestDDLRequest(BaseModel):
    session_id: str
    ddl: str


class PlanRequest(BaseModel):
    session_id: str
    prompt: str


class ClassifyIntentRequest(BaseModel):
    session_id: str
    message: str


class SessionRequest(BaseModel):
    session_id: str


class PatchRequest(BaseModel):
    session_id: str
    instruction: str


class RunTurnRequest(BaseModel):
    session_id: str
    message: str
    ddl: str | None = None
    user_approval: bool | None = None


@router.get("/health")
def health() -> dict:
    log_event(logger, "health_check")
    return {"status": "ok"}


@router.get("/api/v1/agents")
def agents() -> dict:
    log_event(logger, "agents_manifest_requested")
    return {"agents": orchestrator.agents_manifest()}


@router.get("/api/v1/session/{session_id}/agent-runs")
def session_agent_runs(session_id: str) -> dict:
    session = get_or_create_session(session_id)
    runs = list(session.get("agent_runs") or [])
    log_event(logger, "session_agent_runs_requested", session_id=session_id, run_count=len(runs))
    return {"session_id": session_id, "agent_runs": runs}


@router.post("/api/v1/ingest-ddl")
async def ingest_ddl(payload: IngestDDLRequest) -> dict:
    log_event(
        logger,
        "ingest_ddl_start",
        session_id=payload.session_id,
        ddl_chars=len(payload.ddl),
        ddl_preview=_preview(payload.ddl),
    )
    result = await orchestrator.run_schema_analysis(payload.session_id, payload.ddl)
    append_agent_runs(payload.session_id, result.get("trace", []))

    update_session(
        payload.session_id,
        normalized_schema=result["normalized_schema"],
        ui_hints=result["ui_hints"],
        last_error=None,
    )
    log_event(
        logger,
        "ingest_ddl_end",
        session_id=payload.session_id,
        table_count=len(result.get("normalized_schema", {}).get("tables", [])),
        trace_steps=_trace_steps(result.get("trace")),
    )
    return result


@router.post("/api/v1/plan")
async def plan(payload: PlanRequest) -> dict:
    log_event(
        logger,
        "plan_start",
        session_id=payload.session_id,
        prompt_chars=len(payload.prompt),
        prompt_preview=_preview(payload.prompt),
    )
    session = get_or_create_session(payload.session_id)
    result = await orchestrator.run_planning(
        payload.session_id,
        payload.prompt,
        session.get("normalized_schema") if isinstance(session.get("normalized_schema"), dict) else {},
    )
    append_agent_runs(payload.session_id, result.get("trace", []))

    update_session(payload.session_id, ui_plan=result["ui_plan"], last_error=None)
    log_event(
        logger,
        "plan_end",
        session_id=payload.session_id,
        pages=result.get("ui_plan", {}).get("pages", []),
        components=result.get("ui_plan", {}).get("components", []),
        trace_steps=_trace_steps(result.get("trace")),
    )
    return result


@router.post("/api/v1/classify-intent")
def classify_intent(payload: ClassifyIntentRequest) -> dict:
    # Ensure session exists for downstream route execution consistency.
    get_or_create_session(payload.session_id)
    intent = orchestrator.classify_intent(payload.message)
    log_event(
        logger,
        "classify_intent",
        session_id=payload.session_id,
        message_preview=_preview(payload.message),
        intent=intent,
    )
    return {"intent": intent}


@router.post("/api/v1/compile")
async def compile_ir(payload: SessionRequest) -> dict:
    log_event(logger, "compile_start", session_id=payload.session_id)
    session = get_or_create_session(payload.session_id)
    if not session.get("ui_plan"):
        log_event(logger, "compile_missing_ui_plan", session_id=payload.session_id)
        raise HTTPException(status_code=400, detail="ui_plan missing; call /api/v1/plan first")
    if not session.get("normalized_schema"):
        log_event(logger, "compile_missing_schema", session_id=payload.session_id)
        raise HTTPException(status_code=400, detail="normalized_schema missing; call /api/v1/ingest-ddl first")

    result = await orchestrator.run_compile(
        payload.session_id,
        session["ui_plan"],
        session.get("normalized_schema") if isinstance(session.get("normalized_schema"), dict) else {},
    )
    validation_report = result.get("validation_report", {}) if isinstance(result.get("validation_report"), dict) else {}
    if validation_report and not bool(validation_report.get("valid", False)):
        log_event(
            logger,
            "compile_validation_failed",
            session_id=payload.session_id,
            errors=validation_report.get("errors", []),
        )
        raise HTTPException(status_code=400, detail={"message": "IR validation failed", "validation_report": validation_report})
    append_agent_runs(payload.session_id, result.get("trace", []))

    ir_payload = result["ir_payload"]
    ir_version = int(session.get("ir_version", 0)) + 1
    update_session(
        payload.session_id,
        ir=ir_payload,
        ir_version=ir_version,
        latest_patch_op=None,
        last_error=None,
    )
    log_event(
        logger,
        "compile_end",
        session_id=payload.session_id,
        ir_version=ir_version,
        valid=bool(validation_report.get("valid", True)),
        trace_steps=_trace_steps(result.get("trace")),
    )
    return {
        **ir_payload,
        "validation_report": validation_report,
        "ir_version": ir_version,
        "trace": result.get("trace", []),
    }


@router.post("/api/v1/emit")
async def emit(payload: SessionRequest) -> dict:
    log_event(logger, "emit_start", session_id=payload.session_id)
    session = get_or_create_session(payload.session_id)
    if not session.get("ui_plan") or not session.get("ir"):
        log_event(logger, "emit_missing_inputs", session_id=payload.session_id)
        raise HTTPException(status_code=400, detail="ui_plan/ir missing; call /plan and /compile first")

    result = await orchestrator.run_emit(payload.session_id, session["ui_plan"], session["ir"])
    append_agent_runs(payload.session_id, result.get("trace", []))

    update_session(
        payload.session_id,
        generated_files=result["files"],
        generated_support_files=result.get("support_files", {}),
    )
    log_event(
        logger,
        "emit_end",
        session_id=payload.session_id,
        ir_version=int(session.get("ir_version", 0)),
        files=list(result.get("files", {}).keys()),
        support_files=list(result.get("support_files", {}).keys()),
        trace_steps=_trace_steps(result.get("trace")),
    )
    return {
        "files": result["files"],
        "support_files": result.get("support_files", {}),
        "ir_version": int(session.get("ir_version", 0)),
        "trace": result.get("trace", []),
    }


@router.post("/api/v1/patch")
async def patch(payload: PatchRequest) -> dict:
    log_event(
        logger,
        "patch_start",
        session_id=payload.session_id,
        instruction_preview=_preview(payload.instruction),
    )
    session = get_or_create_session(payload.session_id)
    if not session.get("ir"):
        log_event(logger, "patch_missing_ir", session_id=payload.session_id)
        raise HTTPException(status_code=400, detail="ir missing; call /compile first")

    result = await orchestrator.run_patch(payload.session_id, payload.instruction, session["ir"])
    append_agent_runs(payload.session_id, result.get("trace", []))

    patch_op = result["patch_op"]
    if not result["applied"]:
        update_session(
            payload.session_id,
            latest_patch_op=patch_op,
            last_error=result["message"],
        )
        log_event(
            logger,
            "patch_end",
            session_id=payload.session_id,
            applied=False,
            patch_op=patch_op.get("op_type") if isinstance(patch_op, dict) else "",
            message=result.get("message", ""),
            ir_version=int(session.get("ir_version", 0)),
            trace_steps=_trace_steps(result.get("trace")),
        )
        return {
            "patch_op": patch_op,
            "updated_ir": session["ir"],
            "applied": False,
            "message": result["message"],
            "ir_version": int(session.get("ir_version", 0)),
            "trace": result.get("trace", []),
        }

    ir_version = int(session.get("ir_version", 0)) + 1
    update_session(
        payload.session_id,
        ir=result["updated_ir"],
        ir_version=ir_version,
        latest_patch_op=patch_op,
        last_error=None,
    )
    log_event(
        logger,
        "patch_end",
        session_id=payload.session_id,
        applied=True,
        patch_op=patch_op.get("op_type") if isinstance(patch_op, dict) else "",
        message=result.get("message", ""),
        ir_version=ir_version,
        trace_steps=_trace_steps(result.get("trace")),
    )
    return {
        "patch_op": patch_op,
        "updated_ir": result["updated_ir"],
        "applied": True,
        "message": result["message"],
        "ir_version": ir_version,
        "trace": result.get("trace", []),
    }


@router.post("/api/v1/run-turn")
async def run_turn(payload: RunTurnRequest) -> dict:
    log_event(
        logger,
        "run_turn_start",
        session_id=payload.session_id,
        message_preview=_preview(payload.message),
        has_ddl=bool(payload.ddl),
        user_approval=payload.user_approval,
    )
    session = get_or_create_session(payload.session_id)
    result = await orchestrator.run_turn(
        payload.session_id,
        payload.message,
        session,
        payload.ddl,
        payload.user_approval,
    )
    trace = result.get("trace", [])
    append_agent_runs(payload.session_id, trace)
    mode = str(result.get("mode") or "error")
    planning = result.get("planning") if isinstance(result.get("planning"), dict) else {}
    patch_op = result.get("patch_op") if isinstance(result.get("patch_op"), dict) else None
    assistant_message = str(result.get("assistant_message") or "")

    planning_updates = {
        "design_brief": planning.get("design_brief", session.get("design_brief", {})),
        "planning_status": planning.get("status", session.get("planning_status", "collecting")),
        "missing_fields": planning.get("missing_fields", session.get("missing_fields", [])),
        "ready_to_generate": bool(planning.get("ready_to_generate", session.get("ready_to_generate", False))),
        "requires_user_approval": bool(planning.get("requires_user_approval", True)),
        "user_approved": bool(planning.get("user_approved", session.get("user_approved", False))),
        "conversation_summary": result.get("conversation_summary", session.get("conversation_summary", "")),
        "recent_turns": result.get("recent_turns", session.get("recent_turns", [])),
    }

    normalized_schema = result.get("normalized_schema")
    ui_hints = result.get("ui_hints")
    if isinstance(normalized_schema, dict):
        planning_updates["normalized_schema"] = normalized_schema
    if isinstance(ui_hints, dict):
        planning_updates["ui_hints"] = ui_hints

    ir_version = int(session.get("ir_version", 0))

    if mode == "generated":
        ir_version += 1
        update_session(
            payload.session_id,
            **planning_updates,
            ui_plan=result.get("ui_plan", session.get("ui_plan", {})),
            critic=result.get("critic", session.get("critic", {})),
            ir=result.get("ir", session.get("ir", {})),
            ir_version=ir_version,
            generated_files=result.get("files", session.get("generated_files", {})),
            generated_support_files=result.get("support_files", session.get("generated_support_files", {})),
            latest_patch_op=None,
            last_error=None,
        )
    elif mode == "patch_applied":
        ir_version += 1
        updated_ir = result.get("updated_ir") if isinstance(result.get("updated_ir"), dict) else result.get("ir")
        update_session(
            payload.session_id,
            **planning_updates,
            ir=updated_ir if isinstance(updated_ir, dict) else session.get("ir", {}),
            ir_version=ir_version,
            generated_files=result.get("files", session.get("generated_files", {})),
            generated_support_files=result.get("support_files", session.get("generated_support_files", {})),
            latest_patch_op=patch_op,
            last_error=None,
        )
    elif mode in {"planning", "ready_for_approval"}:
        update_session(
            payload.session_id,
            **planning_updates,
            last_error=None,
        )
    else:
        update_session(
            payload.session_id,
            **planning_updates,
            latest_patch_op=patch_op if patch_op else session.get("latest_patch_op"),
            last_error=assistant_message or session.get("last_error"),
        )

    session = get_or_create_session(payload.session_id)
    generation_trace = trace if mode == "generated" else []
    patch_trace = trace if mode in {"patch_applied", "error"} and patch_op else []

    response = {
        "session_id": payload.session_id,
        "mode": mode,
        "assistant_message": assistant_message,
        "planning": {
            "status": session.get("planning_status", "collecting"),
            "design_brief": session.get("design_brief", {}),
            "missing_fields": session.get("missing_fields", []),
            "ready_to_generate": bool(session.get("ready_to_generate", False)),
            "requires_user_approval": bool(session.get("requires_user_approval", True)),
            "user_approved": bool(session.get("user_approved", False)),
            "next_question": planning.get("next_question"),
        },
        "generation": {
            "ui_plan": session.get("ui_plan", {}),
            "ir": session.get("ir", {}),
            "files": session.get("generated_files", {}),
            "support_files": session.get("generated_support_files", {}),
            "ir_version": int(session.get("ir_version", 0)),
            "trace": generation_trace,
        },
        "patch": {
            "patch_op": patch_op or {},
            "updated_ir": result.get("updated_ir", {}),
            "applied": bool(result.get("applied", False)),
            "ir_version": int(session.get("ir_version", 0)),
            "trace": patch_trace,
        },
        "trace": trace,
    }

    log_event(
        logger,
        "run_turn_end",
        session_id=payload.session_id,
        mode=mode,
        ir_version=int(session.get("ir_version", 0)),
        planning_status=session.get("planning_status", "collecting"),
        trace_steps=_trace_steps(trace),
    )
    return response
