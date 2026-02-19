from __future__ import annotations

from pydantic import BaseModel, Field


class ColumnModel(BaseModel):
    name: str
    data_type: str = "unknown"


class TableModel(BaseModel):
    name: str
    columns: list[ColumnModel] = Field(default_factory=list)


class NormalizedSchemaModel(BaseModel):
    tables: list[TableModel] = Field(default_factory=list)


def normalize_ast(ast_nodes) -> NormalizedSchemaModel:
    tables: list[TableModel] = []
    for node in ast_nodes:
        if node.__class__.__name__.lower() == "create":
            table_name = getattr(getattr(node, "this", None), "name", None) or "unknown_table"
            tables.append(TableModel(name=table_name, columns=[]))
    return NormalizedSchemaModel(tables=tables)
