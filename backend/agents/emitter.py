from __future__ import annotations

import json

from backend.emitter.template_resolver import select_template
from backend.emitter.theme import resolve_theme


class EmitterAgent:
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
