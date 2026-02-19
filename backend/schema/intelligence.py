from __future__ import annotations

from pydantic import BaseModel, Field

from backend.schema.normalizer import NormalizedSchemaModel


class SchemaUIHints(BaseModel):
    unit_fields: list[str] = Field(default_factory=list)
    fk_label_candidates: list[str] = Field(default_factory=list)
    computed_candidates: list[str] = Field(default_factory=list)


_UNIT_SUFFIXES = (
    "_cm",
    "_mm",
    "_m",
    "_kg",
    "_g",
    "_lb",
    "_lbs",
    "_in",
    "_ft",
    "_pct",
    "_percent",
)

_NUMERIC_TYPES = (
    "INT",
    "INTEGER",
    "BIGINT",
    "SMALLINT",
    "DECIMAL",
    "NUMERIC",
    "FLOAT",
    "DOUBLE",
    "REAL",
    "SERIAL",
    "BIGSERIAL",
)

_LABEL_COLUMN_PRIORITY = (
    "name",
    "title",
    "label",
    "display_name",
    "full_name",
    "username",
    "email",
    "code",
    "slug",
    "id",
)


def _is_numeric(data_type: str) -> bool:
    upper = data_type.upper()
    return any(token in upper for token in _NUMERIC_TYPES)


def _pick_label_column(column_names: list[str]) -> str | None:
    lowered = {column.lower(): column for column in column_names}
    for preferred in _LABEL_COLUMN_PRIORITY:
        if preferred in lowered:
            return lowered[preferred]
    return column_names[0] if column_names else None


def _has_height_weight_pair(column_names: list[str], numeric_columns: set[str]) -> bool:
    lowered = [name.lower() for name in column_names]
    height_candidates = [name for name in lowered if "height" in name]
    weight_candidates = [name for name in lowered if "weight" in name]

    if not height_candidates or not weight_candidates:
        return False

    has_numeric_height = any(name in numeric_columns for name in height_candidates)
    has_numeric_weight = any(name in numeric_columns for name in weight_candidates)
    return has_numeric_height and has_numeric_weight


def infer_ui_hints(schema: NormalizedSchemaModel) -> SchemaUIHints:
    unit_fields: list[str] = []
    computed: list[str] = []
    fk_labels: list[str] = []

    table_map = {table.name: table for table in schema.tables}

    for table in schema.tables:
        column_names = [column.name for column in table.columns]
        numeric_columns = {
            column.name.lower() for column in table.columns if _is_numeric(column.data_type)
        }

        for column in table.columns:
            name_lower = column.name.lower()
            if name_lower.endswith(_UNIT_SUFFIXES):
                unit_fields.append(f"{table.name}.{column.name}")

        if _has_height_weight_pair(column_names, numeric_columns):
            computed.append(f"{table.name}.bmi")

        for fk in table.foreign_keys:
            target = table_map.get(fk.referenced_table)
            if not target:
                continue
            label_column = _pick_label_column([col.name for col in target.columns])
            if not label_column:
                continue
            source = ",".join(fk.columns) if fk.columns else "unknown"
            fk_labels.append(f"{table.name}.{source} => {target.name}.{label_column}")

    # Backward-compatible shorthand when users BMI is available.
    if any(candidate.lower() == "users.bmi" for candidate in computed):
        computed.append("bmi")

    return SchemaUIHints(
        unit_fields=sorted(set(unit_fields)),
        fk_label_candidates=sorted(set(fk_labels)),
        computed_candidates=sorted(set(computed)),
    )
