from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.agents.orchestrator import OrchestratorAgent
from backend.core.session import get_or_create_session, update_session
from backend.ir.models import UIPlan
from backend.ir.patch import apply_patch


router = APIRouter()
orchestrator = OrchestratorAgent()


class IngestDDLRequest(BaseModel):
    session_id: str
    ddl: str


class PlanRequest(BaseModel):
    session_id: str
    prompt: str


class SessionRequest(BaseModel):
    session_id: str


class PatchRequest(BaseModel):
    session_id: str
    instruction: str


@router.get("/health")
def health() -> dict:
    return {"status": "ok"}


@router.post("/api/v1/ingest-ddl")
def ingest_ddl(payload: IngestDDLRequest) -> dict:
    result = orchestrator.schema_analyst.analyze(payload.ddl)
    update_session(
        payload.session_id,
        normalized_schema=result["normalized_schema"],
        ui_hints=result["ui_hints"],
    )
    return result


@router.post("/api/v1/plan")
def plan(payload: PlanRequest) -> dict:
    session = get_or_create_session(payload.session_id)
    ui_plan = orchestrator.planner.build_plan(payload.prompt, session.get("normalized_schema"))
    critic_report = orchestrator.critic.validate(ui_plan.model_dump())
    update_session(payload.session_id, ui_plan=ui_plan.model_dump())
    return {"ui_plan": ui_plan.model_dump(), "critic": critic_report}


@router.post("/api/v1/compile")
def compile_ir(payload: SessionRequest) -> dict:
    session = get_or_create_session(payload.session_id)
    if not session.get("ui_plan"):
        raise HTTPException(status_code=400, detail="ui_plan missing; call /api/v1/plan first")

    plan = UIPlan.model_validate(session["ui_plan"])
    ir_payload = orchestrator.ir_compiler.compile(plan)
    update_session(payload.session_id, ir=ir_payload)
    return ir_payload


@router.post("/api/v1/emit")
def emit(payload: SessionRequest) -> dict:
    session = get_or_create_session(payload.session_id)
    if not session.get("ui_plan") or not session.get("ir"):
        raise HTTPException(status_code=400, detail="ui_plan/ir missing; call /plan and /compile first")

    emitted = orchestrator.emitter.emit(session["ui_plan"], session["ir"])
    update_session(payload.session_id, generated_files=emitted["files"])
    return {"files": emitted["files"]}


@router.post("/api/v1/patch")
def patch(payload: PatchRequest) -> dict:
    session = get_or_create_session(payload.session_id)
    if not session.get("ir"):
        raise HTTPException(status_code=400, detail="ir missing; call /compile first")

    patch_op = orchestrator.patch_classifier.classify(payload.instruction)
    updated_ir = apply_patch(session["ir"], patch_op)
    update_session(payload.session_id, ir=updated_ir)
    return {"patch_op": patch_op.model_dump(), "updated_ir": updated_ir}
