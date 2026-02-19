# ir_compiler

POC prompt template for ir_compiler.

- Convert validated UIPlan into deterministic 4 sub-IR outputs.
- Do not invent schema fields.
- Keep output JSON-compatible and stable for snapshot tests.
- Return only JSON with keys: `component_tree`, `layout`, `data`, `behavior`.
- No markdown code fences and no additional commentary.
