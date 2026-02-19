from __future__ import annotations

import re
from typing import AsyncIterator

from pydantic import BaseModel, ConfigDict, ValidationError

from backend.agents.base import AgentContext, AgentMessage, BaseAgent
from backend.agents.prompt_loader import load_prompt
from backend.agents.structured_output import extract_json_object
from backend.core.llm import LLMClient
from backend.ir.patch import PatchOp


class PatchClassifierOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    patch_op: PatchOp


class PatchClassifier(BaseAgent):
    def __init__(self, model: str = "patch-classifier-stub") -> None:
        super().__init__(
            agent_id="patch_classifier",
            model=model,
            system_prompt=load_prompt("patch_classifier"),
        )
        self.llm = LLMClient(model)

    def classify(self, instruction: str) -> PatchOp:
        lower = instruction.strip().lower()
        if not lower:
            return PatchOp(
                op_type="invalid",
                target="",
                payload={
                    "reason": "empty instruction",
                    "supported": ["move_component", "update_prop", "theme_override"],
                },
            )

        theme_tokens = ("theme", "color", "spacing", "padding", "margin", "font", "style")
        move_tokens = ("move", "shift", "reposition", "left", "right", "top", "bottom", "up", "down")
        update_tokens = ("update", "change", "edit", "rename", "replace")
        
        def has_token(text: str, token: str) -> bool:
            return re.search(rf"\b{re.escape(token)}\b", text) is not None

        if any(has_token(lower, token) for token in theme_tokens):
            return PatchOp(
                op_type="theme_override",
                target="layout",
                payload={"accent": "slate", "source_instruction": instruction},
            )

        if any(has_token(lower, token) for token in move_tokens):
            delta = "left_10"
            if has_token(lower, "right"):
                delta = "right_10"
            elif has_token(lower, "up") or has_token(lower, "top"):
                delta = "up_10"
            elif has_token(lower, "down") or has_token(lower, "bottom"):
                delta = "down_10"

            return PatchOp(
                op_type="move_component",
                target="component_tree",
                payload={"delta": delta, "source_instruction": instruction},
            )

        if any(has_token(lower, token) for token in update_tokens):
            return PatchOp(
                op_type="update_prop",
                target="component_tree",
                payload={"prop": "title", "source_instruction": instruction},
            )

        return PatchOp(
            op_type="invalid",
            target="",
            payload={
                "reason": "unsupported instruction",
                "supported": ["move_component", "update_prop", "theme_override"],
                "examples": [
                    "move table left 10",
                    "update title text",
                    "change theme colors",
                ],
            },
        )

    def _parse_structured_output(self, llm_output: str) -> PatchClassifierOutput | None:
        payload = extract_json_object(llm_output)
        if payload is None:
            return None

        candidate = payload if "patch_op" in payload else {"patch_op": payload}
        try:
            return PatchClassifierOutput.model_validate(candidate, strict=True)
        except ValidationError:
            return None

    def _enforce_guardrails(self, instruction: str, candidate: PatchOp) -> tuple[PatchOp, str]:
        """Keep backend routing authoritative for patch intent."""
        deterministic = self.classify(instruction)

        # If LLM classified a different op type, use backend deterministic intent.
        if candidate.op_type != deterministic.op_type:
            return deterministic, "deterministic_guardrail_override"

        # For non-invalid operations, enforce a non-empty target.
        if candidate.op_type != "invalid" and not candidate.target.strip():
            return deterministic, "deterministic_guardrail_override"

        return candidate, "llm_structured"

    async def execute(self, context: AgentContext) -> AgentMessage:
        llm_prompt = (
            f"{self.system_prompt}\n\n"
            f"Session: {context.session_id}\n"
            "Task: Classify edit instruction into typed patch op.\n"
            f"Instruction:\n{context.prompt}\n\n"
            "Return ONLY JSON with keys:\n"
            '{ "patch_op": { "op_type": "move_component|update_prop|theme_override|invalid", "target": string, "payload": object } }\n'
            "Do not include markdown fences or commentary."
        )
        llm_output = await self.llm.complete(llm_prompt)
        parsed = self._parse_structured_output(llm_output)
        if parsed is not None:
            patch_op, source = self._enforce_guardrails(context.prompt, parsed.patch_op)
            summary = llm_output
        else:
            patch_op = self.classify(context.prompt)
            summary = (
                f"{llm_output}\n\n"
                "[patch_classifier] Falling back to deterministic classification because LLM output was not valid JSON."
            )
            source = "deterministic_fallback"

        return AgentMessage(
            role="assistant",
            content=summary,
            agent_id=self.agent_id,
            metadata={"structured_output": {"patch_op": patch_op.model_dump(), "patch_source": source}},
        )

    async def stream(self, context: AgentContext) -> AsyncIterator[str]:
        llm_prompt = (
            f"{self.system_prompt}\n\n"
            f"Session: {context.session_id}\n"
            "Task: Stream patch classification summary.\n"
            f"Instruction:\n{context.prompt}\n"
        )
        async for token in self.llm.stream(llm_prompt):
            yield token
