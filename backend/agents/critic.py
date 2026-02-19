from __future__ import annotations

import json
from typing import AsyncIterator

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from backend.agents.base import AgentContext, AgentMessage, BaseAgent
from backend.agents.prompt_loader import load_prompt
from backend.agents.structured_output import extract_json_object
from backend.core.llm import LLMClient


class CriticReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    valid: bool
    issues: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class CriticOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    critic_report: CriticReport


class CriticAgent(BaseAgent):
    def __init__(self, model: str = "critic-stub") -> None:
        super().__init__(
            agent_id="critic",
            model=model,
            system_prompt=load_prompt("critic"),
        )
        self.llm = LLMClient(model)

    def validate(self, plan: dict) -> dict:
        issues: list[str] = []
        notes = ["POC critic stub"]
        components = plan.get("components") if isinstance(plan, dict) else None
        if not isinstance(components, list) or not components:
            issues.append("Plan has no components.")
        pages = plan.get("pages") if isinstance(plan, dict) else None
        if not isinstance(pages, list) or not pages:
            issues.append("Plan has no pages.")

        return {"valid": not issues, "issues": issues, "notes": notes}

    def _parse_structured_output(self, llm_output: str) -> CriticOutput | None:
        payload = extract_json_object(llm_output)
        if payload is None:
            return None

        candidate = payload if "critic_report" in payload else {"critic_report": payload}
        try:
            return CriticOutput.model_validate(candidate, strict=True)
        except ValidationError:
            return None

    async def execute(self, context: AgentContext) -> AgentMessage:
        plan = context.metadata.get("ui_plan")
        plan_payload = plan if isinstance(plan, dict) else {}
        llm_prompt = (
            f"{self.system_prompt}\n\n"
            f"Session: {context.session_id}\n"
            "Task: Validate UI plan for schema and UX consistency.\n"
            f"Plan:\n{json.dumps(plan_payload, ensure_ascii=True)}\n\n"
            "Return ONLY JSON with keys:\n"
            '{ "critic_report": { "valid": boolean, "issues": string[], "notes": string[] } }\n'
            "Do not include markdown fences or commentary."
        )
        llm_output = await self.llm.complete(llm_prompt)
        parsed = self._parse_structured_output(llm_output)
        if parsed is not None:
            report = parsed.critic_report.model_dump()
            summary = llm_output
            source = "llm_structured"
        else:
            report = self.validate(plan_payload)
            summary = (
                f"{llm_output}\n\n"
                "[critic] Falling back to deterministic validation because LLM output was not valid JSON."
            )
            source = "deterministic_fallback"

        return AgentMessage(
            role="assistant",
            content=summary,
            agent_id=self.agent_id,
            metadata={"structured_output": {"critic_report": report, "critic_source": source}},
        )

    async def stream(self, context: AgentContext) -> AsyncIterator[str]:
        llm_prompt = (
            f"{self.system_prompt}\n\n"
            f"Session: {context.session_id}\n"
            "Task: Stream critique summary.\n"
            f"Plan:\n{context.metadata.get('ui_plan')}\n"
        )
        async for token in self.llm.stream(llm_prompt):
            yield token
