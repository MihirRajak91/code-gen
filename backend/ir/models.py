from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class UIPlan(BaseModel):
    title: str = "Generated UI"
    pages: list[str] = Field(default_factory=lambda: ["dashboard"])
    components: list[str] = Field(default_factory=lambda: ["Card", "Table"])
    notes: str = "POC plan"


class DesignBriefModel(BaseModel):
    goal: str = ""
    screens: list[str] = Field(default_factory=list)
    data_entities: list[str] = Field(default_factory=list)
    core_actions: list[str] = Field(default_factory=list)
    style_direction: str = ""
    constraints: list[str] = Field(default_factory=list)
    notes: str = ""


class ComponentNode(BaseModel):
    id: str
    type: str
    parent_id: str | None = None
    children: list[str] = Field(default_factory=list)
    props: dict[str, Any] = Field(default_factory=dict)


class ComponentTreeIR(BaseModel):
    root: str = "page"
    nodes: list[ComponentNode] = Field(default_factory=list)


class LayoutRegion(BaseModel):
    component_id: str
    breakpoint: Literal["base", "sm", "md", "lg", "xl"] = "base"
    position: str = "flow"
    size: str = "auto"
    spacing: str = "space-4"
    token_refs: list[str] = Field(default_factory=list)


class LayoutIR(BaseModel):
    regions: list[LayoutRegion] = Field(default_factory=list)
    design_tokens: dict[str, Any] = Field(default_factory=dict)
    theme_override: dict[str, Any] = Field(default_factory=dict)


class DataEntityRef(BaseModel):
    name: str
    fields: list[str] = Field(default_factory=list)


class DataQuery(BaseModel):
    id: str
    pattern: str
    entity: str
    fields: list[str] = Field(default_factory=list)
    filters: dict[str, Any] = Field(default_factory=dict)


class DataBinding(BaseModel):
    component_id: str
    entity: str
    field: str
    binding_type: str = "text"


class ComputedValue(BaseModel):
    name: str
    expression: str
    dependencies: list[str] = Field(default_factory=list)


class DataIR(BaseModel):
    entities: list[DataEntityRef] = Field(default_factory=list)
    queries: list[DataQuery] = Field(default_factory=list)
    bindings: list[DataBinding] = Field(default_factory=list)
    computed_values: list[ComputedValue] = Field(default_factory=list)


class StateDeclaration(BaseModel):
    name: str
    type: str
    default: Any = None


class EventHandler(BaseModel):
    id: str
    component_id: str
    event: str
    action_ids: list[str] = Field(default_factory=list)


class ActionSpec(BaseModel):
    id: str
    type: str
    params: dict[str, Any] = Field(default_factory=dict)


class ComputedState(BaseModel):
    name: str
    type: str
    expression: str
    dependencies: list[str] = Field(default_factory=list)


class BehaviorIR(BaseModel):
    state: list[StateDeclaration] = Field(default_factory=list)
    events: list[EventHandler] = Field(default_factory=list)
    actions: list[ActionSpec] = Field(default_factory=list)
    computed_state: list[ComputedState] = Field(default_factory=list)
    validations: list[dict[str, Any]] = Field(default_factory=list)
    applied_ops: list[dict[str, Any]] = Field(default_factory=list)
