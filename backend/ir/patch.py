from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


PatchType = Literal["move_component", "update_prop", "theme_override", "invalid"]


class PatchOp(BaseModel):
    op_type: PatchType
    target: str = ""
    payload: dict[str, Any] = Field(default_factory=dict)


def apply_patch(ir_payload: dict[str, Any], patch: PatchOp) -> dict[str, Any]:
    updated = dict(ir_payload)

    if patch.op_type == "theme_override":
        layout = dict(updated.get("layout") or {})
        layout["theme_override"] = patch.payload
        updated["layout"] = layout
    elif patch.op_type in {"move_component", "update_prop"}:
        behavior = dict(updated.get("behavior") or {})
        ops = list(behavior.get("applied_ops") or [])
        ops.append(patch.model_dump())
        behavior["applied_ops"] = ops
        updated["behavior"] = behavior

    return updated
