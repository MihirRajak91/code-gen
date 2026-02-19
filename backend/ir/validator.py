from __future__ import annotations

from typing import Any

from pydantic import ValidationError

from backend.ir.models import BehaviorIR, ComponentTreeIR, DataIR, LayoutIR


COMPONENT_CATALOG = {
    "Page",
    "Card",
    "Table",
    "Form",
    "Button",
    "Input",
    "Select",
    "Tabs",
    "Badge",
    "Chart",
    "List",
    "Section",
}

LAYOUT_BREAKPOINT_CATALOG = {"base", "sm", "md", "lg", "xl"}
QUERY_CATALOG = {"list", "get_by_id", "search", "aggregate"}
ACTION_CATALOG = {
    "button_click",
    "submit_form",
    "navigate",
    "refresh",
    "set_state",
    "open_modal",
    "close_modal",
}


def _detect_cycle(edges: dict[str, set[str]]) -> bool:
    color: dict[str, int] = {}
    # 0=unseen, 1=visiting, 2=done

    def visit(node: str) -> bool:
        state = color.get(node, 0)
        if state == 1:
            return True
        if state == 2:
            return False
        color[node] = 1
        for child in edges.get(node, set()):
            if visit(child):
                return True
        color[node] = 2
        return False

    for node in list(edges.keys()):
        if visit(node):
            return True
    return False


def _schema_lookup(ui_schema: dict[str, Any] | None) -> tuple[dict[str, set[str]], set[str]]:
    entity_to_fields: dict[str, set[str]] = {}
    qualified_fields: set[str] = set()
    if not isinstance(ui_schema, dict):
        return entity_to_fields, qualified_fields

    tables = ui_schema.get("tables")
    if not isinstance(tables, list):
        return entity_to_fields, qualified_fields

    for table in tables:
        if not isinstance(table, dict):
            continue
        table_name = str(table.get("name") or "").strip()
        if not table_name:
            continue
        lowered_table = table_name.lower()
        columns = table.get("columns")
        if not isinstance(columns, list):
            columns = []
        field_names: set[str] = set()
        for col in columns:
            if not isinstance(col, dict):
                continue
            col_name = str(col.get("name") or "").strip()
            if not col_name:
                continue
            lowered_col = col_name.lower()
            field_names.add(lowered_col)
            qualified_fields.add(f"{lowered_table}.{lowered_col}")
        entity_to_fields[lowered_table] = field_names

    return entity_to_fields, qualified_fields


def _field_exists(entity: str, field: str, entity_fields: dict[str, set[str]], qualified_fields: set[str]) -> bool:
    if "." in field:
        return field.lower() in qualified_fields
    return field.lower() in entity_fields.get(entity.lower(), set())


def validate_ir(ir_payload: dict[str, Any], ui_schema: dict[str, Any] | None = None) -> dict[str, Any]:
    required = {"component_tree", "layout", "data", "behavior"}
    missing = sorted(required - set(ir_payload.keys()))
    errors: list[str] = []
    warnings: list[str] = []
    parsed: dict[str, Any] = {}

    if missing:
        return {"valid": False, "missing": missing, "errors": [f"Missing IR sections: {', '.join(missing)}"], "warnings": warnings}

    try:
        parsed["component_tree"] = ComponentTreeIR.model_validate(ir_payload.get("component_tree") or {})
    except ValidationError as exc:
        errors.append(f"ComponentTreeIR invalid: {exc}")
    try:
        parsed["layout"] = LayoutIR.model_validate(ir_payload.get("layout") or {})
    except ValidationError as exc:
        errors.append(f"LayoutIR invalid: {exc}")
    try:
        parsed["data"] = DataIR.model_validate(ir_payload.get("data") or {})
    except ValidationError as exc:
        errors.append(f"DataIR invalid: {exc}")
    try:
        parsed["behavior"] = BehaviorIR.model_validate(ir_payload.get("behavior") or {})
    except ValidationError as exc:
        errors.append(f"BehaviorIR invalid: {exc}")

    if errors:
        return {"valid": False, "missing": missing, "errors": errors, "warnings": warnings}

    component_tree: ComponentTreeIR = parsed["component_tree"]
    layout: LayoutIR = parsed["layout"]
    data: DataIR = parsed["data"]
    behavior: BehaviorIR = parsed["behavior"]

    node_ids: set[str] = set()
    duplicate_ids: set[str] = set()
    node_by_id = {}
    for node in component_tree.nodes:
        node_id = node.id.strip()
        if not node_id:
            errors.append("Component node id cannot be empty.")
            continue
        if node_id in node_ids:
            duplicate_ids.add(node_id)
        node_ids.add(node_id)
        node_by_id[node_id] = node

        if node.type not in COMPONENT_CATALOG:
            errors.append(f"Component type `{node.type}` is not in Component Catalog.")

    if duplicate_ids:
        errors.append(f"Component IDs must be unique. Duplicates: {', '.join(sorted(duplicate_ids))}.")

    if component_tree.root and component_tree.root not in node_ids:
        errors.append(f"Component tree root `{component_tree.root}` does not exist as a node id.")

    comp_edges: dict[str, set[str]] = {node_id: set() for node_id in node_ids}
    for node in component_tree.nodes:
        source = node.id
        for child_id in node.children:
            if child_id not in node_ids:
                errors.append(f"Component `{source}` references unknown child `{child_id}`.")
                continue
            comp_edges[source].add(child_id)

        if node.parent_id:
            if node.parent_id not in node_ids:
                errors.append(f"Component `{source}` references unknown parent `{node.parent_id}`.")
            else:
                comp_edges.setdefault(node.parent_id, set()).add(source)

    if _detect_cycle(comp_edges):
        errors.append("No circular dependencies allowed in component tree.")

    for region in layout.regions:
        if region.component_id not in node_ids:
            errors.append(f"Layout references unknown component `{region.component_id}`.")
        if region.breakpoint not in LAYOUT_BREAKPOINT_CATALOG:
            errors.append(f"Layout breakpoint `{region.breakpoint}` is not in Layout Catalog.")

    entity_fields, qualified_fields = _schema_lookup(ui_schema)
    has_schema = bool(entity_fields)
    if not has_schema:
        warnings.append("UISchema not provided; DataIR field-reference checks were limited.")

    for entity in data.entities:
        entity_name = entity.name.lower()
        if has_schema and entity_name not in entity_fields:
            errors.append(f"DataIR entity `{entity.name}` does not exist in UISchema.")
        for field in entity.fields:
            if has_schema and not _field_exists(entity.name, field, entity_fields, qualified_fields):
                errors.append(f"DataIR field reference `{entity.name}.{field}` does not exist in UISchema.")

    for query in data.queries:
        if query.pattern not in QUERY_CATALOG:
            errors.append(f"Query pattern `{query.pattern}` is not in Query Catalog.")
        if has_schema and query.entity.lower() not in entity_fields:
            errors.append(f"Query entity `{query.entity}` does not exist in UISchema.")
        for field in query.fields:
            if has_schema and not _field_exists(query.entity, field, entity_fields, qualified_fields):
                errors.append(f"Query field reference `{query.entity}.{field}` does not exist in UISchema.")

    for binding in data.bindings:
        if binding.component_id not in node_ids:
            errors.append(f"Binding references unknown component `{binding.component_id}`.")
        if has_schema and binding.entity.lower() not in entity_fields:
            errors.append(f"Binding entity `{binding.entity}` does not exist in UISchema.")
        if has_schema and not _field_exists(binding.entity, binding.field, entity_fields, qualified_fields):
            errors.append(f"Binding field reference `{binding.entity}.{binding.field}` does not exist in UISchema.")

    for computed in data.computed_values:
        for dependency in computed.dependencies:
            dep_entity = computed.name.split(".")[0] if "." in computed.name else ""
            if has_schema and dep_entity and "." not in dependency:
                if not _field_exists(dep_entity, dependency, entity_fields, qualified_fields):
                    errors.append(f"Computed dependency `{dep_entity}.{dependency}` does not exist in UISchema.")
            elif has_schema and "." in dependency and dependency.lower() not in qualified_fields:
                errors.append(f"Computed dependency `{dependency}` does not exist in UISchema.")

    action_ids = {action.id for action in behavior.actions}
    for action in behavior.actions:
        if action.type not in ACTION_CATALOG:
            errors.append(f"Action type `{action.type}` is not in Action Catalog.")

    for event in behavior.events:
        if event.component_id not in node_ids:
            errors.append(f"Event handler `{event.id}` references unknown component `{event.component_id}`.")
        for action_id in event.action_ids:
            if action_id not in action_ids:
                errors.append(f"Event handler `{event.id}` references unknown action id `{action_id}`.")

    state_nodes = {state.name for state in behavior.state}
    state_nodes.update(computed.name for computed in behavior.computed_state)
    state_edges: dict[str, set[str]] = {name: set() for name in state_nodes}
    for computed in behavior.computed_state:
        current = computed.name
        for dep in computed.dependencies:
            if dep in state_nodes:
                state_edges.setdefault(current, set()).add(dep)
    if _detect_cycle(state_edges):
        errors.append("No circular dependencies allowed in state graph.")

    return {
        "valid": not errors,
        "missing": missing,
        "errors": errors,
        "warnings": warnings,
    }
