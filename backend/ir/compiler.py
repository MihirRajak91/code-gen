from __future__ import annotations

from typing import Any

from backend.ir.models import (
    ActionSpec,
    BehaviorIR,
    ComponentNode,
    ComponentTreeIR,
    DataBinding,
    DataEntityRef,
    DataIR,
    DataQuery,
    LayoutIR,
    LayoutRegion,
    StateDeclaration,
    UIPlan,
)
from backend.ir.validator import COMPONENT_CATALOG


def _safe_component_type(value: str) -> str:
    candidate = value.strip()
    if candidate in COMPONENT_CATALOG:
        return candidate
    return "Card"


def _schema_tables(ui_schema: dict[str, Any] | None) -> dict[str, list[str]]:
    if not isinstance(ui_schema, dict):
        return {}
    tables = ui_schema.get("tables")
    if not isinstance(tables, list):
        return {}

    result: dict[str, list[str]] = {}
    for table in tables:
        if not isinstance(table, dict):
            continue
        table_name = str(table.get("name") or "").strip()
        if not table_name:
            continue
        columns = table.get("columns")
        field_names: list[str] = []
        if isinstance(columns, list):
            for col in columns:
                if isinstance(col, dict):
                    col_name = str(col.get("name") or "").strip()
                    if col_name:
                        field_names.append(col_name)
        result[table_name] = field_names
    return result


def compile_ui_plan(plan: UIPlan, ui_schema: dict[str, Any] | None = None) -> dict[str, Any]:
    child_components = plan.components if plan.components else ["Card", "Table"]
    nodes: list[ComponentNode] = []
    child_ids: list[str] = []

    for idx, component in enumerate(child_components, start=1):
        comp_id = f"component_{idx}"
        child_ids.append(comp_id)
        nodes.append(
            ComponentNode(
                id=comp_id,
                type=_safe_component_type(component),
                parent_id="page",
                children=[],
                props={"title": component},
            )
        )

    component_tree = ComponentTreeIR(
        root="page",
        nodes=[
            ComponentNode(
                id="page",
                type="Page",
                parent_id=None,
                children=child_ids,
                props={"title": plan.title},
            ),
            *nodes,
        ],
    )

    layout_regions = [
        LayoutRegion(
            component_id="page",
            breakpoint="base",
            position="flow",
            size="full",
            spacing="space-6",
            token_refs=["spacing.md", "radius.md"],
        )
    ]
    layout_regions.extend(
        LayoutRegion(
            component_id=component_id,
            breakpoint="base",
            position="flow",
            size="full",
            spacing="space-4",
            token_refs=["spacing.sm"],
        )
        for component_id in child_ids
    )
    layout = LayoutIR(
        regions=layout_regions,
        design_tokens={
            "spacing": {"sm": "0.5rem", "md": "1rem"},
            "radius": {"md": "0.5rem"},
            "color": {"accent": "slate"},
        },
    )

    table_map = _schema_tables(ui_schema)
    entity_name = next(iter(table_map.keys()), "users")
    entity_fields = table_map.get(entity_name, [])[:6]

    primary_component = child_ids[0] if child_ids else "page"
    bound_field = entity_fields[0] if entity_fields else "id"

    data = DataIR(
        entities=[DataEntityRef(name=entity_name, fields=entity_fields)],
        queries=[
            DataQuery(
                id="query_list_primary",
                pattern="list",
                entity=entity_name,
                fields=entity_fields,
                filters={},
            )
        ],
        bindings=[
            DataBinding(
                component_id=primary_component,
                entity=entity_name,
                field=bound_field,
                binding_type="text",
            )
        ],
        computed_values=[],
    )

    behavior = BehaviorIR(
        state=[
            StateDeclaration(name="isLoading", type="boolean", default=False),
            StateDeclaration(name="selectedId", type="string|null", default=None),
        ],
        events=[
            {
                "id": "event_refresh_click",
                "component_id": primary_component,
                "event": "onClick",
                "action_ids": ["action_refresh"],
            }
        ],
        actions=[
            ActionSpec(id="action_refresh", type="refresh", params={"query_id": "query_list_primary"}),
            ActionSpec(id="action_navigate_detail", type="navigate", params={"target": "detail"}),
        ],
        computed_state=[],
        validations=[],
    )

    return {
        "component_tree": component_tree.model_dump(),
        "layout": layout.model_dump(),
        "data": data.model_dump(),
        "behavior": behavior.model_dump(),
    }
