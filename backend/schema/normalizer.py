from __future__ import annotations

from typing import Iterable

from sqlglot import expressions as exp
from pydantic import BaseModel, Field


class ForeignKeyModel(BaseModel):
    columns: list[str] = Field(default_factory=list)
    referenced_table: str
    referenced_columns: list[str] = Field(default_factory=list)
    constraint_name: str | None = None


class ColumnModel(BaseModel):
    name: str
    data_type: str = "unknown"
    is_nullable: bool = True
    is_primary_key: bool = False
    is_foreign_key: bool = False
    is_unique: bool = False
    default: str | None = None
    checks: list[str] = Field(default_factory=list)


class TableModel(BaseModel):
    name: str
    columns: list[ColumnModel] = Field(default_factory=list)
    primary_key: list[str] = Field(default_factory=list)
    foreign_keys: list[ForeignKeyModel] = Field(default_factory=list)
    unique_constraints: list[list[str]] = Field(default_factory=list)
    checks: list[str] = Field(default_factory=list)


class NormalizedSchemaModel(BaseModel):
    tables: list[TableModel] = Field(default_factory=list)


def _node_sql(node: exp.Expression | None) -> str:
    if node is None:
        return ""
    return node.sql(dialect="postgres")


def _identifier_name(node: exp.Expression | None) -> str:
    if node is None:
        return ""
    if isinstance(node, exp.Identifier):
        return node.name
    if isinstance(node, exp.Column):
        return node.name
    if hasattr(node, "name"):
        name = getattr(node, "name")
        if isinstance(name, str):
            return name
    return _node_sql(node)


def _extract_column_names(nodes: Iterable[exp.Expression]) -> list[str]:
    names: list[str] = []
    for node in nodes:
        name = _identifier_name(node)
        if name:
            names.append(name)
    return names


def _extract_fk_from_reference(
    reference: exp.Reference, source_columns: list[str], constraint_name: str | None = None
) -> ForeignKeyModel | None:
    # sqlglot encodes references as Reference(this=Schema(this=Table(...), expressions=[...])).
    schema_expr = reference.args.get("this")
    if not isinstance(schema_expr, exp.Schema):
        return None

    table_expr = schema_expr.args.get("this")
    referenced_table = _identifier_name(table_expr)
    if not referenced_table:
        return None

    referenced_columns = _extract_column_names(schema_expr.args.get("expressions") or [])
    return ForeignKeyModel(
        columns=source_columns,
        referenced_table=referenced_table,
        referenced_columns=referenced_columns,
        constraint_name=constraint_name,
    )


def _normalize_column(column_def: exp.ColumnDef) -> tuple[ColumnModel, ForeignKeyModel | None]:
    column = ColumnModel(
        name=_identifier_name(column_def.args.get("this")),
        data_type=_node_sql(column_def.args.get("kind")) or "unknown",
    )

    fk_model: ForeignKeyModel | None = None

    for constraint in column_def.args.get("constraints") or []:
        kind = constraint.args.get("kind")

        if isinstance(kind, exp.NotNullColumnConstraint):
            column.is_nullable = False
        elif isinstance(kind, exp.PrimaryKeyColumnConstraint):
            column.is_primary_key = True
            column.is_nullable = False
        elif isinstance(kind, exp.UniqueColumnConstraint):
            column.is_unique = True
        elif isinstance(kind, exp.DefaultColumnConstraint):
            column.default = _node_sql(kind.args.get("this"))
        elif isinstance(kind, exp.CheckColumnConstraint):
            check_sql = _node_sql(kind.args.get("this"))
            if check_sql:
                column.checks.append(check_sql)
        elif isinstance(kind, exp.Reference):
            maybe_fk = _extract_fk_from_reference(kind, [column.name], None)
            if maybe_fk:
                fk_model = maybe_fk
                column.is_foreign_key = True

    return column, fk_model


def _extract_table_name(create_node: exp.Create) -> str:
    table_expr = create_node.args.get("this")
    if isinstance(table_expr, exp.Schema):
        table_expr = table_expr.args.get("this")
    return _identifier_name(table_expr) or "unknown_table"


def _normalize_create_table(create_node: exp.Create) -> TableModel:
    table = TableModel(name=_extract_table_name(create_node))
    columns_by_name: dict[str, ColumnModel] = {}

    schema_expr = create_node.args.get("this")
    expressions = []
    if isinstance(schema_expr, exp.Schema):
        expressions = schema_expr.args.get("expressions") or []

    for expression in expressions:
        if isinstance(expression, exp.ColumnDef):
            column, fk_model = _normalize_column(expression)
            table.columns.append(column)
            columns_by_name[column.name] = column
            if column.is_primary_key:
                table.primary_key.append(column.name)
            if fk_model:
                table.foreign_keys.append(fk_model)
            continue

        if isinstance(expression, exp.PrimaryKey):
            pk_columns = _extract_column_names(expression.args.get("expressions") or [])
            table.primary_key.extend(pk_columns)
            continue

        if isinstance(expression, exp.UniqueColumnConstraint):
            unique_columns = []
            schema = expression.args.get("this")
            if isinstance(schema, exp.Schema):
                unique_columns = _extract_column_names(schema.args.get("expressions") or [])
            if unique_columns:
                table.unique_constraints.append(unique_columns)
            continue

        if isinstance(expression, exp.ForeignKey):
            source_columns = _extract_column_names(expression.args.get("expressions") or [])
            reference = expression.args.get("reference")
            if isinstance(reference, exp.Reference):
                fk = _extract_fk_from_reference(reference, source_columns)
                if fk:
                    table.foreign_keys.append(fk)
            continue

        if isinstance(expression, exp.Constraint):
            constraint_name = _identifier_name(expression.args.get("this")) or None
            for nested in expression.args.get("expressions") or []:
                if isinstance(nested, exp.ForeignKey):
                    source_columns = _extract_column_names(nested.args.get("expressions") or [])
                    reference = nested.args.get("reference")
                    if isinstance(reference, exp.Reference):
                        fk = _extract_fk_from_reference(reference, source_columns, constraint_name)
                        if fk:
                            table.foreign_keys.append(fk)
                elif isinstance(nested, exp.PrimaryKey):
                    table.primary_key.extend(_extract_column_names(nested.args.get("expressions") or []))
                elif isinstance(nested, exp.UniqueColumnConstraint):
                    unique_columns = []
                    schema = nested.args.get("this")
                    if isinstance(schema, exp.Schema):
                        unique_columns = _extract_column_names(schema.args.get("expressions") or [])
                    if unique_columns:
                        table.unique_constraints.append(unique_columns)
            continue

        if isinstance(expression, exp.CheckColumnConstraint):
            check_sql = _node_sql(expression.args.get("this"))
            if check_sql:
                table.checks.append(check_sql)

    # Apply table-level primary key metadata to columns.
    for column_name in dict.fromkeys(table.primary_key):
        column = columns_by_name.get(column_name)
        if column:
            column.is_primary_key = True
            column.is_nullable = False
    table.primary_key = list(dict.fromkeys(table.primary_key))

    # Apply unique metadata for single-column constraints.
    unique_deduped: list[list[str]] = []
    for unique_cols in table.unique_constraints:
        normalized = list(dict.fromkeys(unique_cols))
        if normalized and normalized not in unique_deduped:
            unique_deduped.append(normalized)
            if len(normalized) == 1 and normalized[0] in columns_by_name:
                columns_by_name[normalized[0]].is_unique = True
    table.unique_constraints = unique_deduped

    # Propagate foreign key metadata to columns.
    fk_deduped: list[ForeignKeyModel] = []
    for fk in table.foreign_keys:
        if fk not in fk_deduped:
            fk_deduped.append(fk)
        for col in fk.columns:
            column = columns_by_name.get(col)
            if column:
                column.is_foreign_key = True
    table.foreign_keys = fk_deduped

    return table


def normalize_ast(ast_nodes) -> NormalizedSchemaModel:
    tables: list[TableModel] = []
    for node in ast_nodes:
        if isinstance(node, exp.Create):
            kind = (node.args.get("kind") or "").upper()
            if kind == "TABLE":
                tables.append(_normalize_create_table(node))
    return NormalizedSchemaModel(tables=tables)
