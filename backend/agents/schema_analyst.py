from __future__ import annotations

from typing import AsyncIterator

from pydantic import BaseModel, ConfigDict, ValidationError

from backend.agents.base import AgentContext, AgentMessage, BaseAgent
from backend.agents.prompt_loader import load_prompt
from backend.agents.structured_output import extract_json_object
from backend.core.llm import LLMClient
from backend.schema.intelligence import SchemaUIHints, infer_ui_hints
from backend.schema.normalizer import NormalizedSchemaModel, normalize_ast
from backend.schema.parser import parse_ddl


class SchemaAnalystOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    normalized_schema: NormalizedSchemaModel
    ui_hints: SchemaUIHints


class SchemaAnalyst(BaseAgent):
    def __init__(self, model: str = "schema-analyst-stub") -> None:
        super().__init__(
            agent_id="schema_analyst",
            model=model,
            system_prompt=load_prompt("schema_analyst"),
        )
        self.llm = LLMClient(model)

    def analyze(self, ddl: str) -> dict:
        ast_nodes = parse_ddl(ddl)
        normalized = normalize_ast(ast_nodes)
        hints = infer_ui_hints(normalized)
        return {
            "normalized_schema": normalized.model_dump(),
            "ui_hints": hints.model_dump(),
        }

    def _parse_structured_output(self, llm_output: str) -> SchemaAnalystOutput | None:
        payload = extract_json_object(llm_output)
        if payload is None:
            return None
        try:
            return SchemaAnalystOutput.model_validate(payload, strict=True)
        except ValidationError:
            return None

    async def execute(self, context: AgentContext) -> AgentMessage:
        llm_prompt = (
            f"{self.system_prompt}\n\n"
            f"Session: {context.session_id}\n"
            "Task: Analyze provided DDL and return normalized schema facts.\n"
            f"DDL:\n{context.prompt}\n\n"
            "Return ONLY JSON with keys:\n"
            '{ "normalized_schema": {"tables": [...]}, "ui_hints": {"unit_fields": [], "fk_label_candidates": [], "computed_candidates": []} }\n'
            "Do not include markdown fences or commentary."
        )
        llm_output = await self.llm.complete(llm_prompt)
        parsed = self._parse_structured_output(llm_output)
        if parsed is not None:
            structured = parsed.model_dump()
            summary = llm_output
            source = "llm_structured"
        else:
            structured = self.analyze(context.prompt)
            summary = (
                f"{llm_output}\n\n"
                "[schema_analyst] Falling back to deterministic analysis because LLM output was not valid JSON."
            )
            source = "deterministic_fallback"

        return AgentMessage(
            role="assistant",
            content=summary,
            agent_id=self.agent_id,
            metadata={"structured_output": {**structured, "analysis_source": source}},
        )

    async def stream(self, context: AgentContext) -> AsyncIterator[str]:
        llm_prompt = (
            f"{self.system_prompt}\n\n"
            f"Session: {context.session_id}\n"
            "Task: Stream schema-analysis summary.\n"
            f"DDL:\n{context.prompt}\n"
        )
        async for token in self.llm.stream(llm_prompt):
            yield token
