from __future__ import annotations

import json
from typing import Any, AsyncIterator

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from backend.agents.base import AgentContext, AgentMessage, BaseAgent
from backend.agents.prompt_loader import load_prompt
from backend.agents.structured_output import extract_json_object
from backend.core.llm import LLMClient
from backend.emitter.template_resolver import select_template
from backend.emitter.theme import resolve_theme


class EmittedFiles(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    page_tsx: str = Field(alias="Page.tsx")
    types_ts: str = Field(alias="types.ts")
    api_ts: str = Field(alias="api.ts")


class EmittedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    files: EmittedFiles
    theme: dict[str, Any] = Field(default_factory=dict)


class EmitterAgent(BaseAgent):
    def __init__(self, model: str = "emitter-stub") -> None:
        super().__init__(
            agent_id="emitter",
            model=model,
            system_prompt=load_prompt("emitter"),
        )
        self.llm = LLMClient(model)

    def emit(self, ui_plan: dict, ir_payload: dict) -> dict:
        template = select_template(ui_plan)
        theme = resolve_theme()
        ir_snapshot = json.dumps(ir_payload, ensure_ascii=True)

        page_tsx = f"""import React from \"react\";
import {{ fetchData }} from \"./api\";
import type {{ GeneratedRecord }} from \"./types\";

const IR_SNAPSHOT = {ir_snapshot} as const;

export default function Page() {{
  const [rows, setRows] = React.useState<GeneratedRecord[]>([]);

  React.useEffect(() => {{
    fetchData().then(setRows).catch(() => setRows([]));
  }}, []);

  return (
    <main className=\"p-4 space-y-4\">
      <header>
        <h1 className=\"text-xl font-semibold\">{template.title()} Template</h1>
        <p className=\"text-sm text-slate-600\">Schema-aware generated stub</p>
      </header>

      <section className=\"rounded border p-3 bg-slate-50\">
        <h2 className=\"text-sm font-semibold mb-2\">Records</h2>
        <div className=\"text-xs text-slate-700\">Loaded rows: {{rows.length}}</div>
      </section>

      <section className=\"rounded border p-3\">
        <h2 className=\"text-sm font-semibold mb-2\">IR Snapshot</h2>
        <pre className=\"overflow-auto text-xs\">{{JSON.stringify(IR_SNAPSHOT, null, 2)}}</pre>
      </section>
    </main>
  );
}}
"""

        types_ts = """export type GeneratedRecord = Record<string, unknown>;
"""

        api_ts = """import type { GeneratedRecord } from \"./types\";

export async function fetchData(): Promise<GeneratedRecord[]> {
  return [{ source: \"stub\" }];
}
"""

        return {
            "files": {"Page.tsx": page_tsx, "types.ts": types_ts, "api.ts": api_ts},
            "theme": theme,
        }

    def _parse_structured_output(self, llm_output: str) -> EmittedPayload | None:
        payload = extract_json_object(llm_output)
        if payload is None:
            return None

        candidate = payload if "files" in payload else {"files": payload, "theme": {}}
        try:
            return EmittedPayload.model_validate(candidate, strict=True)
        except ValidationError:
            return None

    async def execute(self, context: AgentContext) -> AgentMessage:
        ui_plan = context.metadata.get("ui_plan")
        ir_payload = context.metadata.get("ir_payload")
        ui_plan_payload = ui_plan if isinstance(ui_plan, dict) else {}
        ir_payload_data = ir_payload if isinstance(ir_payload, dict) else {}

        llm_prompt = (
            f"{self.system_prompt}\n\n"
            f"Session: {context.session_id}\n"
            "Task: Emit TSX/types/api from IR.\n"
            f"UI plan:\n{json.dumps(ui_plan_payload, ensure_ascii=True)}\n"
            f"IR:\n{json.dumps(ir_payload_data, ensure_ascii=True)}\n\n"
            "Return ONLY JSON with keys:\n"
            '{ "files": { "Page.tsx": string, "types.ts": string, "api.ts": string }, "theme": object }\n'
            "Do not include markdown fences or commentary."
        )
        llm_output = await self.llm.complete(llm_prompt)
        parsed = self._parse_structured_output(llm_output)
        if parsed is not None:
            emitted = {
                "files": parsed.files.model_dump(by_alias=True),
                "theme": parsed.theme,
            }
            summary = llm_output
            source = "llm_structured"
        else:
            emitted = self.emit(ui_plan_payload, ir_payload_data)
            summary = (
                f"{llm_output}\n\n"
                "[emitter] Falling back to deterministic emit because LLM output was not valid JSON."
            )
            source = "deterministic_fallback"

        return AgentMessage(
            role="assistant",
            content=summary,
            agent_id=self.agent_id,
            metadata={"structured_output": {"emitted": emitted, "emit_source": source}},
        )

    async def stream(self, context: AgentContext) -> AsyncIterator[str]:
        llm_prompt = (
            f"{self.system_prompt}\n\n"
            f"Session: {context.session_id}\n"
            "Task: Stream code emission summary.\n"
            f"IR:\n{context.metadata.get('ir_payload')}\n"
        )
        async for token in self.llm.stream(llm_prompt):
            yield token
