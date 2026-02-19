from backend.schema.intelligence import infer_ui_hints
from backend.schema.normalizer import normalize_ast
from backend.schema.parser import parse_ddl


class SchemaAnalyst:
    def analyze(self, ddl: str) -> dict:
        ast_nodes = parse_ddl(ddl)
        normalized = normalize_ast(ast_nodes)
        hints = infer_ui_hints(normalized)
        return {
            "normalized_schema": normalized.model_dump(),
            "ui_hints": hints.model_dump(),
        }
