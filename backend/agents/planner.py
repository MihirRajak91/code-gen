from __future__ import annotations

import json
from typing import AsyncIterator

from pydantic import ValidationError

from backend.agents.base import AgentContext, AgentMessage, BaseAgent
from backend.agents.prompt_loader import load_prompt
from backend.agents.structured_output import extract_json_object
from backend.core.llm import LLMClient
from backend.ir.models import UIPlan


class PlannerAgent(BaseAgent):
    def __init__(self, model: str = "planner-stub") -> None:
        super().__init__(
            agent_id="planner",
            model=model,
            system_prompt=load_prompt("planner"),
        )
        self.llm = LLMClient(model)

    def build_plan(self, prompt: str, schema: dict | None = None) -> UIPlan:
        title = "Generated UI from prompt"
        pages = ["dashboard"]
        components = ["Card", "Table"]
        if "form" in prompt.lower():
            pages = ["form"]
            components = ["Card", "Button"]
        return UIPlan(title=title, pages=pages, components=components, notes="POC planner stub")

    @staticmethod
    def _needs_clarification(prompt: str) -> bool:
        lowered = prompt.lower().strip()
        if len(lowered.split()) < 4:
            return True
        ambiguous_tokens = (
            "whatever",
            "anything",
            "you decide",
            "something cool",
            "not sure",
        )
        return any(token in lowered for token in ambiguous_tokens)

    def _parse_plan_from_output(self, llm_output: str) -> UIPlan | None:
        payload = extract_json_object(llm_output)
        if payload is None:
            return None
        try:
            return UIPlan.model_validate(payload, strict=True)
        except ValidationError:
            return None

    async def execute(self, context: AgentContext) -> AgentMessage:
        schema = context.metadata.get("normalized_schema")
        schema_payload = schema if isinstance(schema, dict) else {}
        llm_prompt = (
            f"{self.system_prompt}\n\n"
            f"Session: {context.session_id}\n"
            "Task: Build a UI plan from user intent and schema.\n"
            f"Intent:\n{context.prompt}\n"
            f"Schema facts:\n{json.dumps(schema_payload, ensure_ascii=True)}\n\n"
            "Return ONLY JSON with keys:\n"
            '{ "title": string, "pages": string[], "components": string[], "notes": string }\n'
            "Do not include markdown fences or commentary."
        )
        llm_output = await self.llm.complete(llm_prompt)
        parsed_plan = self._parse_plan_from_output(llm_output)
        if parsed_plan is not None:
            plan = parsed_plan
            summary = llm_output
            source = "llm_structured"
        else:
            plan = self.build_plan(context.prompt, schema_payload)
            summary = (
                f"{llm_output}\n\n"
                "[planner] Falling back to deterministic plan because LLM output was not valid UIPlan JSON."
            )
            source = "deterministic_fallback"
        clarification_request = None
        output_type = "BuildPlan"
        if self._needs_clarification(context.prompt):
            output_type = "ClarificationRequest"
            clarification_request = (
                "Please clarify the primary screen, key entities, and core actions before I finalize the build plan."
            )
        return AgentMessage(
            role="assistant",
            content=summary,
            agent_id=self.agent_id,
            metadata={
                "structured_output": {
                    "ui_plan": plan.model_dump(),
                    "plan_source": source,
                    "planner_output_type": output_type,
                    "clarification_request": clarification_request,
                }
            },
        )

    async def stream(self, context: AgentContext) -> AsyncIterator[str]:
        llm_prompt = (
            f"{self.system_prompt}\n\n"
            f"Session: {context.session_id}\n"
            "Task: Stream UI planning summary.\n"
            f"Intent:\n{context.prompt}\n"
        )
        async for token in self.llm.stream(llm_prompt):
            yield token
