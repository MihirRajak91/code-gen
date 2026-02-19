from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class UIPlan(BaseModel):
    title: str = "Generated UI"
    pages: list[str] = Field(default_factory=lambda: ["dashboard"])
    components: list[str] = Field(default_factory=lambda: ["Card", "Table"])
    notes: str = "POC plan"


class ComponentTreeIR(BaseModel):
    root: str = "Page"
    nodes: list[dict[str, Any]] = Field(default_factory=list)


class LayoutIR(BaseModel):
    regions: list[dict[str, Any]] = Field(default_factory=list)


class DataIR(BaseModel):
    entities: list[dict[str, Any]] = Field(default_factory=list)
    bindings: list[dict[str, Any]] = Field(default_factory=list)


class BehaviorIR(BaseModel):
    actions: list[dict[str, Any]] = Field(default_factory=list)
    validations: list[dict[str, Any]] = Field(default_factory=list)
