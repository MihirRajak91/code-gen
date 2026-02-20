from __future__ import annotations

from datetime import datetime, timezone
import re
from typing import Any, AsyncIterator, Callable, TypedDict

from langgraph.graph import END, START, StateGraph

from backend.agents.base import AgentContext, AgentMessage, BaseAgent
from backend.agents.critic import CriticAgent
from backend.agents.design_conversation import FIELD_QUESTIONS, DesignConversationAgent, merge_design_brief
from backend.agents.emitter import EmitterAgent
from backend.agents.ir_compiler import IRCompilerAgent
from backend.agents.patch_classifier import PatchClassifier
from backend.agents.planner import PlannerAgent
from backend.agents.prompt_loader import load_prompt
from backend.agents.schema_analyst import SchemaAnalyst
from backend.core.config import settings
from backend.core.llm import LLMClient
from backend.core.logging import get_logger, log_event
from backend.ir.models import DesignBriefModel
from backend.ir.patch import PatchOp, apply_patch


class TurnState(TypedDict, total=False):
    session_id: str
    message: str
    session: dict[str, Any]
    ddl: str | None
    user_approval: bool | None
    route: str
    intent: str
    mode: str

    normalized_schema: dict[str, Any]
    ui_hints: dict[str, Any]
    ui_plan: dict[str, Any]
    critic: dict[str, Any]
    ir: dict[str, Any]
    files: dict[str, str]
    support_files: dict[str, str]
    theme: dict[str, Any]

    design_brief: dict[str, Any]
    planning_status: str
    missing_fields: list[str]
    ready_to_generate: bool
    requires_user_approval: bool
    user_approved: bool
    conversation_summary: str
    recent_turns: list[dict[str, str]]
    candidate_missing_fields: list[str]
    next_question: str | None

    patch_op: dict[str, Any]
    updated_ir: dict[str, Any]
    applied: bool

    proceed_to_generation: bool
    assistant_message: str
    result_message: str
    trace: list[dict[str, Any]]


class OrchestratorAgent(BaseAgent):
    def __init__(self) -> None:
        super().__init__(
            agent_id="orchestrator",
            model=settings.orchestrator_model,
            system_prompt=load_prompt("orchestrator"),
        )
        self.llm = LLMClient(settings.orchestrator_model)
        self.logger = get_logger("orchestrator")

        self.schema_analyst = SchemaAnalyst(model=settings.schema_analyst_model)
        self.design_conversation = DesignConversationAgent(model=settings.design_conversation_model)
        self.planner = PlannerAgent(model=settings.planner_model)
        self.critic = CriticAgent(model=settings.critic_model)
        self.ir_compiler = IRCompilerAgent(model=settings.ir_compiler_model)
        self.emitter = EmitterAgent(model=settings.emitter_model)
        self.patch_classifier = PatchClassifier(model=settings.patch_classifier_model)

        self.turn_graph = self._build_turn_graph()
        self.schema_graph = self._build_single_node_graph("schema_analysis", self._node_schema_analysis)
        self.planning_graph = self._build_single_node_graph("planning", self._node_planning)
        self.compile_graph = self._build_single_node_graph("compile", self._node_compile)
        self.emit_graph = self._build_single_node_graph("emit", self._node_emit)
        self.patch_graph = self._build_single_node_graph("patch", self._node_patch)
        log_event(self.logger, "orchestrator_initialized", model=self.model)

    async def execute(self, context: AgentContext) -> AgentMessage:
        intent = self.classify_intent(context.prompt)
        llm_prompt = (
            f"{self.system_prompt}\n\n"
            f"Session: {context.session_id}\n"
            "Task: Route user intent to generation or patch path.\n"
            f"Message:\n{context.prompt}\n"
        )
        summary = await self.llm.complete(llm_prompt)
        return AgentMessage(
            role="assistant",
            content=summary,
            agent_id=self.agent_id,
            metadata={"structured_output": {"intent": intent}},
        )

    async def stream(self, context: AgentContext) -> AsyncIterator[str]:
        llm_prompt = (
            f"{self.system_prompt}\n\n"
            f"Session: {context.session_id}\n"
            "Task: Stream routing summary.\n"
            f"Message:\n{context.prompt}\n"
        )
        async for token in self.llm.stream(llm_prompt):
            yield token

    @staticmethod
    def _preview(text: str, limit: int = 160) -> str:
        compact = " ".join(text.split())
        return compact if len(compact) <= limit else f"{compact[:limit]}..."

    @staticmethod
    def _schema_ingested(normalized_schema: dict[str, Any] | None) -> bool:
        if not isinstance(normalized_schema, dict):
            return False
        tables = normalized_schema.get("tables")
        return isinstance(tables, list) and len(tables) > 0

    @staticmethod
    def _merge_summary(existing: str, delta: str, max_chars: int = 2000) -> str:
        pieces = [part.strip() for part in [existing, delta] if part and part.strip()]
        merged = " ".join(pieces)
        return merged[-max_chars:]

    def _trace_entry(self, step: str, message: AgentMessage, session_id: str | None = None) -> dict[str, Any]:
        entry: dict[str, Any] = {
            "step": step,
            "agent_id": message.agent_id,
            "model": self._model_for_agent(message.agent_id),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "content": message.content,
            "metadata": message.metadata,
        }
        if session_id:
            entry["session_id"] = session_id
        structured = message.metadata.get("structured_output")
        log_event(
            self.logger,
            "agent_step",
            session_id=session_id or "",
            step=step,
            agent_id=message.agent_id,
            model=self._model_for_agent(message.agent_id),
            structured_keys=sorted(list(structured.keys())) if isinstance(structured, dict) else [],
            content_preview=self._preview(message.content),
        )
        return entry

    def _orchestrator_trace(
        self,
        step: str,
        session_id: str,
        *,
        content: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        entry: dict[str, Any] = {
            "step": step,
            "agent_id": self.agent_id,
            "model": self.model,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "content": content,
            "metadata": metadata or {},
            "session_id": session_id,
        }
        log_event(
            self.logger,
            "agent_step",
            session_id=session_id,
            step=step,
            agent_id=self.agent_id,
            model=self.model,
            structured_keys=sorted(list((metadata or {}).keys())),
            content_preview=self._preview(content),
        )
        return entry

    def _model_for_agent(self, agent_id: str) -> str:
        mapping = {
            self.agent_id: self.model,
            self.schema_analyst.agent_id: self.schema_analyst.model,
            self.design_conversation.agent_id: self.design_conversation.model,
            self.planner.agent_id: self.planner.model,
            self.critic.agent_id: self.critic.model,
            self.ir_compiler.agent_id: self.ir_compiler.model,
            self.emitter.agent_id: self.emitter.model,
            self.patch_classifier.agent_id: self.patch_classifier.model,
        }
        return mapping.get(agent_id, "unknown")

    def classify_intent(self, prompt: str) -> str:
        patch_candidate = self.patch_classifier.classify(prompt)
        if patch_candidate.op_type != "invalid":
            return "PATCH"
        return "NEW_GENERATION"

    @staticmethod
    def _is_replan_intent(prompt: str) -> bool:
        lower = prompt.strip().lower()
        if not lower:
            return False
        patterns = (
            r"\bredesign\b",
            r"\breplan\b",
            r"\bstart over\b",
            r"\bfrom scratch\b",
            r"\bnew direction\b",
            r"\bdifferent design\b",
            r"\brework\b",
        )
        return any(re.search(pattern, lower) for pattern in patterns)

    @staticmethod
    def _detect_user_approval(message: str, explicit_approval: bool | None) -> bool:
        if explicit_approval is not None:
            return bool(explicit_approval)

        lower = message.strip().lower()
        if not lower:
            return False

        negation_patterns = (
            r"\bnot yet\b",
            r"\bdon't\b",
            r"\bdo not\b",
            r"\bwait\b",
            r"\bhold\b",
            r"\bchange .* first\b",
            r"\bbefore .* generate\b",
        )
        if any(re.search(pattern, lower) for pattern in negation_patterns):
            return False

        approval_patterns = (
            r"\byes\b",
            r"\byep\b",
            r"\byeah\b",
            r"\bgo ahead\b",
            r"\bproceed\b",
            r"\bgenerate\b",
            r"\bdo it\b",
            r"\bapproved?\b",
            r"\blooks good\b",
        )
        return any(re.search(pattern, lower) for pattern in approval_patterns)

    @staticmethod
    def _deterministic_missing_fields(brief: DesignBriefModel, has_schema: bool) -> list[str]:
        missing: list[str] = []
        if not brief.goal.strip():
            missing.append("goal")
        if not brief.screens:
            missing.append("screens")
        if not brief.data_entities:
            missing.append("data_entities")
        if not brief.core_actions:
            missing.append("core_actions")
        if not has_schema:
            missing.append("ddl")
        return missing

    @staticmethod
    def _next_question_for_missing(missing_fields: list[str]) -> str | None:
        if not missing_fields:
            return None
        first = missing_fields[0]
        if first == "ddl":
            return "Please provide DDL so I can ground the plan in your schema."
        if first in FIELD_QUESTIONS:
            return FIELD_QUESTIONS[first]
        return f"Please provide `{first}`."

    @staticmethod
    def _planner_prompt_from_brief(brief: DesignBriefModel, summary: str, latest_message: str) -> str:
        parts = [
            f"Goal: {brief.goal}",
            f"Screens: {', '.join(brief.screens)}",
            f"Data entities: {', '.join(brief.data_entities)}",
            f"Core actions: {', '.join(brief.core_actions)}",
            f"Style direction: {brief.style_direction}",
            f"Constraints: {', '.join(brief.constraints)}",
            f"Notes: {brief.notes}",
        ]
        if summary.strip():
            parts.append(f"Conversation summary: {summary.strip()}")
        if latest_message.strip():
            parts.append(f"Latest user turn: {latest_message.strip()}")
        return "\n".join(parts)

    async def _execute_schema_analysis(self, session_id: str, ddl: str) -> dict[str, Any]:
        log_event(self.logger, "schema_analysis_start", session_id=session_id, ddl_chars=len(ddl))
        context = AgentContext(session_id=session_id, prompt=ddl)
        message = await self.schema_analyst.execute(context)
        structured = message.metadata.get("structured_output", {})
        result = {
            "normalized_schema": structured.get("normalized_schema", {}),
            "ui_hints": structured.get("ui_hints", {}),
            "trace": [self._trace_entry("schema_analysis", message, session_id=session_id)],
        }
        log_event(
            self.logger,
            "schema_analysis_end",
            session_id=session_id,
            table_count=len(result.get("normalized_schema", {}).get("tables", [])),
        )
        return result

    async def _execute_planning(self, session_id: str, prompt: str, normalized_schema: dict | None) -> dict[str, Any]:
        log_event(
            self.logger,
            "planning_start",
            session_id=session_id,
            prompt_chars=len(prompt),
            has_schema=bool(normalized_schema),
        )
        planner_context = AgentContext(
            session_id=session_id,
            prompt=prompt,
            metadata={"normalized_schema": normalized_schema or {}},
        )
        planner_message = await self.planner.execute(planner_context)
        planner_structured = planner_message.metadata.get("structured_output", {})
        ui_plan = planner_structured.get("ui_plan", {})
        planner_output_type = str(planner_structured.get("planner_output_type") or "BuildPlan")
        clarification_request = planner_structured.get("clarification_request")

        critic_trace: list[dict[str, Any]] = []
        if planner_output_type == "ClarificationRequest":
            critic_report = {
                "valid": False,
                "issues": ["Planner requested clarification before BuildPlan finalization."],
                "notes": [],
            }
        else:
            critic_context = AgentContext(
                session_id=session_id,
                prompt=prompt,
                metadata={"ui_plan": ui_plan},
            )
            critic_message = await self.critic.execute(critic_context)
            critic_report = critic_message.metadata.get("structured_output", {}).get("critic_report", {})
            critic_trace.append(self._trace_entry("critique", critic_message, session_id=session_id))

        result = {
            "ui_plan": ui_plan,
            "critic": critic_report,
            "planner_output_type": planner_output_type,
            "clarification_request": clarification_request,
            "trace": [
                self._trace_entry("planning", planner_message, session_id=session_id),
                *critic_trace,
            ],
        }
        log_event(
            self.logger,
            "planning_end",
            session_id=session_id,
            planner_output_type=planner_output_type,
            page_count=len(result.get("ui_plan", {}).get("pages", [])),
            component_count=len(result.get("ui_plan", {}).get("components", [])),
            critic_valid=bool(result.get("critic", {}).get("valid", False)),
        )
        return result

    async def _execute_compile(
        self,
        session_id: str,
        ui_plan: dict,
        normalized_schema: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        log_event(self.logger, "compile_start", session_id=session_id)
        context = AgentContext(
            session_id=session_id,
            metadata={"ui_plan": ui_plan, "normalized_schema": normalized_schema or {}},
        )
        message = await self.ir_compiler.execute(context)
        structured = message.metadata.get("structured_output", {})
        ir_payload = structured.get("ir_payload", {})
        result = {
            "ir_payload": ir_payload,
            "ir_source": str(structured.get("ir_source") or ""),
            "validation_report": structured.get("validation_report", {}),
            "clarification_request": structured.get("clarification_request"),
            "trace": [self._trace_entry("compile", message, session_id=session_id)],
        }
        log_event(
            self.logger,
            "compile_end",
            session_id=session_id,
            ir_keys=[key for key in ["component_tree", "layout", "data", "behavior"] if key in ir_payload],
            valid=bool(result.get("validation_report", {}).get("valid", False)),
            ir_source=result.get("ir_source"),
        )
        return result

    async def _execute_emit(self, session_id: str, ui_plan: dict, ir_payload: dict) -> dict[str, Any]:
        log_event(self.logger, "emit_start", session_id=session_id)
        context = AgentContext(
            session_id=session_id,
            metadata={"ui_plan": ui_plan, "ir_payload": ir_payload},
        )
        message = await self.emitter.execute(context)
        emitted = message.metadata.get("structured_output", {}).get("emitted", {})
        result = {
            "files": emitted.get("files", {}),
            "support_files": emitted.get("support_files", {}),
            "theme": emitted.get("theme"),
            "trace": [self._trace_entry("emit", message, session_id=session_id)],
        }
        log_event(
            self.logger,
            "emit_end",
            session_id=session_id,
            files=list(result.get("files", {}).keys()),
            support_files=list(result.get("support_files", {}).keys()),
        )
        return result

    async def _execute_patch(self, session_id: str, instruction: str, ir_payload: dict) -> dict[str, Any]:
        log_event(
            self.logger,
            "patch_start",
            session_id=session_id,
            instruction_preview=self._preview(instruction),
        )
        context = AgentContext(
            session_id=session_id,
            prompt=instruction,
            metadata={"ir_payload": ir_payload},
        )
        message = await self.patch_classifier.execute(context)
        patch_op_payload = message.metadata.get("structured_output", {}).get("patch_op", {})
        patch_op = PatchOp.model_validate(patch_op_payload if isinstance(patch_op_payload, dict) else {})
        trace = [self._trace_entry("patch_classification", message, session_id=session_id)]

        if patch_op.op_type == "invalid":
            reason = patch_op.payload.get("reason", "unsupported patch instruction")
            supported = patch_op.payload.get("supported")
            supported_text = ", ".join(supported) if isinstance(supported, list) else "move_component, update_prop, theme_override"
            result = {
                "patch_op": patch_op.model_dump(),
                "updated_ir": ir_payload,
                "applied": False,
                "message": (
                    f"Invalid patch instruction: {reason}. "
                    f"Supported operations: {supported_text}."
                ),
                "trace": trace,
            }
            log_event(
                self.logger,
                "patch_end",
                session_id=session_id,
                applied=False,
                patch_op=patch_op.op_type,
                reason=reason,
            )
            return result

        updated_ir = apply_patch(ir_payload, patch_op)
        result = {
            "patch_op": patch_op.model_dump(),
            "updated_ir": updated_ir,
            "applied": True,
            "message": "Patch applied successfully.",
            "trace": trace,
        }
        log_event(
            self.logger,
            "patch_end",
            session_id=session_id,
            applied=True,
            patch_op=patch_op.op_type,
        )
        return result

    async def _node_route_turn(self, state: TurnState) -> TurnState:
        session = state.get("session") if isinstance(state.get("session"), dict) else {}
        message = str(state.get("message") or "")

        has_ir = isinstance(session.get("ir"), dict) and bool(session.get("ir"))
        generated_files = session.get("generated_files")
        has_files = isinstance(generated_files, dict) and any(str(value).strip() for value in generated_files.values())
        has_generation = has_ir and has_files

        patch_candidate = self.patch_classifier.classify(message)
        route = "design_capture"
        intent = "NEW_GENERATION"

        if has_generation and patch_candidate.op_type != "invalid":
            route = "patch_path"
            intent = "PATCH"
        elif has_generation and self._is_replan_intent(message):
            route = "replan_path"

        trace = list(state.get("trace") or [])
        trace.append(
            self._orchestrator_trace(
                "intent_routing",
                state["session_id"],
                metadata={
                    "route": route,
                    "intent": intent,
                    "has_generation": has_generation,
                    "patch_candidate": patch_candidate.op_type,
                },
            )
        )
        return {
            "route": route,
            "intent": intent,
            "trace": trace,
        }

    async def _node_replan_path(self, state: TurnState) -> TurnState:
        trace = list(state.get("trace") or [])
        trace.append(
            self._orchestrator_trace(
                "replan_path",
                state["session_id"],
                metadata={"reason": "user_requested_redesign"},
            )
        )
        return {
            "design_brief": DesignBriefModel().model_dump(),
            "conversation_summary": "",
            "recent_turns": [],
            "user_approved": False,
            "ready_to_generate": False,
            "planning_status": "collecting",
            "missing_fields": ["goal", "screens", "data_entities", "core_actions", "ddl"],
            "assistant_message": "Resetting to planning mode for redesign.",
            "mode": "planning",
            "trace": trace,
        }

    async def _node_design_capture(self, state: TurnState) -> TurnState:
        session_id = state["session_id"]
        session = state.get("session") if isinstance(state.get("session"), dict) else {}
        message = str(state.get("message") or "")
        trace = list(state.get("trace") or [])

        log_event(self.logger, "planning_turn_start", session_id=session_id, message_preview=self._preview(message))

        normalized_schema = (
            state.get("normalized_schema") if isinstance(state.get("normalized_schema"), dict) else session.get("normalized_schema")
        )
        ui_hints = state.get("ui_hints") if isinstance(state.get("ui_hints"), dict) else session.get("ui_hints")

        ddl = str(state.get("ddl") or "").strip()
        if ddl:
            try:
                schema_result = await self._execute_schema_analysis(session_id, ddl)
                normalized_schema = schema_result.get("normalized_schema", {})
                ui_hints = schema_result.get("ui_hints", {})
                trace.extend(schema_result.get("trace") or [])
            except Exception as exc:
                error_message = f"Failed to ingest DDL: {exc}"
                trace.append(
                    self._orchestrator_trace(
                        "design_capture",
                        session_id,
                        metadata={"status": "error", "error": str(exc)},
                    )
                )
                log_event(self.logger, "planning_turn_end", session_id=session_id, status="error", error=str(exc))
                return {
                    "mode": "error",
                    "assistant_message": error_message,
                    "result_message": error_message,
                    "trace": trace,
                }

        brief_payload = state.get("design_brief") if isinstance(state.get("design_brief"), dict) else session.get("design_brief")
        current_brief = DesignBriefModel.model_validate(brief_payload if isinstance(brief_payload, dict) else {})

        message_context = AgentContext(
            session_id=session_id,
            prompt=message,
            metadata={
                "design_brief": current_brief.model_dump(),
                "conversation_summary": str(state.get("conversation_summary") or session.get("conversation_summary") or ""),
                "recent_turns": state.get("recent_turns") if isinstance(state.get("recent_turns"), list) else session.get("recent_turns") or [],
            },
        )
        capture_message = await self.design_conversation.execute(message_context)
        structured = capture_message.metadata.get("structured_output", {})
        delta = structured.get("brief_delta") if isinstance(structured.get("brief_delta"), dict) else {}
        merged_brief = merge_design_brief(current_brief, delta)

        summary_delta = str(structured.get("conversation_summary_delta") or "")
        existing_summary = str(state.get("conversation_summary") or session.get("conversation_summary") or "")
        conversation_summary = self._merge_summary(existing_summary, summary_delta)

        recent_turns = (
            list(state.get("recent_turns"))
            if isinstance(state.get("recent_turns"), list)
            else list(session.get("recent_turns") or [])
        )
        assistant_message = str(structured.get("assistant_message") or "Captured design updates.")
        recent_turns.append({"role": "user", "content": message})
        recent_turns.append({"role": "assistant", "content": assistant_message})
        recent_turns = recent_turns[-20:]

        candidate_missing = (
            [str(field) for field in structured.get("candidate_missing_fields", []) if isinstance(field, str)]
            if isinstance(structured.get("candidate_missing_fields"), list)
            else []
        )
        next_question = structured.get("next_question") if isinstance(structured.get("next_question"), str) else None

        trace.append(self._trace_entry("design_capture", capture_message, session_id=session_id))
        log_event(
            self.logger,
            "planning_turn_end",
            session_id=session_id,
            candidate_missing_fields=candidate_missing,
            has_schema=self._schema_ingested(normalized_schema if isinstance(normalized_schema, dict) else None),
        )
        return {
            "design_brief": merged_brief.model_dump(),
            "conversation_summary": conversation_summary,
            "recent_turns": recent_turns,
            "assistant_message": assistant_message,
            "next_question": next_question,
            "candidate_missing_fields": candidate_missing,
            "normalized_schema": normalized_schema if isinstance(normalized_schema, dict) else {},
            "ui_hints": ui_hints if isinstance(ui_hints, dict) else {},
            "trace": trace,
            "mode": "planning",
        }

    async def _node_readiness_check(self, state: TurnState) -> TurnState:
        session = state.get("session") if isinstance(state.get("session"), dict) else {}
        session_id = state["session_id"]

        brief_payload = state.get("design_brief") if isinstance(state.get("design_brief"), dict) else session.get("design_brief")
        brief = DesignBriefModel.model_validate(brief_payload if isinstance(brief_payload, dict) else {})

        normalized_schema = (
            state.get("normalized_schema") if isinstance(state.get("normalized_schema"), dict) else session.get("normalized_schema")
        )
        has_schema = self._schema_ingested(normalized_schema if isinstance(normalized_schema, dict) else None)

        missing = self._deterministic_missing_fields(brief, has_schema)
        ready_to_generate = len(missing) == 0

        previous_ready = bool(session.get("ready_to_generate", False))
        previous_missing = list(session.get("missing_fields") or [])
        if previous_ready != ready_to_generate or previous_missing != missing:
            log_event(
                self.logger,
                "planning_readiness_changed",
                session_id=session_id,
                old_ready=previous_ready,
                new_ready=ready_to_generate,
                missing_fields=missing,
            )

        planning_status = "collecting"
        if ready_to_generate:
            planning_status = "approved" if bool(state.get("user_approved") or session.get("user_approved")) else "ready_for_approval"

        trace = list(state.get("trace") or [])
        trace.append(
            self._orchestrator_trace(
                "readiness_check",
                session_id,
                metadata={
                    "ready_to_generate": ready_to_generate,
                    "missing_fields": missing,
                    "has_schema": has_schema,
                },
            )
        )
        return {
            "missing_fields": missing,
            "ready_to_generate": ready_to_generate,
            "planning_status": planning_status,
            "trace": trace,
        }

    async def _node_approval_gate(self, state: TurnState) -> TurnState:
        session = state.get("session") if isinstance(state.get("session"), dict) else {}
        session_id = state["session_id"]
        message = str(state.get("message") or "")

        ready_to_generate = bool(state.get("ready_to_generate"))
        missing_fields = list(state.get("missing_fields") or [])
        explicit_approval = state.get("user_approval") if isinstance(state.get("user_approval"), bool) else None

        prior_approved = bool(state.get("user_approved") or session.get("user_approved"))
        approval_detected = self._detect_user_approval(message, explicit_approval)

        assistant_message = str(state.get("assistant_message") or "")
        next_question = state.get("next_question") if isinstance(state.get("next_question"), str) else None

        planning_status = str(state.get("planning_status") or "collecting")
        mode = "planning"
        proceed_to_generation = False
        user_approved = prior_approved

        if not ready_to_generate:
            user_approved = False
            planning_status = "collecting"
            mode = "planning"
            next_question = next_question or self._next_question_for_missing(missing_fields)
            if next_question:
                assistant_message = f"{assistant_message} {next_question}".strip()
        elif approval_detected:
            user_approved = True
            planning_status = "approved"
            proceed_to_generation = True
            mode = "generated"
            assistant_message = "Approval received. Starting generation."
            log_event(self.logger, "approval_received", session_id=session_id)
        else:
            user_approved = False
            planning_status = "ready_for_approval"
            mode = "ready_for_approval"
            next_question = "If this brief looks right, reply with 'generate' to start code generation."
            assistant_message = "Design brief is complete and ready. Reply with 'generate' when you are satisfied."
            log_event(self.logger, "approval_requested", session_id=session_id)
            log_event(self.logger, "generation_blocked_not_approved", session_id=session_id)

        trace = list(state.get("trace") or [])
        trace.append(
            self._orchestrator_trace(
                "approval_gate",
                session_id,
                metadata={
                    "ready_to_generate": ready_to_generate,
                    "user_approved": user_approved,
                    "proceed_to_generation": proceed_to_generation,
                    "planning_status": planning_status,
                },
            )
        )

        return {
            "requires_user_approval": True,
            "user_approved": user_approved,
            "planning_status": planning_status,
            "next_question": next_question,
            "assistant_message": assistant_message,
            "proceed_to_generation": proceed_to_generation,
            "mode": mode,
            "trace": trace,
        }

    async def _node_generation_pipeline(self, state: TurnState) -> TurnState:
        if not state.get("proceed_to_generation"):
            return {}

        session_id = state["session_id"]
        session = state.get("session") if isinstance(state.get("session"), dict) else {}
        trace = list(state.get("trace") or [])
        trace.append(self._orchestrator_trace("generation_start", session_id, metadata={"started": True}))

        normalized_schema = (
            state.get("normalized_schema") if isinstance(state.get("normalized_schema"), dict) else session.get("normalized_schema")
        )
        if not self._schema_ingested(normalized_schema if isinstance(normalized_schema, dict) else None):
            message = "Generation blocked: missing ingested DDL schema."
            trace.append(
                self._orchestrator_trace(
                    "generation_complete",
                    session_id,
                    metadata={"success": False, "reason": "missing_schema"},
                )
            )
            return {
                "mode": "error",
                "assistant_message": message,
                "result_message": message,
                "trace": trace,
            }

        brief_payload = state.get("design_brief") if isinstance(state.get("design_brief"), dict) else session.get("design_brief")
        brief = DesignBriefModel.model_validate(brief_payload if isinstance(brief_payload, dict) else {})
        prompt = self._planner_prompt_from_brief(
            brief,
            str(state.get("conversation_summary") or session.get("conversation_summary") or ""),
            str(state.get("message") or ""),
        )

        planning_result = await self._execute_planning(
            session_id,
            prompt,
            normalized_schema if isinstance(normalized_schema, dict) else {},
        )
        if str(planning_result.get("planner_output_type") or "") == "ClarificationRequest":
            trace.extend(planning_result.get("trace") or [])
            trace.append(
                self._orchestrator_trace(
                    "generation_complete",
                    session_id,
                    metadata={"success": False, "reason": "planner_clarification_required"},
                )
            )
            clarification = planning_result.get("clarification_request")
            message = (
                str(clarification)
                if isinstance(clarification, str) and clarification.strip()
                else "I need more detail before generating. Please clarify your UI intent."
            )
            return {
                "mode": "planning",
                "assistant_message": message,
                "planning_status": "collecting",
                "ready_to_generate": False,
                "user_approved": False,
                "requires_user_approval": True,
                "missing_fields": ["clarification_required"],
                "next_question": message,
                "trace": trace,
            }
        compile_result = await self._execute_compile(
            session_id,
            planning_result.get("ui_plan", {}),
            normalized_schema if isinstance(normalized_schema, dict) else {},
        )
        if not bool(compile_result.get("validation_report", {}).get("valid", False)):
            trace.extend(planning_result.get("trace") or [])
            trace.extend(compile_result.get("trace") or [])
            trace.append(
                self._orchestrator_trace(
                    "generation_complete",
                    session_id,
                    metadata={"success": False, "reason": "ir_validation_failed"},
                )
            )
            clarification = compile_result.get("clarification_request")
            message = (
                str(clarification)
                if isinstance(clarification, str) and clarification.strip()
                else "I could not build a valid IR from the current plan. Please clarify required components, fields, or actions."
            )
            return {
                "mode": "planning",
                "assistant_message": message,
                "planning_status": "collecting",
                "ready_to_generate": False,
                "user_approved": False,
                "requires_user_approval": True,
                "missing_fields": ["clarification_required"],
                "next_question": "Please clarify the requirements that caused IR validation failure.",
                "trace": trace,
            }
        emit_result = await self._execute_emit(
            session_id,
            planning_result.get("ui_plan", {}),
            compile_result.get("ir_payload", {}),
        )

        trace.extend(planning_result.get("trace") or [])
        trace.extend(compile_result.get("trace") or [])
        trace.extend(emit_result.get("trace") or [])
        trace.append(
            self._orchestrator_trace(
                "generation_complete",
                session_id,
                metadata={"success": True},
            )
        )

        log_event(self.logger, "generation_complete", session_id=session_id)
        return {
            "mode": "generated",
            "assistant_message": "Generation complete. You can now request patches or redesign.",
            "planning_status": "generated",
            "ui_plan": planning_result.get("ui_plan", {}),
            "critic": planning_result.get("critic", {}),
            "ir": compile_result.get("ir_payload", {}),
            "compile_validation": compile_result.get("validation_report", {}),
            "files": emit_result.get("files", {}),
            "support_files": emit_result.get("support_files", {}),
            "theme": emit_result.get("theme") if isinstance(emit_result.get("theme"), dict) else {},
            "trace": trace,
        }

    async def _node_patch_path(self, state: TurnState) -> TurnState:
        session = state.get("session") if isinstance(state.get("session"), dict) else {}
        session_id = state["session_id"]
        trace = list(state.get("trace") or [])

        ir_payload = session.get("ir")
        if not isinstance(ir_payload, dict) or not ir_payload:
            message = "No IR available. Generate once before applying patches."
            return {
                "mode": "error",
                "assistant_message": message,
                "result_message": message,
                "applied": False,
                "trace": trace,
            }

        patch_result = await self._execute_patch(session_id, str(state.get("message") or ""), ir_payload)
        trace.extend(patch_result.get("trace") or [])

        if not patch_result.get("applied"):
            trace.append(
                self._orchestrator_trace(
                    "patch_path",
                    session_id,
                    metadata={"applied": False, "op_type": patch_result.get("patch_op", {}).get("op_type")},
                )
            )
            return {
                "mode": "error",
                "assistant_message": str(patch_result.get("message") or "Patch failed."),
                "patch_op": patch_result.get("patch_op", {}),
                "updated_ir": ir_payload,
                "applied": False,
                "trace": trace,
            }

        updated_ir = patch_result.get("updated_ir") if isinstance(patch_result.get("updated_ir"), dict) else ir_payload
        ui_plan = session.get("ui_plan") if isinstance(session.get("ui_plan"), dict) else {}
        emit_result = await self._execute_emit(session_id, ui_plan, updated_ir)
        trace.extend(emit_result.get("trace") or [])
        trace.append(
            self._orchestrator_trace(
                "patch_path",
                session_id,
                metadata={"applied": True, "op_type": patch_result.get("patch_op", {}).get("op_type")},
            )
        )
        return {
            "mode": "patch_applied",
            "assistant_message": "Patch applied and regenerated files.",
            "patch_op": patch_result.get("patch_op", {}),
            "updated_ir": updated_ir,
            "ir": updated_ir,
            "files": emit_result.get("files", {}),
            "support_files": emit_result.get("support_files", {}),
            "theme": emit_result.get("theme") if isinstance(emit_result.get("theme"), dict) else {},
            "applied": True,
            "trace": trace,
        }

    async def _node_schema_analysis(self, state: TurnState) -> TurnState:
        ddl = str(state.get("ddl") or "")
        if not ddl:
            return {"result_message": "DDL is required for generation."}

        result = await self._execute_schema_analysis(state["session_id"], ddl)
        return {
            "normalized_schema": result.get("normalized_schema", {}),
            "ui_hints": result.get("ui_hints", {}),
            "trace": list(state.get("trace") or []) + list(result.get("trace") or []),
        }

    async def _node_planning(self, state: TurnState) -> TurnState:
        result = await self._execute_planning(
            state["session_id"],
            str(state.get("message") or ""),
            state.get("normalized_schema") if isinstance(state.get("normalized_schema"), dict) else {},
        )
        return {
            "ui_plan": result.get("ui_plan", {}),
            "critic": result.get("critic", {}),
            "trace": list(state.get("trace") or []) + list(result.get("trace") or []),
        }

    async def _node_compile(self, state: TurnState) -> TurnState:
        result = await self._execute_compile(
            state["session_id"],
            state.get("ui_plan") if isinstance(state.get("ui_plan"), dict) else {},
            state.get("normalized_schema") if isinstance(state.get("normalized_schema"), dict) else {},
        )
        return {
            "ir": result.get("ir_payload", {}),
            "critic": {"validation_report": result.get("validation_report", {})},
            "trace": list(state.get("trace") or []) + list(result.get("trace") or []),
        }

    async def _node_emit(self, state: TurnState) -> TurnState:
        result = await self._execute_emit(
            state["session_id"],
            state.get("ui_plan") if isinstance(state.get("ui_plan"), dict) else {},
            state.get("ir") if isinstance(state.get("ir"), dict) else {},
        )
        return {
            "files": result.get("files", {}),
            "support_files": result.get("support_files", {}),
            "theme": result.get("theme") if isinstance(result.get("theme"), dict) else {},
            "trace": list(state.get("trace") or []) + list(result.get("trace") or []),
        }

    async def _node_patch(self, state: TurnState) -> TurnState:
        session = state.get("session") if isinstance(state.get("session"), dict) else {}
        ir_payload = state.get("ir") if isinstance(state.get("ir"), dict) and state.get("ir") else session.get("ir")
        if not isinstance(ir_payload, dict) or not ir_payload:
            return {
                "applied": False,
                "result_message": "No IR available. Generate once before applying patches.",
            }

        result = await self._execute_patch(state["session_id"], str(state.get("message") or ""), ir_payload)
        updates: TurnState = {
            "patch_op": result.get("patch_op", {}),
            "updated_ir": result.get("updated_ir", ir_payload),
            "applied": bool(result.get("applied")),
            "result_message": str(result.get("message") or ""),
            "trace": list(state.get("trace") or []) + list(result.get("trace") or []),
        }
        if updates.get("applied"):
            updates["ir"] = updates.get("updated_ir", ir_payload)
        return updates

    def _route_after_entry(self, state: TurnState) -> str:
        route = str(state.get("route") or "design_capture")
        if route in {"patch_path", "replan_path", "design_capture"}:
            return route
        return "design_capture"

    def _route_after_approval_gate(self, state: TurnState) -> str:
        if state.get("proceed_to_generation"):
            return "generation_pipeline"
        return "end"

    def _build_single_node_graph(self, node_name: str, node_fn: Callable[..., Any]) -> Any:
        graph = StateGraph(TurnState)
        graph.add_node(node_name, node_fn)
        graph.add_edge(START, node_name)
        graph.add_edge(node_name, END)
        return graph.compile()

    def _build_turn_graph(self) -> Any:
        graph = StateGraph(TurnState)
        graph.add_node("route_turn", self._node_route_turn)
        graph.add_node("patch_path", self._node_patch_path)
        graph.add_node("replan_path", self._node_replan_path)
        graph.add_node("design_capture", self._node_design_capture)
        graph.add_node("readiness_check", self._node_readiness_check)
        graph.add_node("approval_gate", self._node_approval_gate)
        graph.add_node("generation_pipeline", self._node_generation_pipeline)

        graph.add_edge(START, "route_turn")
        graph.add_conditional_edges(
            "route_turn",
            self._route_after_entry,
            {
                "patch_path": "patch_path",
                "replan_path": "replan_path",
                "design_capture": "design_capture",
            },
        )

        graph.add_edge("patch_path", END)
        graph.add_edge("replan_path", "design_capture")
        graph.add_edge("design_capture", "readiness_check")
        graph.add_edge("readiness_check", "approval_gate")
        graph.add_conditional_edges(
            "approval_gate",
            self._route_after_approval_gate,
            {
                "generation_pipeline": "generation_pipeline",
                "end": END,
            },
        )
        graph.add_edge("generation_pipeline", END)
        return graph.compile()

    async def run_schema_analysis(self, session_id: str, ddl: str) -> dict[str, Any]:
        log_event(self.logger, "run_schema_analysis_start", session_id=session_id)
        final_state = await self.schema_graph.ainvoke(
            {
                "session_id": session_id,
                "ddl": ddl,
                "trace": [],
            }
        )
        result = {
            "normalized_schema": final_state.get("normalized_schema", {}),
            "ui_hints": final_state.get("ui_hints", {}),
            "trace": list(final_state.get("trace") or []),
        }
        log_event(
            self.logger,
            "run_schema_analysis_end",
            session_id=session_id,
            trace_steps=[item.get("step") for item in result["trace"]],
        )
        return result

    async def run_planning(self, session_id: str, prompt: str, normalized_schema: dict | None) -> dict[str, Any]:
        log_event(self.logger, "run_planning_start", session_id=session_id)
        final_state = await self.planning_graph.ainvoke(
            {
                "session_id": session_id,
                "message": prompt,
                "normalized_schema": normalized_schema or {},
                "trace": [],
            }
        )
        result = {
            "ui_plan": final_state.get("ui_plan", {}),
            "critic": final_state.get("critic", {}),
            "trace": list(final_state.get("trace") or []),
        }
        log_event(
            self.logger,
            "run_planning_end",
            session_id=session_id,
            trace_steps=[item.get("step") for item in result["trace"]],
        )
        return result

    async def run_compile(
        self,
        session_id: str,
        ui_plan: dict,
        normalized_schema: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        log_event(self.logger, "run_compile_start", session_id=session_id)
        final_state = await self.compile_graph.ainvoke(
            {
                "session_id": session_id,
                "ui_plan": ui_plan,
                "normalized_schema": normalized_schema or {},
                "trace": [],
            }
        )
        result = {
            "ir_payload": final_state.get("ir", {}),
            "validation_report": final_state.get("critic", {}).get("validation_report", {}),
            "trace": list(final_state.get("trace") or []),
        }
        log_event(
            self.logger,
            "run_compile_end",
            session_id=session_id,
            trace_steps=[item.get("step") for item in result["trace"]],
        )
        return result

    async def run_emit(self, session_id: str, ui_plan: dict, ir_payload: dict) -> dict[str, Any]:
        log_event(self.logger, "run_emit_start", session_id=session_id)
        final_state = await self.emit_graph.ainvoke(
            {
                "session_id": session_id,
                "ui_plan": ui_plan,
                "ir": ir_payload,
                "trace": [],
            }
        )
        result = {
            "files": final_state.get("files", {}),
            "support_files": final_state.get("support_files", {}),
            "theme": final_state.get("theme", {}),
            "trace": list(final_state.get("trace") or []),
        }
        log_event(
            self.logger,
            "run_emit_end",
            session_id=session_id,
            trace_steps=[item.get("step") for item in result["trace"]],
            files=list(result["files"].keys()),
            support_files=list(result["support_files"].keys()),
        )
        return result

    async def run_patch(self, session_id: str, instruction: str, ir_payload: dict) -> dict[str, Any]:
        log_event(self.logger, "run_patch_start", session_id=session_id)
        final_state = await self.patch_graph.ainvoke(
            {
                "session_id": session_id,
                "message": instruction,
                "ir": ir_payload,
                "trace": [],
            }
        )
        if not final_state.get("patch_op"):
            result = {
                "patch_op": PatchOp(
                    op_type="invalid",
                    target="",
                    payload={"reason": "missing patch classification"},
                ).model_dump(),
                "updated_ir": ir_payload,
                "applied": False,
                "message": str(final_state.get("result_message") or "Invalid patch instruction."),
                "trace": list(final_state.get("trace") or []),
            }
            log_event(
                self.logger,
                "run_patch_end",
                session_id=session_id,
                applied=False,
                trace_steps=[item.get("step") for item in result["trace"]],
            )
            return result

        result = {
            "patch_op": final_state.get("patch_op", {}),
            "updated_ir": final_state.get("updated_ir", ir_payload),
            "applied": bool(final_state.get("applied")),
            "message": str(final_state.get("result_message") or ""),
            "trace": list(final_state.get("trace") or []),
        }
        log_event(
            self.logger,
            "run_patch_end",
            session_id=session_id,
            applied=result["applied"],
            trace_steps=[item.get("step") for item in result["trace"]],
        )
        return result

    async def run_turn(
        self,
        session_id: str,
        message: str,
        session: dict,
        ddl: str | None = None,
        user_approval: bool | None = None,
    ) -> dict[str, Any]:
        log_event(
            self.logger,
            "run_turn_start",
            session_id=session_id,
            message_preview=self._preview(message),
            has_ddl=bool(ddl),
            user_approval=user_approval,
        )

        initial_state: TurnState = {
            "session_id": session_id,
            "message": message,
            "session": session,
            "ddl": ddl,
            "user_approval": user_approval,
            "design_brief": session.get("design_brief") if isinstance(session.get("design_brief"), dict) else {},
            "conversation_summary": str(session.get("conversation_summary") or ""),
            "recent_turns": list(session.get("recent_turns") or []),
            "user_approved": bool(session.get("user_approved", False)),
            "normalized_schema": session.get("normalized_schema") if isinstance(session.get("normalized_schema"), dict) else {},
            "ui_hints": session.get("ui_hints") if isinstance(session.get("ui_hints"), dict) else {},
            "trace": [],
        }

        final_state = await self.turn_graph.ainvoke(initial_state)
        trace = list(final_state.get("trace") or [])

        mode = str(final_state.get("mode") or "planning")
        if mode not in {"planning", "ready_for_approval", "generated", "patch_applied", "error"}:
            mode = "error"

        brief_payload = final_state.get("design_brief") if isinstance(final_state.get("design_brief"), dict) else session.get("design_brief")
        design_brief = DesignBriefModel.model_validate(brief_payload if isinstance(brief_payload, dict) else {})

        planning_status = str(final_state.get("planning_status") or session.get("planning_status") or "collecting")
        if mode == "generated":
            planning_status = "generated"

        missing_fields = [str(item) for item in (final_state.get("missing_fields") or session.get("missing_fields") or [])]
        ready_to_generate = bool(
            final_state.get("ready_to_generate")
            if "ready_to_generate" in final_state
            else session.get("ready_to_generate", False)
        )
        requires_user_approval = True
        user_approved_state = bool(
            final_state.get("user_approved")
            if "user_approved" in final_state
            else session.get("user_approved", False)
        )
        next_question = final_state.get("next_question") if isinstance(final_state.get("next_question"), str) else None

        assistant_message = str(
            final_state.get("assistant_message")
            or final_state.get("result_message")
            or "Done."
        )

        normalized_schema = final_state.get("normalized_schema") if isinstance(final_state.get("normalized_schema"), dict) else session.get("normalized_schema")
        ui_hints = final_state.get("ui_hints") if isinstance(final_state.get("ui_hints"), dict) else session.get("ui_hints")
        ui_plan = final_state.get("ui_plan") if isinstance(final_state.get("ui_plan"), dict) else session.get("ui_plan")
        ir_payload = final_state.get("ir") if isinstance(final_state.get("ir"), dict) else session.get("ir")
        files = final_state.get("files") if isinstance(final_state.get("files"), dict) else session.get("generated_files")
        support_files = (
            final_state.get("support_files")
            if isinstance(final_state.get("support_files"), dict)
            else session.get("generated_support_files")
        )

        result = {
            "intent": str(final_state.get("intent") or "NEW_GENERATION"),
            "mode": mode,
            "assistant_message": assistant_message,
            "planning": {
                "status": planning_status,
                "design_brief": design_brief.model_dump(),
                "missing_fields": missing_fields,
                "ready_to_generate": ready_to_generate,
                "requires_user_approval": requires_user_approval,
                "user_approved": user_approved_state,
                "next_question": next_question,
            },
            "normalized_schema": normalized_schema if isinstance(normalized_schema, dict) else {},
            "ui_hints": ui_hints if isinstance(ui_hints, dict) else {},
            "ui_plan": ui_plan if isinstance(ui_plan, dict) else {},
            "critic": final_state.get("critic") if isinstance(final_state.get("critic"), dict) else session.get("critic", {}),
            "ir": ir_payload if isinstance(ir_payload, dict) else {},
            "files": files if isinstance(files, dict) else {},
            "support_files": support_files if isinstance(support_files, dict) else {},
            "theme": final_state.get("theme") if isinstance(final_state.get("theme"), dict) else {},
            "patch_op": final_state.get("patch_op") if isinstance(final_state.get("patch_op"), dict) else None,
            "updated_ir": final_state.get("updated_ir") if isinstance(final_state.get("updated_ir"), dict) else None,
            "applied": bool(final_state.get("applied")) if "applied" in final_state else None,
            "conversation_summary": str(final_state.get("conversation_summary") or session.get("conversation_summary") or ""),
            "recent_turns": list(final_state.get("recent_turns") or session.get("recent_turns") or []),
            "trace": trace,
        }

        log_event(
            self.logger,
            "run_turn_end",
            session_id=session_id,
            mode=mode,
            planning_status=planning_status,
            ready_to_generate=ready_to_generate,
            user_approved=user_approved_state,
            trace_steps=[item.get("step") for item in trace],
        )
        return result

    def agents_manifest(self) -> list[dict[str, Any]]:
        agents = [
            self,
            self.schema_analyst,
            self.design_conversation,
            self.planner,
            self.critic,
            self.ir_compiler,
            self.emitter,
            self.patch_classifier,
        ]
        manifest: list[dict[str, Any]] = []
        for agent in agents:
            first_non_empty_line = ""
            for line in str(getattr(agent, "system_prompt", "")).splitlines():
                stripped = line.strip()
                if stripped:
                    first_non_empty_line = stripped
                    break

            manifest.append(
                {
                    "agent_id": getattr(agent, "agent_id", "unknown"),
                    "model": getattr(agent, "model", "unknown"),
                    "prompt_preview": first_non_empty_line,
                    "supports_execute_stream": callable(getattr(agent, "execute", None))
                    and callable(getattr(agent, "stream", None)),
                }
            )
        return manifest
