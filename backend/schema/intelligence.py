from __future__ import annotations

from pydantic import BaseModel, Field

from backend.schema.normalizer import NormalizedSchemaModel


class SchemaUIHints(BaseModel):
    unit_fields: list[str] = Field(default_factory=list)
    fk_label_candidates: list[str] = Field(default_factory=list)
    computed_candidates: list[str] = Field(default_factory=list)


def infer_ui_hints(schema: NormalizedSchemaModel) -> SchemaUIHints:
    unit_fields: list[str] = []
    computed: list[str] = []

    all_table_names = {t.name.lower() for t in schema.tables}
    if "users" in all_table_names:
        computed.append("bmi")

    for table in schema.tables:
        for column in table.columns:
            name = column.name.lower()
            if name.endswith("_cm") or name.endswith("_kg"):
                unit_fields.append(column.name)

    return SchemaUIHints(
        unit_fields=unit_fields,
        fk_label_candidates=["name", "title"],
        computed_candidates=computed,
    )
