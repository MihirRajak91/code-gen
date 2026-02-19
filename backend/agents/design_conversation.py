from __future__ import annotations

import json
import re
from typing import AsyncIterator

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from backend.agents.base import AgentContext, AgentMessage, BaseAgent
from backend.agents.prompt_loader import load_prompt
from backend.agents.structured_output import extract_json_object
from backend.core.llm import LLMClient
from backend.ir.models import DesignBriefModel


REQUIRED_BRIEF_FIELDS = ("goal", "screens", "data_entities", "core_actions")
FIELD_QUESTIONS = {
    "goal": "What is the primary goal for this UI?",
    "screens": "Which screens should we include first (for example: dashboard, form, detail)?",
    "data_entities": "Which core data entities should this UI work with?",
    "core_actions": "What are the key user actions (for example: create, edit, approve, export)?",
}


class DesignBriefDelta(BaseModel):
    goal: str | None = None
    screens: list[str] | None = None
    data_entities: list[str] | None = None
    core_actions: list[str] | None = None
    style_direction: str | None = None
    constraints: list[str] | None = None
    notes: str | None = None


class DesignConversationOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    brief_delta: DesignBriefDelta = Field(default_factory=DesignBriefDelta)
    assistant_message: str
    next_question: str | None = None
    candidate_missing_fields: list[str] = Field(default_factory=list)
    conversation_summary_delta: str = ""


def _normalize_text(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def _split_items(raw: str) -> list[str]:
    normalized = raw.replace("\n", ",")
    normalized = re.sub(r"\band\b", ",", normalized, flags=re.IGNORECASE)
    items = [_normalize_text(item) for item in normalized.split(",")]
    return [item for item in items if item]


def _extract_tagged_value(message: str, labels: tuple[str, ...]) -> str | None:
    pattern = r"(?:^|[\n\r]|[.;])\s*(?:" + "|".join(re.escape(label) for label in labels) + r")\s*[:=-]\s*([^\n\r.;]+)"
    match = re.search(pattern, message, flags=re.IGNORECASE)
    if not match:
        return None
    value = _normalize_text(match.group(1))
    return value or None


def _extract_tagged_list(message: str, labels: tuple[str, ...]) -> list[str] | None:
    tagged_value = _extract_tagged_value(message, labels)
    if tagged_value is None:
        return None
    values = _split_items(tagged_value)
    return values or None


def _merge_list(existing: list[str], incoming: list[str]) -> list[str]:
    merged: list[str] = list(existing)
    seen = {item.lower() for item in merged}
    for value in incoming:
        lowered = value.lower()
        if lowered in seen:
            continue
        merged.append(value)
        seen.add(lowered)
    return merged


def merge_design_brief(current: DesignBriefModel, delta: DesignBriefDelta | dict) -> DesignBriefModel:
    parsed_delta = delta if isinstance(delta, DesignBriefDelta) else DesignBriefDelta.model_validate(delta or {})
    payload = current.model_dump()

    if parsed_delta.goal:
        payload["goal"] = _normalize_text(parsed_delta.goal)
    if parsed_delta.screens:
        payload["screens"] = _merge_list(payload.get("screens", []), parsed_delta.screens)
    if parsed_delta.data_entities:
        payload["data_entities"] = _merge_list(payload.get("data_entities", []), parsed_delta.data_entities)
    if parsed_delta.core_actions:
        payload["core_actions"] = _merge_list(payload.get("core_actions", []), parsed_delta.core_actions)
    if parsed_delta.style_direction:
        payload["style_direction"] = _normalize_text(parsed_delta.style_direction)
    if parsed_delta.constraints:
        payload["constraints"] = _merge_list(payload.get("constraints", []), parsed_delta.constraints)
    if parsed_delta.notes:
        existing_notes = _normalize_text(payload.get("notes", ""))
        new_notes = _normalize_text(parsed_delta.notes)
        if existing_notes and existing_notes.lower() != new_notes.lower():
            payload["notes"] = f"{existing_notes}\n{new_notes}"
        else:
            payload["notes"] = new_notes

    return DesignBriefModel.model_validate(payload)


def _candidate_missing_fields(brief: DesignBriefModel) -> list[str]:
    missing: list[str] = []
    if not brief.goal.strip():
        missing.append("goal")
    if not brief.screens:
        missing.append("screens")
    if not brief.data_entities:
        missing.append("data_entities")
    if not brief.core_actions:
        missing.append("core_actions")
    return missing


class DesignConversationAgent(BaseAgent):
    def __init__(self, model: str = "design-conversation-stub") -> None:
        super().__init__(
            agent_id="design_conversation",
            model=model,
            system_prompt=load_prompt("design_conversation"),
        )
        self.llm = LLMClient(model)

    def _parse_structured_output(self, llm_output: str) -> DesignConversationOutput | None:
        payload = extract_json_object(llm_output)
        if payload is None:
            return None
        try:
            return DesignConversationOutput.model_validate(payload, strict=True)
        except ValidationError:
            return None

    def _fallback_extract(self, user_message: str, current_brief: DesignBriefModel) -> DesignConversationOutput:
        message = user_message.strip()

        goal = _extract_tagged_value(message, ("goal",))
        screens = _extract_tagged_list(message, ("screens", "screen", "pages", "views"))
        data_entities = _extract_tagged_list(message, ("entities", "entity", "data_entities", "tables", "data"))
        core_actions = _extract_tagged_list(message, ("actions", "core_actions", "workflows", "operations"))
        style_direction = _extract_tagged_value(message, ("style", "style_direction", "theme", "look"))
        constraints = _extract_tagged_list(message, ("constraints", "constraint", "requirements", "limits"))
        notes = _extract_tagged_value(message, ("notes", "note"))

        if not goal and not current_brief.goal.strip():
            sentence = re.split(r"[.!?\n]", message)[0]
            sentence = _normalize_text(sentence)
            if sentence and len(sentence.split()) >= 5:
                goal = sentence

        delta = DesignBriefDelta(
            goal=goal,
            screens=screens,
            data_entities=data_entities,
            core_actions=core_actions,
            style_direction=style_direction,
            constraints=constraints,
            notes=notes,
        )
        merged_brief = merge_design_brief(current_brief, delta)
        missing = _candidate_missing_fields(merged_brief)

        assistant_message = "Captured design updates."
        next_question = None
        if missing:
            target = missing[0]
            next_question = FIELD_QUESTIONS[target]
            assistant_message = f"Captured what I could. We still need `{target}` before generation."
        else:
            assistant_message = "Design brief looks complete. I can generate once you approve."

        summary_delta = _normalize_text(message)[:400]
        return DesignConversationOutput(
            brief_delta=delta,
            assistant_message=assistant_message,
            next_question=next_question,
            candidate_missing_fields=missing,
            conversation_summary_delta=summary_delta,
        )

    async def execute(self, context: AgentContext) -> AgentMessage:
        brief_payload = context.metadata.get("design_brief")
        current_brief = DesignBriefModel.model_validate(brief_payload if isinstance(brief_payload, dict) else {})
        llm_prompt = (
            f"{self.system_prompt}\n\n"
            f"Session: {context.session_id}\n"
            "Task: update the design brief from this user turn.\n"
            f"Current brief:\n{json.dumps(current_brief.model_dump(), ensure_ascii=True)}\n"
            f"User turn:\n{context.prompt}\n"
        )
        llm_output = await self.llm.complete(llm_prompt)
        parsed = self._parse_structured_output(llm_output)
        if parsed is not None:
            output = parsed
            source = "llm_structured"
            summary = llm_output
        else:
            output = self._fallback_extract(context.prompt, current_brief)
            source = "deterministic_fallback"
            summary = (
                f"{llm_output}\n\n"
                "[design_conversation] Falling back to deterministic extraction because LLM output was not valid JSON."
            )

        return AgentMessage(
            role="assistant",
            content=summary,
            agent_id=self.agent_id,
            metadata={
                "structured_output": {
                    **output.model_dump(),
                    "design_capture_source": source,
                }
            },
        )

    async def stream(self, context: AgentContext) -> AsyncIterator[str]:
        llm_prompt = (
            f"{self.system_prompt}\n\n"
            f"Session: {context.session_id}\n"
            "Task: Stream concise planning status.\n"
            f"User turn:\n{context.prompt}\n"
        )
        async for token in self.llm.stream(llm_prompt):
            yield token
