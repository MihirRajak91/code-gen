from __future__ import annotations

import json
from typing import Any, AsyncIterator

from pydantic import BaseModel, ConfigDict, ValidationError

from backend.agents.base import AgentContext, AgentMessage, BaseAgent
from backend.agents.prompt_loader import load_prompt
from backend.agents.structured_output import extract_json_object
from backend.core.config import settings
from backend.core.llm import LLMClient
from backend.ir.compiler import compile_ui_plan
from backend.ir.models import BehaviorIR, ComponentTreeIR, DataIR, LayoutIR, UIPlan
from backend.ir.validator import ACTION_CATALOG, COMPONENT_CATALOG, QUERY_CATALOG, validate_ir


class IRPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    component_tree: ComponentTreeIR
    layout: LayoutIR
    data: DataIR
    behavior: BehaviorIR


class IRCompilerAgent(BaseAgent):
    def __init__(self, model: str = "ir-compiler-stub") -> None:
        super().__init__(
            agent_id="ir_compiler",
            model=model,
            system_prompt=load_prompt("ir_compiler"),
        )
        self.llm = LLMClient(model)
        self.max_attempts = max(1, int(settings.ir_builder_max_attempts))

    def compile(self, plan: UIPlan, normalized_schema: dict[str, Any] | None = None) -> dict[str, Any]:
        return compile_ui_plan(plan, normalized_schema)

    def _parse_structured_output(self, llm_output: str) -> IRPayload | None:
        payload = extract_json_object(llm_output)
        if payload is None:
            return None
        try:
            return IRPayload.model_validate(payload, strict=True)
        except ValidationError:
            return None

    def _validation_feedback(self, report: dict[str, Any]) -> str:
        errors = report.get("errors")
        if isinstance(errors, list) and errors:
            return "\n".join(f"- {str(err)}" for err in errors[:20])
        missing = report.get("missing")
        if isinstance(missing, list) and missing:
            return f"Missing sections: {', '.join(str(item) for item in missing)}"
        return "Unknown IR validation error."

    async def _attempt_correction(
        self,
        session_id: str,
        plan: UIPlan,
        normalized_schema: dict[str, Any],
        invalid_payload: dict[str, Any],
        validation_report: dict[str, Any],
        attempt: int,
    ) -> dict[str, Any] | None:
        correction_prompt = (
            f"{self.system_prompt}\n\n"
            f"Session: {session_id}\n"
            "Task: Correct ONLY failing portions of the IR based on validation errors.\n"
            f"Attempt: {attempt}/{self.max_attempts}\n"
            f"BuildPlan:\n{json.dumps(plan.model_dump(), ensure_ascii=True)}\n"
            f"UISchema:\n{json.dumps(normalized_schema, ensure_ascii=True)}\n"
            f"Current invalid IR:\n{json.dumps(invalid_payload, ensure_ascii=True)}\n"
            f"Validation errors:\n{self._validation_feedback(validation_report)}\n\n"
            "Return ONLY JSON with keys:\n"
            '{ "component_tree": {...}, "layout": {...}, "data": {...}, "behavior": {...} }\n'
            "Do not include markdown fences or commentary."
        )
        corrected_output = await self.llm.complete(correction_prompt)
        corrected = self._parse_structured_output(corrected_output)
        if corrected is None:
            return None
        return corrected.model_dump()

    async def execute(self, context: AgentContext) -> AgentMessage:
        plan_dict = context.metadata.get("ui_plan")
        plan = UIPlan.model_validate(plan_dict if isinstance(plan_dict, dict) else {})
        normalized_schema = context.metadata.get("normalized_schema")
        schema_payload = normalized_schema if isinstance(normalized_schema, dict) else {}

        llm_prompt = (
            f"{self.system_prompt}\n\n"
            f"Session: {context.session_id}\n"
            "Task: Compile validated BuildPlan into complete IR (ComponentTreeIR, LayoutIR, DataIR, BehaviorIR).\n"
            f"BuildPlan:\n{json.dumps(plan.model_dump(), ensure_ascii=True)}\n"
            f"UISchema:\n{json.dumps(schema_payload, ensure_ascii=True)}\n"
            f"Component Catalog:\n{json.dumps(sorted(COMPONENT_CATALOG), ensure_ascii=True)}\n"
            f"Query Catalog:\n{json.dumps(sorted(QUERY_CATALOG), ensure_ascii=True)}\n"
            f"Action Catalog:\n{json.dumps(sorted(ACTION_CATALOG), ensure_ascii=True)}\n\n"
            "Return ONLY JSON with keys:\n"
            '{ "component_tree": {...}, "layout": {...}, "data": {...}, "behavior": {...} }\n'
            "Do not include markdown fences or commentary."
        )

        llm_output = await self.llm.complete(llm_prompt)
        parsed = self._parse_structured_output(llm_output)

        chosen_payload: dict[str, Any] | None = parsed.model_dump() if parsed is not None else None
        report = validate_ir(chosen_payload, schema_payload) if chosen_payload is not None else {"valid": False, "errors": ["Invalid JSON shape"], "missing": []}
        source = "llm_structured"
        attempts_used = 1

        while chosen_payload is not None and not report.get("valid", False) and attempts_used < self.max_attempts:
            attempts_used += 1
            corrected = await self._attempt_correction(
                session_id=context.session_id,
                plan=plan,
                normalized_schema=schema_payload,
                invalid_payload=chosen_payload,
                validation_report=report,
                attempt=attempts_used,
            )
            if corrected is None:
                break
            chosen_payload = corrected
            report = validate_ir(chosen_payload, schema_payload)
            source = "llm_corrected"

        if chosen_payload is None or not report.get("valid", False):
            chosen_payload = self.compile(plan, schema_payload)
            report = validate_ir(chosen_payload, schema_payload)
            source = "deterministic_fallback"

        clarification_request: str | None = None
        if not report.get("valid", False):
            source = "clarification_required"
            clarification_request = (
                "Unable to produce valid IR after correction attempts. "
                "Please clarify required components, fields, or actions."
            )

        summary = llm_output
        if source in {"deterministic_fallback", "clarification_required"}:
            summary = (
                f"{llm_output}\n\n"
                "[ir_compiler] Validation gate rejected generated IR; using deterministic fallback."
            )

        return AgentMessage(
            role="assistant",
            content=summary,
            agent_id=self.agent_id,
            metadata={
                "structured_output": {
                    "ir_payload": chosen_payload,
                    "ir_source": source,
                    "validation_report": report,
                    "builder_attempts": attempts_used,
                    "clarification_request": clarification_request,
                }
            },
        )

    async def stream(self, context: AgentContext) -> AsyncIterator[str]:
        llm_prompt = (
            f"{self.system_prompt}\n\n"
            f"Session: {context.session_id}\n"
            "Task: Stream IR compilation summary.\n"
            f"Plan:\n{context.metadata.get('ui_plan')}\n"
        )
        async for token in self.llm.stream(llm_prompt):
            yield token
